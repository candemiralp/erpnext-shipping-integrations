"""Shipping events (story 11): an outbox, so other apps can react to shipping events without this app
knowing them.

`emit` writes a Shipping Event in the caller's transaction: it exists if and only if the state change
it reports was committed. After the commit, `dispatch` hands the payload to every handler that apps
register in their hooks (`shipping_event_handlers`), each with its own Shipping Event Delivery:
at-least-once, retried with backoff, Dead (and notified) after 8 attempts. A handler that can't act
yet raises `DeliverLater(at)` and is called again then, without an attempt counted. Events of one parcel reach
each handler in the order they were emitted. The sweep (every 5 minutes) retries due deliveries and
catches events whose job was lost.

Code to run comes only from the hooks: a handler path stored in a delivery is never imported unless
the hooks still name it.
"""

import json
import traceback
from contextlib import suppress
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import add_days, add_to_date, cint, escape_html, get_system_timezone, now_datetime

from ..core.events import EVENT_TYPES, DeliverLater, build_payload, handlers_for, retry_delay
from ..http.redaction import truncate
from .log import log_once, write_log
from .monitoring import alert

HOOK = "shipping_event_handlers"
EVENT, DELIVERY = "Shipping Event", "Shipping Event Delivery"
UNFINISHED = ("Pending", "Failed")
RETENTION_DAYS = 90
SWEEP_JOB_ID = "si_event_sweep"
HANDLER_REMOVED = "handler removed: it is no longer registered in the shipping_event_handlers hook"

_SAVEPOINT = "si_event_handler"
_EVENT_FIELDS = ("name", "type", "parcel", "status", "payload")


def job_id(event: str) -> str:
	return f"si_event::{event}"


# --- Emit


def emit(type: str, shipment: str, parcel: str | None = None, extra: dict | None = None) -> str:
	"""Record event `type` for `shipment` (and `parcel`) in the caller's transaction; returns its name.

	Never commits: if the caller rolls back, the event is gone too. A payload that can't be built is a
	bug and raises, so the caller's state change rolls back with it. Dispatch is queued after commit."""
	if type not in EVENT_TYPES:
		raise ValueError(f"Unknown shipping event type {type!r}")
	ship = frappe.db.get_value(
		"Shipment",
		shipment,
		[
			"name",
			"si_is_return",
			"si_return_against",
			"si_reference",
			"si_status",
			"si_carrier_account",
			"awb_number",
			"tracking_url",
		],
		as_dict=True,
	)
	if not ship:
		raise frappe.DoesNotExistError(f"Shipment {shipment} not found")
	parcel_row = None
	if parcel:
		parcel_row = frappe.db.get_value(
			"Shipping Parcel",
			parcel,
			["name", "shipment", "carrier", "tracking_number", "tracking_url", "status"],
			as_dict=True,
		)
		if not parcel_row or parcel_row.shipment != shipment:
			raise ValueError(f"Shipping Parcel {parcel} doesn't belong to Shipment {shipment}")
	carrier = ship.si_carrier_account and frappe.db.get_value(
		"Carrier Account", ship.si_carrier_account, "carrier"
	)
	delivery_notes = frappe.get_all(
		"Shipment Delivery Note",
		# A return has none of its own: its original's tell consumers which order comes back.
		filters={"parent": ship.si_return_against or shipment, "parenttype": "Shipment"},
		pluck="delivery_note",
		order_by="idx asc",
	)

	now = now_datetime()
	doc = frappe.get_doc(
		{
			"doctype": EVENT,
			"type": type,
			"shipment": shipment,
			"parcel": parcel,
			"status": "Pending",
			"created_at": now,
		}
	).insert(ignore_permissions=True)
	payload = build_payload(
		id=doc.name,
		type=type,
		occurred_at=now.replace(tzinfo=ZoneInfo(get_system_timezone())),
		shipment={
			"name": ship.name,
			"is_return": cint(ship.si_is_return),
			"return_against": ship.si_return_against,
			"reference": ship.si_reference,
			"carrier": carrier,
			"tracking_number": ship.awb_number,
			"tracking_url": ship.tracking_url,
			"status": ship.si_status,
		},
		parcel=parcel_row,
		delivery_notes=delivery_notes,
		extra=extra,
	)
	doc.db_set("payload", json.dumps(payload), update_modified=False)
	_enqueue(doc.name)
	return doc.name


# --- Dispatch


