"""Tracking (story 09): carrier events in, an up-to-date parcel status out.

`ingest` is the one way in, for polling here and for webhooks (story 10): it stores the events
(de-duplicated), moves the parcel on through the status machine, updates the Shipment's aggregate,
emits an outbox event per status change and schedules the next poll. A return parcel (story 13)
takes the events' return meaning and emits `return_in_transit` / `return_delivered` instead.

The poller runs every 15 minutes and asks the carriers only for parcels that are due
(`core.schedule.next_poll`), grouped by Carrier Account and in batches. Shipping Users can refresh
a parcel or Shipment by hand, at most once per 5 minutes per parcel.
"""

import dataclasses
from collections import defaultdict
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import cint, get_system_timezone, now_datetime
from redis.exceptions import RedisError

from ..core.enums import ParcelStatus
from ..core.errors import CarrierAuthError, ShippingError
from ..core.model import TrackingEvent
from ..core.schedule import is_stalled, next_poll
from ..core.status import FINAL, aggregate, apply_event
from . import accounts, desk, monitoring, registry  # desk → labels → tracking: use desk's names at call time
from .events import emit
from .log import log_once, write_log

S = ParcelStatus
SOURCES = ("poll", "webhook", "manual")
POLL_JOB_ID = "si_tracking_poll"
DEFAULT_MAX_DAYS = 30
DEFAULT_BATCH_SIZE = 50
FUTURE_TOLERANCE = timedelta(hours=24)  # clock skew: later events are stored but change nothing
REFRESH_SECONDS = 5 * 60  # manual refresh: at most once per 5 minutes per parcel

# Outbox event per status change (story 11). Reaching CREATED, PRE_ANNOUNCED or CANCELLED isn't one.
EVENT_TYPES = {
	S.HANDED_OVER: "handed_over",
	S.IN_TRANSIT: "in_transit",
	S.OUT_FOR_DELIVERY: "out_for_delivery",
	S.AVAILABLE_FOR_PICKUP: "available_for_pickup",
	S.DELIVERED: "delivered",
	S.EXCEPTION: "exception",
	S.RETURNED_TO_SENDER: "returned_to_sender",
}
# A return parcel on its way to us: its first movement, and its arrival (story 13).
RETURN_MOVED = frozenset(
	{S.HANDED_OVER, S.IN_TRANSIT, S.OUT_FOR_DELIVERY, S.AVAILABLE_FOR_PICKUP, S.DELIVERED}
)

_SAVEPOINT = "si_tracking_ingest"
_PARCEL_FIELDS = (
	"name",
	"shipment",
	"carrier",
	"tracking_number",
	"partner_tracking_number",
	"status",
	"last_event_at",
	"voided",
	"creation",
	"poll_attempts",
	"is_return",
	"return_expires_on",
)


# --- Ingest


def ingest(parcel: str, events, source: str = "poll") -> list[ParcelStatus]:
	"""Store `events` (TrackingEvents of `parcel`) and apply them; returns the status changes in order.

	All in one savepoint: on a failure nothing of this parcel is kept and the error is raised to
	the caller. A malformed event is logged and skipped; the others are processed."""
	if source not in SOURCES:
		raise ValueError(f"Unknown tracking source {source!r}")
	frappe.db.savepoint(_SAVEPOINT)
	try:
		return _ingest(parcel, list(events or []), source)
	except Exception:
		frappe.db.rollback(save_point=_SAVEPOINT)
		raise