def dispatch(shipping_event: str) -> None:
	"""Deliver `shipping_event` to its handlers, together with every pending event of the same parcel
	in emit order. Commits after each delivery: one handler's failure never affects another."""
	row = frappe.db.get_value(EVENT, shipping_event, ["name", "parcel", "status"], as_dict=True)
	if not row:
		return
	if row.parcel:
		chain = frappe.get_all(
			EVENT,
			filters={"parcel": row.parcel, "status": "Pending"},
			fields=_EVENT_FIELDS,
			order_by="created_at asc, name asc",
		)
	elif row.status == "Pending":
		chain = [frappe.db.get_value(EVENT, row.name, _EVENT_FIELDS, as_dict=True)]
	else:
		chain = []

	hooks = frappe.get_hooks(HOOK) or {}
	blocked = set()  # handlers with an unfinished delivery of an earlier event of this parcel
	for event in chain:
		_dispatch_event(event, hooks, blocked)


def _dispatch_event(event, hooks, blocked: set) -> None:
	current = handlers_for(hooks, event.type)
	_create_deliveries(event.name, current)
	deliveries = frappe.get_all(
		DELIVERY, filters={"event": event.name}, fields=["name", "handler"], order_by="creation asc, name asc"
	)
	for delivery in deliveries:
		if delivery.handler in blocked:
			continue
		if _deliver(delivery.name, event, current) in UNFINISHED:
			blocked.add(delivery.handler)
	_set_dispatched_when_finished(event.name)


def _create_deliveries(event: str, handlers: list[str]) -> None:
	"""One delivery per current handler; the unique (event, handler) key makes this idempotent."""
	existing = set(frappe.get_all(DELIVERY, filters={"event": event}, pluck="handler"))
	for handler in handlers:
		if handler in existing:
			continue
		with suppress(frappe.DuplicateEntryError):  # created by a concurrent dispatch
			frappe.get_doc(
				{"doctype": DELIVERY, "event": event, "handler": handler, "status": "Pending"}
			).insert(ignore_permissions=True)
	_commit()


def _deliver(name: str, event, current: list[str]) -> str:
	"""Run one delivery when it is due; returns its status afterwards. A delivery locked by another
	job counts as Pending, so later events of the parcel wait for it."""
	row = frappe.db.get_value(
		DELIVERY,
		name,
		["name", "handler", "status", "attempts", "next_attempt_at"],
		as_dict=True,
		for_update=True,
		skip_locked=True,
	)
	if not row:
		return "Pending"
	if row.status not in UNFINISHED:
		_commit()  # releases the row lock
		return row.status
	if row.next_attempt_at and row.next_attempt_at > now_datetime():
		_commit()  # a Failed delivery's backoff, or a handler's DeliverLater
		return row.status
	if row.handler not in current:
		# The consumer was uninstalled (or renamed its handler): never import a path only the DB has.
		_update(name, status="Dead", next_attempt_at=None, last_error=HANDLER_REMOVED)
		_commit()
		return "Dead"

	frappe.db.savepoint(_SAVEPOINT)
	try:
		frappe.get_attr(row.handler)(json.loads(event.payload))
	except DeliverLater as exc:  # not yet: no attempt counted, nothing logged
		frappe.db.rollback(save_point=_SAVEPOINT)
		_update(name, status="Pending", next_attempt_at=exc.at)
		_commit()
		return "Pending"
	except Exception as exc:  # the handler asks to be retried later; isolated from the others
		try:
			frappe.db.rollback(save_point=_SAVEPOINT)
		except Exception:  # the handler broke the transaction itself (e.g. a deadlock): start over
			frappe.db.rollback()
		return _failed(row, event, exc)
	_update(name, status="Done", done_at=now_datetime(), next_attempt_at=None)
	_commit()
	return "Done"


def _failed(row, event, exc: Exception) -> str:
	attempts = cint(row.attempts) + 1
	delay = retry_delay(attempts)
	status = "Failed" if delay else "Dead"
	_update(
		row.name,
		status=status,
		attempts=attempts,
		next_attempt_at=add_to_date(now_datetime(), seconds=delay.total_seconds()) if delay else None,
		last_error=truncate("".join(traceback.format_exception(exc)), 10_000),
	)
	reference = (DELIVERY, row.name)
	log_once("event_handler", row.handler, error=exc, reference=reference)
	if status == "Dead":
		log_once(
			"event_dead",
			row.handler,
			error=f"Gave up delivering {event.name} after {attempts} attempts: {exc}",
		)
		alert(
			"delivery_dead",
			_("Shipping event {0}: handler {1} failed {2} times and was given up").format(
				event.name, row.handler, attempts
			),
			doctype=DELIVERY,
			name=row.name,
		)
	_commit()
	return status


def _set_dispatched_when_finished(event: str) -> None:
	if not frappe.db.exists(DELIVERY, {"event": event, "status": ("in", UNFINISHED)}):
		frappe.db.set_value(EVENT, event, "status", "Dispatched", update_modified=False)
	_commit()


def _update(name: str, **values) -> None:
	frappe.db.set_value(DELIVERY, name, values)


# --- Scheduler