def _ingest(parcel: str, events: list, source: str) -> list[ParcelStatus]:
	shipment = frappe.db.get_value("Shipping Parcel", parcel, "shipment")
	if not shipment:
		raise frappe.DoesNotExistError(f"Shipping Parcel {parcel} not found")
	# Shipment first, then the parcel: the same lock order as the label and void workflows.
	frappe.db.get_value("Shipment", shipment, "name", for_update=True)
	row = frappe.db.get_value("Shipping Parcel", parcel, _PARCEL_FIELDS, as_dict=True, for_update=True)

	tz = ZoneInfo(get_system_timezone())
	now = now_datetime()
	current = S(row.status or S.CREATED.value)
	last_at = row.last_event_at.replace(tzinfo=tz) if row.last_event_at else None
	newest_known = last_at
	changes, values = [], {}

	valid = []
	for event in events:
		if problem := _problem(event, row):
			_log_malformed(row, problem)
		elif cint(row.is_return) and event.return_status:
			valid.append(dataclasses.replace(event, status=event.return_status, return_status=None))
		else:
			valid.append(event)

	for event in sorted(valid, key=lambda event: event.occurred_at):
		at = event.occurred_at.astimezone(tz)
		if not _store(row, event, at.replace(tzinfo=None), source):
			continue  # already known (or malformed, logged)
		if event.partner_tracking_number:
			values["partner_tracking_number"] = event.partner_tracking_number
		if at - now.replace(tzinfo=tz) > FUTURE_TOLERANCE:
			log_once(
				"tracking_clock_skew",
				f"{row.carrier}:{row.tracking_number}",
				error=f"Event {event.raw_code} of {row.tracking_number} is dated {at.isoformat()}, more than "
				"24 hours ahead: stored, but it doesn't change the status",
				reference=("Shipping Parcel", row.name),
			)
			continue
		new = apply_event(current, event, last_event_at=last_at)
		last_at = max(last_at, at) if last_at else at
		if new is None:
			continue
		current = new
		changes.append(new)
		values["status_detail"] = event.raw_description or event.raw_code
		if new == S.DELIVERED:
			values["delivered_at"] = at.replace(tzinfo=None)

	if last_at != newest_known:
		values["last_event_at"] = last_at.replace(tzinfo=None)
	if changes:
		values["status"] = current.value
	if values.get("partner_tracking_number") in (None, row.partner_tracking_number):
		values.pop("partner_tracking_number", None)
	naive_last = last_at.replace(tzinfo=None) if last_at else None
	values.update(
		next_poll_at=next_poll(
			current,
			row.creation,
			now,
			max_days=_max_days(),
			voided=bool(row.voided),
			expires_on=row.return_expires_on,
		),
		poll_attempts=0,
		stalled=int(is_stalled(current, naive_last, row.creation, now)),
	)
	frappe.db.set_value("Shipping Parcel", row.name, values)

	if cint(row.is_return):
		_emit_return_events(row, changes)
	else:
		for status in changes:
			if status in EVENT_TYPES:
				emit(EVENT_TYPES[status], row.shipment, row.name)
	if changes:
		_update_shipment(row.shipment)
	return changes


def _emit_return_events(row, changes: list[ParcelStatus]) -> None:
	"""`return_in_transit` once, on the parcel's first movement (also when the first news is the
	arrival), then `return_delivered` on arrival. A return parcel never emits the outbound types."""
	moved = frappe.db.exists("Shipping Event", {"parcel": row.name, "type": "return_in_transit"})
	for status in changes:
		if status in RETURN_MOVED and not moved:
			emit("return_in_transit", row.shipment, row.name)
			moved = True
		if status == S.DELIVERED:
			emit("return_delivered", row.shipment, row.name)


def _problem(event, row) -> str | None:
	"""Why `event` can't be ingested for `row`, or None."""
	if not isinstance(event, TrackingEvent):
		return f"not a tracking event: {type(event).__name__}"
	if event.tracking_number != row.tracking_number:
		return f"event for {event.tracking_number!r}, but the parcel has {row.tracking_number!r}"
	if not isinstance(event.status, ParcelStatus):
		return f"status {event.status!r} is not a parcel status"
	if not (event.raw_code and str(event.raw_code).strip()):
		return "the carrier's raw code is missing"
	return None


def _store(row, event: TrackingEvent, occurred_at: datetime, source: str) -> bool:
	"""Insert the event; False when it is already stored (or can't be, which is logged)."""
	key = event.dedupe_key(row.carrier)
	if frappe.db.exists("Shipping Tracking Event", {"dedupe_key": key}):
		return False
	try:
		frappe.get_doc(
			{
				"doctype": "Shipping Tracking Event",
				"parcel": row.name,
				"shipment": row.shipment,
				"occurred_at": occurred_at,
				"status": event.status.value,
				"raw_code": event.raw_code,
				"raw_description": event.raw_description,
				"location": (event.location or "")[:140] or None,
				"partner_tracking_number": event.partner_tracking_number,
				"source": source,
				"dedupe_key": key,
			}
		).insert(ignore_permissions=True)
	except frappe.DuplicateEntryError:
		return False  # stored by a concurrent poll or webhook
	except frappe.ValidationError as exc:  # e.g. a value longer than the field allows
		_log_malformed(row, f"event {event.raw_code} could not be stored: {exc}")
		return False
	return True


def _log_malformed(row, problem: str) -> None:
	write_log(
		operation="tracking_ingest",
		error=f"Skipped a malformed tracking event of {row.tracking_number}: {problem}",
		reference=("Shipping Parcel", row.name),
	)


def _update_shipment(shipment: str) -> None:
	"""The Shipment's `si_status` from its non-voided parcels: db_set, never a save of the submitted
	Shipment. Core `tracking_status` stays untouched (ADR-002)."""
	statuses = frappe.get_all("Shipping Parcel", filters={"shipment": shipment, "voided": 0}, pluck="status")
	if not statuses:
		return
	value = aggregate(S(status or S.CREATED.value) for status in statuses).value
	doc = frappe.get_doc("Shipment", shipment)
	if doc.si_status != value:
		doc.db_set("si_status", value, notify=True)


# --- Scheduling


def schedule_first_poll(parcels: list[str], carrier: str) -> None:
	"""Start polling labelled `parcels`, when the carrier can be polled."""
	if not parcels or not _pullable(carrier):
		return
	now = now_datetime()
	rows = frappe.get_all(
		"Shipping Parcel",
		filters={"name": ("in", parcels), "voided": 0},
		fields=["name", "status", "creation", "return_expires_on"],
	)
	for row in rows:
		status = S(row.status or S.CREATED.value)
		at = next_poll(status, row.creation, now, max_days=_max_days(), expires_on=row.return_expires_on)
		frappe.db.set_value("Shipping Parcel", row.name, {"next_poll_at": at, "poll_attempts": 0})


def _back_off(rows) -> None:
	"""A failed poll: try these parcels again after attempts × 30 min (at most 4h)."""
	now = now_datetime()
	for row in rows:
		attempts = cint(row.poll_attempts) + 1
		at = next_poll(
			S(row.status or S.CREATED.value),
			row.creation,
			now,
			attempts,
			max_days=_max_days(),
			expires_on=row.get("return_expires_on"),
		)
		frappe.db.set_value("Shipping Parcel", row.name, {"next_poll_at": at, "poll_attempts": attempts})


# --- Poller


def poll() -> None:
	"""Scheduler, every 15 minutes: queue the polling job (one at a time)."""
	if not _tracking_on():
		return
	frappe.enqueue(poll_due, queue="long", job_id=POLL_JOB_ID, deduplicate=True, enqueue_after_commit=True)


def poll_due() -> None:
	"""Poll every due parcel, per Carrier Account in batches of `tracking_batch_size`. A failed batch
	is rescheduled and the others go on; an auth failure stops that account for this run."""
	if not _tracking_on():
		return
	size = cint(frappe.db.get_single_value("Shipping Settings", "tracking_batch_size")) or DEFAULT_BATCH_SIZE
	for account, rows in _due_by_account().items():
		_poll_account(account, rows, size)


def _due_by_account() -> dict[str, list]:
	carriers = [
		code for code, adapter in registry.get_adapters().items() if adapter.capabilities.tracking_pull
	]
	if not carriers:
		return {}
	parcel, shipment, account = DocType("Shipping Parcel"), DocType("Shipment"), DocType("Carrier Account")
	rows = (
		frappe.qb.from_(parcel)
		.join(shipment)
		.on(shipment.name == parcel.shipment)
		.join(account)
		.on(account.name == shipment.si_carrier_account)
		.select(*(parcel[field] for field in _PARCEL_FIELDS), account.name.as_("account"))
		.where(
			parcel.next_poll_at.isnotnull()
			& (parcel.next_poll_at <= now_datetime())
			& (parcel.voided == 0)
			& parcel.status.notin([status.value for status in FINAL])
			& parcel.tracking_number.isnotnull()
			& (parcel.tracking_number != "")
			& parcel.carrier.isin(carriers)
			& (parcel.carrier == account.carrier)
			& (shipment.docstatus == 1)
			& (account.enabled == 1)
			& (account.tracking_enabled == 1)
		)
		.orderby(parcel.next_poll_at)
	).run(as_dict=True)
	grouped = defaultdict(list)
	for row in rows:
		grouped[row.account].append(row)
	return grouped