def sweep() -> None:
	"""Every 5 minutes: queue the job that dispatches every pending event (one at a time)."""
	if not cint(frappe.db.get_single_value("Shipping Settings", "enabled")):
		return
	frappe.enqueue(
		dispatch_pending, queue="short", job_id=SWEEP_JOB_ID, deduplicate=True, enqueue_after_commit=True
	)


def dispatch_pending() -> None:
	"""Dispatch every Pending event: retries due deliveries and picks up events whose job was lost.
	Each parcel's chain is dispatched once, from its oldest event."""
	rows = frappe.get_all(
		EVENT, filters={"status": "Pending"}, fields=["name", "parcel"], order_by="created_at asc, name asc"
	)
	parcels = set()
	for row in rows:
		if row.parcel:
			if row.parcel in parcels:
				continue
			parcels.add(row.parcel)
		try:
			dispatch(row.name)
		except Exception as exc:  # e.g. a broken hook registration: logged, the other events go on
			write_log(operation="event_dispatch", error=exc, reference=(EVENT, row.name))
			_commit()


def delete_old_events() -> int:
	"""Retention (story 14): delete Dispatched events older than 90 days whose deliveries are all Done,
	with their deliveries; returns how many events. Events with a Dead delivery are kept."""
	event, delivery = DocType(EVENT), DocType(DELIVERY)
	not_done = frappe.qb.from_(delivery).select(delivery.event).where(delivery.status != "Done")
	names = (
		frappe.qb.from_(event)
		.select(event.name)
		.where(
			(event.status == "Dispatched")
			& (event.created_at < add_days(now_datetime(), -RETENTION_DAYS))
			& event.name.notin(not_done)
		)
	).run(pluck=True)
	for start in range(0, len(names), 500):
		chunk = names[start : start + 500]
		frappe.db.delete(DELIVERY, {"event": ("in", chunk)})
		frappe.db.delete(EVENT, {"name": ("in", chunk)})
	return len(names)


# --- Desk


@frappe.whitelist()
def retry_delivery(delivery: str) -> None:
	"""Shipping Manager: deliver a Failed or Dead delivery again now, with a fresh set of attempts."""
	_require_manager()
	row = frappe.db.get_value(DELIVERY, delivery, ["name", "event", "status"], as_dict=True, for_update=True)
	if not row:
		frappe.throw(_("Shipping Event Delivery {0} not found").format(delivery), frappe.DoesNotExistError)
	if row.status not in ("Failed", "Dead"):
		frappe.throw(_("Only a Failed or Dead delivery can be retried."))
	_update(delivery, status="Pending", attempts=0, next_attempt_at=None)
	frappe.db.set_value(EVENT, row.event, "status", "Pending", update_modified=False)
	_comment(delivery, _("Retried by {0} (was {1}).").format(frappe.session.user, row.status))
	_enqueue(row.event)


@frappe.whitelist()
def mark_delivery_done(delivery: str, reason: str) -> None:
	"""Shipping Manager: settle a delivery by hand (the consumer was handled another way)."""
	_require_manager()
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Give a reason for marking the delivery done."))
	row = frappe.db.get_value(DELIVERY, delivery, ["name", "event", "status"], as_dict=True, for_update=True)
	if not row:
		frappe.throw(_("Shipping Event Delivery {0} not found").format(delivery), frappe.DoesNotExistError)
	if row.status == "Done":
		frappe.throw(_("This delivery is already done."))
	_update(delivery, status="Done", done_at=now_datetime(), next_attempt_at=None)
	_comment(
		delivery,
		_("Marked done by {0} (was {1}). Reason: {2}").format(frappe.session.user, row.status, reason),
	)
	if not frappe.db.exists(DELIVERY, {"event": row.event, "status": ("in", UNFINISHED)}):
		frappe.db.set_value(EVENT, row.event, "status", "Dispatched", update_modified=False)
	_enqueue(row.event)  # later events of the parcel may have waited for this one


def _require_manager() -> None:
	# Not frappe.only_for: it lets every user through while tests run.
	if "Shipping Manager" not in frappe.get_roles():
		frappe.throw(_("Only a Shipping Manager can do this."), frappe.PermissionError)


def _comment(delivery: str, message: str) -> None:
	frappe.get_doc(DELIVERY, delivery).add_comment("Comment", escape_html(message))


# --- Plumbing


def _enqueue(event: str) -> None:
	# `shipping_event`, not `event`: frappe.enqueue has a parameter of that name.
	frappe.enqueue(
		dispatch,
		queue="short",
		job_id=job_id(event),
		deduplicate=True,
		enqueue_after_commit=True,
		shipping_event=event,
	)


def _commit() -> None:
	# Job boundary: one delivery per transaction, so one handler's failure never affects another.
	frappe.db.commit()  # nosemgrep