def _poll_account(account: str, rows: list, size: int) -> None:
	try:
		config = accounts.get_account_config(account)
		adapter = accounts.get_adapter(config)
	except Exception as exc:  # e.g. the adapter can't be built: logged, polled again later
		write_log(operation="tracking_poll", error=exc, carrier_account=account)
		_back_off(rows)
		_commit()
		return

	for start in range(0, len(rows), size):
		batch = rows[start : start + size]
		try:
			events = adapter.fetch_tracking(config, [row.tracking_number for row in batch])
		except CarrierAuthError as exc:
			_auth_failed(account, exc)
			_back_off(batch)
			_commit()
			return  # the other batches of this account would fail the same way
		except Exception as exc:  # transient, rate limit, server: this batch only
			write_log(operation="tracking_poll", error=exc, carrier_account=account)
			_back_off(batch)
			_commit()
			continue
		finally:
			_log_notices(adapter, account)

		# Health on Shipping Settings (story 14): the carrier answered.
		frappe.db.set_value("Carrier Account", account, "last_poll_at", now_datetime(), update_modified=False)
		by_number = defaultdict(list)
		for event in events:
			by_number[getattr(event, "tracking_number", None)].append(event)
		for row in batch:
			_ingest_one(row, by_number.get(row.tracking_number, []), "poll")


def _ingest_one(row, events, source: str) -> list[ParcelStatus]:
	"""Ingest one parcel and commit; a failure is logged and the parcel backs off."""
	try:
		changes = ingest(row.name, events, source)  # rolls back its own savepoint on a failure
	except Exception as exc:
		write_log(operation="tracking_ingest", error=exc, reference=("Shipping Parcel", row.name))
		_back_off([row])
		_commit()
		return []
	_commit()
	return changes


def _auth_failed(account: str, exc: CarrierAuthError) -> None:
	log_once("tracking_auth", account, error=exc, carrier_account=account)
	monitoring.alert(
		"auth_error",
		_("Carrier Account {0}: the carrier rejected the credentials, tracking stopped").format(account),
		doctype="Carrier Account",
		name=account,
	)


def _log_notices(adapter, account: str) -> None:
	for notice in adapter.notices:
		log_once(notice.kind, notice.key, error=notice.message, carrier_account=account)
	adapter.notices.clear()


# --- Desk


@frappe.whitelist()
def refresh_tracking(parcel: str | None = None, shipment: str | None = None) -> dict:
	"""Fetch the status of a parcel (or of every parcel of a Shipment) now. A parcel refreshed less
	than 5 minutes ago is skipped. Returns `{refreshed, skipped, message}`."""
	_require_shipping_role()
	if not _tracking_on():
		frappe.throw(_("Tracking is disabled in Shipping Settings."))
	rows = _parcels_for(parcel, shipment)
	rows = [row for row in rows if not row.voided and row.tracking_number and _pullable(row.carrier)]
	if not rows:
		frappe.throw(_("There is no parcel with a tracking number that can be tracked."))

	due = [row for row in rows if _claim_refresh(row.name)]
	if not due:
		return {
			"refreshed": 0,
			"skipped": len(rows),
			"message": _("Tracking was refreshed less than 5 minutes ago. Try again later."),
		}

	account = frappe.db.get_value("Shipment", due[0].shipment, "si_carrier_account")
	if not frappe.db.get_value("Carrier Account", account, "tracking_enabled"):
		frappe.throw(_("Tracking is disabled on Carrier Account {0}.").format(account))
	try:
		config = accounts.get_account_config(account)
		adapter = accounts.get_adapter(config, reference=("Shipment", due[0].shipment))
		try:
			events = adapter.fetch_tracking(config, [row.tracking_number for row in due])
		finally:
			_log_notices(adapter, account)
	except ShippingError as exc:
		write_log(operation="tracking_refresh", error=exc, carrier_account=account)
		frappe.throw(accounts.connection_error_message(exc))

	by_number = defaultdict(list)
	for event in events:
		by_number[event.tracking_number].append(event)
	changed = 0
	for row in due:
		try:
			changed += bool(ingest(row.name, by_number.get(row.tracking_number, []), "poll"))
		except Exception as exc:
			write_log(operation="tracking_ingest", error=exc, reference=("Shipping Parcel", row.name))
			frappe.throw(
				_("The tracking of parcel {0} could not be updated. See the Shipping Log.").format(row.name)
			)

	skipped = len(rows) - len(due)
	message = _("Tracking refreshed for {0} parcel(s); {1} changed status.").format(len(due), changed)
	if skipped:
		message += " " + _("{0} parcel(s) were refreshed less than 5 minutes ago.").format(skipped)
	return {"refreshed": len(due), "skipped": skipped, "message": message}


@frappe.whitelist()
def get_tracking_events(parcel: str | None = None, shipment: str | None = None) -> list[dict]:
	"""The tracking events of a parcel or Shipment, newest first, for the timelines."""
	_parcels_for(parcel, shipment)  # permission
	filters = {"parcel": parcel} if parcel else {"shipment": shipment}
	rows = frappe.get_all(
		"Shipping Tracking Event",
		filters=filters,
		fields=["parcel", "occurred_at", "status", "raw_code", "raw_description", "location", "source"],
		order_by="occurred_at desc, creation desc",
		limit_page_length=200,
	)
	numbers = dict(
		frappe.get_all(
			"Shipping Parcel",
			filters={"name": ("in", list({row.parcel for row in rows}))},
			fields=["name", "tracking_number"],
			as_list=True,
		)
	)
	for row in rows:
		row.tracking_number = numbers.get(row.parcel)
	return rows


def _parcels_for(parcel: str | None, shipment: str | None) -> list:
	"""The parcel, or the Shipment's parcels, after an explicit read permission check."""
	if parcel:
		frappe.has_permission("Shipping Parcel", "read", doc=parcel, throw=True)
		filters = {"name": parcel}
	elif shipment:
		frappe.has_permission("Shipment", "read", doc=shipment, throw=True)
		filters = {"shipment": shipment}
	else:
		frappe.throw(_("Give a parcel or a Shipment."))
	return frappe.get_all(
		"Shipping Parcel",
		filters=filters,
		fields=["name", "shipment", "carrier", "tracking_number", "voided"],
		order_by="parcel_index asc",
	)


def _claim_refresh(parcel: str) -> bool:
	"""True once per 5 minutes per parcel (a Redis marker). Without Redis, the refresh is allowed."""
	key = frappe.cache.make_key(f"si_track_refresh::{parcel}")
	try:
		# Site-prefixed by make_key; set_value has no atomic NX.
		# nosemgrep: frappe-cache-breaks-multitenancy
		return bool(frappe.cache.set(key, 1, nx=True, ex=REFRESH_SECONDS))
	except RedisError:
		return True


def _require_shipping_role() -> None:
	if not set(desk.SHIPPING_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only Shipping Users can refresh tracking."), frappe.PermissionError)


# --- Plumbing


def _tracking_on() -> bool:
	settings = frappe.db.get_singles_dict("Shipping Settings")
	return bool(cint(settings.get("enabled")) and cint(settings.get("tracking_enabled")))


def _max_days() -> int:
	return cint(frappe.db.get_single_value("Shipping Settings", "tracking_max_days")) or DEFAULT_MAX_DAYS


def _pullable(carrier: str | None) -> bool:
	adapter = registry.get_adapters().get(carrier or "")
	return bool(adapter and adapter.capabilities.tracking_pull)


def _commit() -> None:
	# Job boundary: one parcel (or batch) per transaction, so one failure never blocks the rest.
	frappe.db.commit()  # nosemgrep
