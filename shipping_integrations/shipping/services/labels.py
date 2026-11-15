"""Label workflow (story 05): one reliable way to turn a submitted Shipment into labels.

It never creates two paid labels, never loses one that was created, and always ends in
LABELLED, FAILED (with a reason) or UNKNOWN (with instructions):
- a row lock and the status machine let only one job work on a Shipment;
- the state is committed before any carrier call goes out;
- the carrier gets the same reference (and reserved tracking numbers) on every attempt;
- after an ambiguous outcome nothing is sent again until `resolve_unknown` has reconciled it.

Public API (documented in the README): `request_labels`, `create_shipment_from_delivery_note`,
`register_external_label`.
"""

import dataclasses
import re

import frappe
from erpnext.stock.doctype.delivery_note.delivery_note import make_shipment
from frappe import _
from frappe.utils import add_to_date, cint, escape_html, flt, format_datetime, now_datetime, today

from ..core.enums import Direction, LabelFormat, LabelStatus, ParcelStatus, ServiceLevel
from ..core.errors import (
	CapabilityError,
	CarrierAuthError,
	CarrierNotFoundError,
	CarrierRateLimitError,
	CarrierServerError,
	CarrierTransientError,
	CarrierValidationError,
	ShippingError,
	ShippingValidationError,
)
from ..core.model import ParcelLabel
from ..core.status import aggregate, assert_transition
from . import accounts, monitoring, registry, returns, tracking
from .events import emit
from .log import log_once, notify, write_log
from .requests import build_request

S = LabelStatus
REQUESTABLE = frozenset({S.NOT_REQUESTED, S.FAILED})

MAX_ATTEMPTS = 5  # automatic retries stop after this many label attempts
RETRY_STEP_MINUTES = 10  # backoff after a temporary failure: attempt × 10 min
STALE_REQUEST_MINUTES = 10  # REQUESTED longer than this: the job died, so the outcome is unknown
FIRST_RESOLVE_MINUTES = 10  # give the carrier time before looking the shipment up
RESOLVE_INTERVAL_MINUTES = 60  # an unresolved UNKNOWN is checked at most hourly

_SAVEPOINT = "si_label_store"

# The carrier certainly did not create a label: the user (or a manager) fixes the cause.
_DEFINITE = (
	ShippingValidationError,
	CarrierValidationError,
	CapabilityError,
	CarrierNotFoundError,
	CarrierAuthError,
)


def job_id(shipment: str) -> str:
	"""One label job per Shipment at a time; resolving shares the id with requesting."""
	return f"si_label::{shipment}"


# --- Public API


def request_labels(shipment: str) -> None:
	"""Queue the label job for `shipment`. Safe to call repeatedly: a refusal (wrong state, not
	submitted, shipping disabled) is shown as a message and changes nothing, and the job is
	deduplicated."""
	if refusal := _refusal(shipment):
		frappe.msgprint(refusal, title=_("No label requested"), indicator="orange")
		return
	_enqueue(process_labels, shipment)


def label_refusal(shipment: str) -> str | None:
	"""Why no label can be requested for `shipment` now (a translated message), or None."""
	return _refusal(shipment)


def create_shipment_from_delivery_note(
	delivery_note: str,
	*,
	account: str | None = None,
	service: str | None = None,
	parcels: list[dict] | None = None,
	submit: bool = True,
) -> str:
	"""A Shipment for `delivery_note` (ERPNext's `make_shipment` mapper plus the `si_` defaults and
	the parcels). Idempotent: returns the existing non-cancelled Shipment of that Delivery Note.

	`parcels` are Shipment Parcel rows (`weight` in kg, `count`, optional `length`/`width`/`height`
	in cm). Without them: one parcel with the Delivery Note's net weight."""
	# The lock makes two concurrent calls for one Delivery Note create one Shipment.
	if not frappe.db.get_value("Delivery Note", delivery_note, "name", for_update=True):
		frappe.throw(_("Delivery Note {0} not found").format(delivery_note))
	if existing := _shipment_of_delivery_note(delivery_note):
		return existing

	defaults = _defaults()
	doc = make_shipment(delivery_note)
	doc.si_carrier_account = account or defaults.get("si_carrier_account")
	doc.si_service_level = service or defaults.get("si_service_level") or ServiceLevel.STANDARD.value
	doc.pickup_date = doc.pickup_date or today()
	doc.description_of_content = doc.description_of_content or _content_of(delivery_note)
	doc.set("shipment_parcel", [])
	for row in parcels or _default_parcels(delivery_note):
		doc.append("shipment_parcel", row)
	doc.insert()
	if submit:
		doc.submit()
	return doc.name


def register_external_label(
	shipment: str,
	*,
	carrier_code: str,
	tracking_numbers: list[str],
	label_pdfs: list[bytes] | None = None,
	tracking_url: str | None = None,
) -> None:
	"""Record labels made elsewhere: one tracking number (and optionally one PDF) per parcel, in
	parcel order. Runs in the caller's transaction. Idempotent per tracking key: registering the
	same numbers again does nothing."""
	_register(
		shipment,
		carrier_code=carrier_code,
		tracking_numbers=tracking_numbers,
		label_pdfs=label_pdfs,
		tracking_url=tracking_url,
		allowed=REQUESTABLE,
		comment=_("External label registered ({0})"),
	)


# --- The critical path (background jobs)


def process_labels(shipment: str, *, resolving: bool = False) -> None:
	"""Create the labels of `shipment`. Runs as a job; `resolving` (from `resolve_unknown`) is the
	only way to start from UNKNOWN."""
	doc = _locked_doc(shipment, {S.UNKNOWN} if resolving else REQUESTABLE)
	if not doc:
		return  # a concurrent job or a double click got there first

	_set_status(
		doc,
		S.REQUESTED,
		si_label_attempt=cint(doc.si_label_attempt) + 1,
		si_label_requested_at=now_datetime(),
		si_label_error=None,
		si_label_next_attempt_at=None,
	)
	_commit()  # the state is recorded and the lock released before the carrier is called

	stage = "prepare"
	try:
		request = build_request(doc)  # carries the stable reference (si_reference)
		config = accounts.get_account_config(doc.si_carrier_account)
		adapter = accounts.get_adapter(config, reference=("Shipment", doc.name))
		if adapter.capabilities.reserve_tracking_numbers:
			stage = "reserve"
			numbers = _reserved_numbers(doc, adapter, config, request)
			request = dataclasses.replace(request, reserved_tracking_numbers=numbers)
		stage = "create"
		result = adapter.create_labels(config, request)
	except Exception as exc:  # every failure becomes an explicit state, logged and commented
		_fail(doc, exc, stage)
		return
	_store(doc, adapter, config, result, request)


def resolve_unknown(shipment: str) -> None:
	"""Find out what happened to an UNKNOWN label request, without ever sending a blind second one."""
	doc = _locked_doc(shipment, {S.UNKNOWN})
	if not doc:
		return
	_commit()  # never hold the row lock during a carrier call

	try:
		config = accounts.get_account_config(doc.si_carrier_account)
		adapter = accounts.get_adapter(config, reference=("Shipment", doc.name))
	except Exception as exc:
		_resolve_later(doc, exc)
		return
	caps = adapter.capabilities

	if caps.find_by_reference:
		try:
			result = adapter.find_by_reference(config, _reference(doc))
		except Exception as exc:
			_resolve_later(doc, exc)
			return
		doc = _locked_doc(shipment, {S.UNKNOWN})
		if not doc:
			return
		if result and result.parcels:
			_store(doc, adapter, config, result, _request_or_none(doc))
			return
		if not _has_labelled_parcels(doc.name):
			_set_status(doc, S.NOT_REQUESTED, si_label_error=None, si_label_next_attempt_at=None)
			_comment(
				doc,
				_(
					"The carrier has no shipment with reference {0}, so no label was created. "
					"The label can be requested again."
				).format(_reference(doc)),
			)
			_commit()
			return
		# Labels for some parcels exist but the carrier doesn't find the shipment: a person decides.
	elif (
		caps.reserve_tracking_numbers
		and _has_reserved_numbers(doc.name)
		and cint(doc.si_label_attempt) < MAX_ATTEMPTS
	):
		# The same reserved numbers make the carrier call idempotent: sending it again is safe.
		process_labels(shipment, resolving=True)
		return

	_needs_manual_resolution(doc)


def sweep() -> None:
	"""Every 10 minutes: retry temporary failures, expire stale requests, resolve UNKNOWN labels.
	Commits after each Shipment, so one failure never blocks the rest."""
	if not cint(frappe.db.get_single_value("Shipping Settings", "enabled")):
		return
	now = now_datetime()
	due = [["si_label_next_attempt_at", "is", "set"], ["si_label_next_attempt_at", "<=", now]]
	for name in _shipments(S.FAILED, *due, ["si_label_attempt", "<", MAX_ATTEMPTS]):
		_each(name, request_labels)
	stale = add_to_date(now, minutes=-STALE_REQUEST_MINUTES)
	for name in _shipments(S.REQUESTED, ["si_label_requested_at", "<", stale]):
		_each(name, _expire_request)
	for name in _shipments(S.UNKNOWN, *due):
		_each(name, lambda name: _enqueue(resolve_unknown, name))


# --- Desk actions


@frappe.whitelist()
def create_label(shipment: str) -> None:
	_check_write(shipment)
	request_labels(shipment)


@frappe.whitelist()
def create_labels_bulk(shipments: str | list) -> dict:
	"""List view action: queue the label job for every selected Shipment that allows it."""
	names = frappe.parse_json(shipments) if isinstance(shipments, str) else shipments
	queued, skipped = [], []
	for name in names or []:
		if not frappe.has_permission("Shipment", "write", doc=name):
			refusal = _("No permission")
		else:
			refusal = _refusal(name)
		if refusal:
			skipped.append({"shipment": name, "reason": refusal})
		else:
			_enqueue(process_labels, name)
			queued.append(name)
	return {"queued": queued, "skipped": skipped}


@frappe.whitelist()
def resolve(shipment: str) -> None:
	_check_write(shipment)
	if _status(frappe.db.get_value("Shipment", shipment, "si_label_status")) != S.UNKNOWN:
		frappe.throw(_("Only a Shipment whose label status is UNKNOWN can be resolved."))
	_enqueue(resolve_unknown, shipment)
	frappe.msgprint(
		_("Checking with the carrier. The result appears in the comments of {0}.").format(shipment),
		indicator="blue",
	)


@frappe.whitelist()
def mark_not_created(shipment: str) -> None:
	"""Shipping Manager: the carrier portal shows no label, so the label can be requested again."""
	_require_manager()
	_check_write(shipment)
	doc = _locked_doc(shipment, {S.UNKNOWN})
	if not doc:
		frappe.throw(_("Only a Shipment whose label status is UNKNOWN can be marked as not created."))
	if _has_labelled_parcels(doc.name):
		frappe.throw(
			_(
				"Some parcels of {0} already have a label, so it was created. Enter the tracking "
				"numbers manually instead."
			).format(doc.name)
		)
	_set_status(doc, S.NOT_REQUESTED, si_label_error=None, si_label_next_attempt_at=None)
	_comment(
		doc,
		_("Marked as not created by {0}. The label can be requested again.").format(frappe.session.user),
	)


@frappe.whitelist()
def enter_tracking_manually(shipment: str, tracking_numbers: str | list) -> None:
	"""Shipping Manager: the carrier portal shows the labels; record their tracking numbers."""
	_require_manager()
	_check_write(shipment)
	if isinstance(tracking_numbers, str):
		tracking_numbers = tracking_numbers.splitlines()
	account = frappe.db.get_value("Shipment", shipment, "si_carrier_account")
	carrier = account and frappe.db.get_value("Carrier Account", account, "carrier")
	if not carrier:
		frappe.throw(_("Shipment {0} has no Carrier Account.").format(shipment))
	_register(
		shipment,
		carrier_code=carrier,
		tracking_numbers=tracking_numbers,
		label_pdfs=None,
		tracking_url=None,
		allowed={S.UNKNOWN},
		comment=_("Tracking numbers entered manually by {0}").format(frappe.session.user) + " ({0})",
	)


# --- Internals: state


def _refusal(shipment: str) -> str | None:
	"""Why a label can't be requested for `shipment` now, or None when it can."""
	if not cint(frappe.db.get_single_value("Shipping Settings", "enabled")):
		return _("Shipping is disabled in Shipping Settings.")
	values = frappe.db.get_value(
		"Shipment", shipment, ["docstatus", "si_carrier_account", "si_label_status"], as_dict=True
	)
	if not values:
		return _("Shipment {0} not found").format(shipment)
	if values.docstatus != 1:
		return _("Shipment {0} must be submitted before a label is requested.").format(shipment)
	if not values.si_carrier_account:
		return _("Set a Carrier Account on Shipment {0} first.").format(shipment)
	status = _status(values.si_label_status)
	if status == S.UNKNOWN:
		return _(
			"It is not known yet whether the carrier created the label of Shipment {0}. Use Resolve."
		).format(shipment)
	if status == S.VOIDED:
		return _(
			"The labels of Shipment {0} were voided. Use Duplicate for new label: a new Shipment gets "
			"new tracking numbers."
		).format(shipment)
	if status not in REQUESTABLE:
		return _("Shipment {0} has label status {1}, so no label can be requested.").format(
			shipment, status.value
		)
	return None


def _locked_doc(shipment: str, allowed):
	"""The Shipment, row-locked, when it is submitted and in one of the `allowed` states."""
	values = frappe.db.get_value(
		"Shipment", shipment, ["docstatus", "si_label_status"], as_dict=True, for_update=True
	)
	if not values or values.docstatus != 1 or _status(values.si_label_status) not in allowed:
		return None
	return frappe.get_doc("Shipment", shipment)


def _set_status(doc, new: LabelStatus, **values) -> None:
	"""Every label state change goes through the status machine. Staying in a state (e.g. UNKNOWN
	while resolving) only updates the other values."""
	old = _status(doc.si_label_status)
	if old != new:
		assert_transition(old, new)
	doc.db_set({"si_label_status": new.value, **values}, notify=True)
	if new == S.UNKNOWN and old != S.UNKNOWN:
		monitoring.alert(
			"label_unknown",
			_("Shipment {0}: it is not known whether the carrier created the label").format(doc.name),
			doctype="Shipment",
			name=doc.name,
		)


def _status(value) -> LabelStatus:
	return LabelStatus(value or S.NOT_REQUESTED.value)


def _fail(doc, exc: BaseException, stage: str) -> None:
	"""Record a failure at `stage` (prepare, reserve, create, store) as FAILED or UNKNOWN."""
	reference = ("Shipment", doc.name)
	account = doc.si_carrier_account
	if isinstance(exc, CarrierAuthError):
		log_once("label_auth", account or doc.name, error=exc, carrier_account=account, reference=reference)
		monitoring.alert(
			"auth_error",
			_("Carrier Account {0}: the carrier rejected the credentials").format(account),
			doctype="Carrier Account" if account else "Shipment",
			name=account or doc.name,
		)
	else:
		write_log(operation=f"label_{stage}", error=exc, carrier_account=account, reference=reference)

	if _maybe_created(exc, stage):
		message = _(
			"It is not known whether the carrier created the label ({0}). It is checked with the "
			"carrier before anything else is sent. Do not create a new label for this Shipment."
		).format(_summary(exc))
		_set_status(
			doc,
			S.UNKNOWN,
			si_label_error=message,
			si_label_next_attempt_at=add_to_date(now_datetime(), minutes=FIRST_RESOLVE_MINUTES),
		)
	else:
		message, retry_at = _failure_message(doc, exc, stage)
		_set_status(doc, S.FAILED, si_label_error=message, si_label_next_attempt_at=retry_at)
		emit("label_failed", doc.name, extra={"will_retry": bool(retry_at)})
	_comment(doc, message)
	if doc.si_return_mode == returns.IN_THE_BOX and doc.si_return_against:
		# The return label belongs in the outbound parcel: tell the people who pack it.
		frappe.get_doc("Shipment", doc.si_return_against).add_comment(
			"Comment",
			escape_html(_("In-the-box return {0}: {1}").format(doc.name, message)),
		)
	_commit()


def _maybe_created(exc: BaseException, stage: str) -> bool:
	"""Could the carrier have created a label? Then the outcome is UNKNOWN, never a blind retry."""
	if stage == "store":
		return True  # the carrier answered with labels; storing them failed
	if stage != "create" or isinstance(exc, (*_DEFINITE, CarrierRateLimitError)):
		return False
	# Ambiguous timeouts and gateway errors, other 5xx, unparseable answers and our own bugs.
	return not (isinstance(exc, CarrierTransientError) and not exc.ambiguous)


def _failure_message(doc, exc: BaseException, stage: str):
	"""(plain-language message, next automatic attempt or None) for a FAILED label."""
	if isinstance(exc, CarrierAuthError):
		return _(
			"The carrier rejected the credentials of Carrier Account {0}. A Shipping Manager must fix "
			"the account; then request the label again."
		).format(doc.si_carrier_account), None
	if isinstance(exc, ShippingValidationError | CarrierValidationError | CapabilityError):
		violations = exc.details.get("violations") or [exc.message]
		lines = "\n".join(f"- {violation}" for violation in violations)
		return _("The label could not be created. Fix this, then request the label again:") + (
			f"\n{lines}"
		), None
	if isinstance(exc, CarrierNotFoundError):
		return _(
			"The carrier endpoint was not found ({0}). Check the Carrier Account; then request the "
			"label again."
		).format(exc.message), None

	temporary = stage == "reserve" or isinstance(
		exc, CarrierTransientError | CarrierRateLimitError | CarrierServerError
	)
	if not temporary:
		return _(
			"The label could not be prepared ({0}). See the Shipping Log; then request the label again."
		).format(_summary(exc)), None
	attempt = cint(doc.si_label_attempt)
	if attempt >= MAX_ATTEMPTS:
		return _(
			"Temporary problem at the carrier ({0}). Gave up after {1} attempts; request the label "
			"again later."
		).format(_summary(exc), attempt), None
	retry_at = add_to_date(now_datetime(), minutes=attempt * RETRY_STEP_MINUTES)
	return _("Temporary problem at the carrier ({0}). The label is retried automatically after {1}.").format(
		_summary(exc), format_datetime(retry_at)
	), retry_at


def _summary(exc: BaseException) -> str:
	if isinstance(exc, ShippingError):
		return exc.message
	return _("unexpected error {0}, see the Shipping Log").format(type(exc).__name__)


def _resolve_later(doc, exc: BaseException) -> None:
	"""The lookup failed: stay UNKNOWN and look again in an hour (logged, no new comment)."""
	write_log(
		operation="label_resolve",
		error=exc,
		carrier_account=doc.si_carrier_account,
		reference=("Shipment", doc.name),
	)
	doc.db_set("si_label_next_attempt_at", add_to_date(now_datetime(), minutes=RESOLVE_INTERVAL_MINUTES))
	_commit()


def _needs_manual_resolution(doc) -> None:
	"""Nothing can tell automatically whether the label exists: a Shipping Manager decides."""
	message = _(
		"It is not known whether the carrier created the label. Check the carrier portal for "
		"reference {0}, then use Mark as not created or Enter tracking manually."
	).format(_reference(doc))
	_set_status(doc, S.UNKNOWN, si_label_error=message, si_label_next_attempt_at=None)
	_comment(doc, message)
	_notify(doc, _("Shipment {0}: check the carrier portal for the label").format(doc.name))
	_commit()


def _expire_request(shipment: str) -> None:
	"""A job that stays REQUESTED this long died after (or during) the carrier call."""
	doc = _locked_doc(shipment, {S.REQUESTED})
	stale = add_to_date(now_datetime(), minutes=-STALE_REQUEST_MINUTES)
	if not doc or (doc.si_label_requested_at and doc.si_label_requested_at >= stale):
		return
	message = _(
		"The label job stopped without a result. It is checked with the carrier before anything "
		"else is sent. Do not create a new label for this Shipment."
	)
	# Resolve now; the next attempt time is the fallback should this job be lost.
	_set_status(
		doc,
		S.UNKNOWN,
		si_label_error=message,
		si_label_next_attempt_at=add_to_date(now_datetime(), minutes=RESOLVE_INTERVAL_MINUTES),
	)
	_comment(doc, message)
	_enqueue(resolve_unknown, shipment)


def _shipments(status: LabelStatus, *filters) -> list[str]:
	"""Submitted Shipments in `status` matching `filters`. An empty datetime is never due: Frappe
	compares NULL as the lowest date, so due filters check "is set" too."""
	return frappe.get_all(
		"Shipment",
		filters=[["docstatus", "=", 1], ["si_label_status", "=", status.value], *filters],
		pluck="name",
		order_by="modified asc",
	)


def _each(name: str, function) -> None:
	try:
		function(name)
		_commit()
	except Exception as exc:  # one Shipment's failure never stops the sweep; it is logged
		frappe.db.rollback()
		write_log(operation="label_sweep", error=exc, reference=("Shipment", name))
		_commit()


# --- Internals: labels and parcels


def _reserved_numbers(doc, adapter, config, request) -> tuple[str, ...]:
	"""One tracking number per parcel, reserved once and stored before the label call, so a retry
	sends the same numbers (idempotent at the carrier)."""
	count = len(request.parcels)
	parcels = _parcels_by_index(doc.name)
	if all(parcels.get(index) and parcels[index].tracking_number for index in range(1, count + 1)):
		return tuple(parcels[index].tracking_number for index in range(1, count + 1))

	numbers = tuple(adapter.reserve_tracking_numbers(config, request, count))
	if len(numbers) != count:
		raise CarrierServerError(
			f"The carrier reserved {len(numbers)} tracking numbers for {count} parcels",
			details={"shipment": doc.name},
		)
	specs = _parcel_specs(doc)
	for index, number in enumerate(numbers, start=1):
		parcel = parcels.get(index) or _new_parcel(doc, index, specs, carrier=adapter.code)
		parcel.tracking_number = number
		parcel.save(ignore_permissions=True)
	_commit()
	return numbers


def _store(doc, adapter, config, result, request) -> None:
	"""Persist a carrier result in one savepoint; a failure there leaves the outcome UNKNOWN."""
	receiver = request.receiver if request else None
	frappe.db.savepoint(_SAVEPOINT)
	try:
		_persist(
			doc,
			result.parcels,
			carrier=adapter.code,
			carrier_title=adapter.display_name(),
			carrier_service=_carrier_service(config, request),
			carrier_shipment_id=result.carrier_shipment_id,
			tracking_url_for=receiver
			and (lambda number: adapter.tracking_url(config, number, receiver.postal_code, receiver.country)),
		)
	except Exception as exc:  # the labels exist at the carrier: never lose them silently
		frappe.db.rollback(save_point=_SAVEPOINT)
		doc.reload()
		_fail(doc, exc, "store")
		return
	_commit()


def _persist(
	doc,
	labels,
	*,
	carrier: str,
	carrier_title: str,
	carrier_service: str | None = None,
	carrier_shipment_id: str | None = None,
	tracking_url_for=None,
) -> None:
	"""One Shipping Parcel per label (the unique tracking key stops duplicates). LABELLED once every
	parcel has its label; a partial result stores what came and stays UNKNOWN."""
	specs = _parcel_specs(doc)
	parcels = _parcels_by_index(doc.name)
	received = set()
	for label in sorted(labels, key=lambda label: label.index):
		parcel = _parcel_for(doc, label, parcels, specs, carrier)
		parcel.update(
			{
				"tracking_number": label.tracking_number,
				"carrier_label_id": label.carrier_label_id,
				"tracking_url": label.tracking_url
				or (tracking_url_for and tracking_url_for(label.tracking_number)),
				"return_code": label.return_code,
				"return_expires_on": label.expires_on,
				"partner_tracking_number": label.partner_tracking_number or parcel.partner_tracking_number,
			}
		)
		parcel.save(ignore_permissions=True)
		if label.label and not parcel.label_file:
			parcel.db_set("label_file", _attach_label(parcel, label.label))
		if label.return_code_label and not parcel.return_code_file:
			parcel.db_set(
				"return_code_file",
				_attach_label(
					parcel, label.return_code_label, field="return_code_file", prefix="return-code"
				),
			)
		parcels[label.index] = parcel
		received.add(label.index)

	missing = [
		index for index in specs if index not in received and not parcels.get(index, {}).get("label_file")
	]
	if missing:
		message = _(
			"The carrier returned labels for {0} of {1} parcels. The rest is checked with the carrier; "
			"do not create a new label for this Shipment."
		).format(len(specs) - len(missing), len(specs))
		_set_status(
			doc,
			S.UNKNOWN,
			si_label_error=message,
			si_label_next_attempt_at=add_to_date(now_datetime(), minutes=RESOLVE_INTERVAL_MINUTES),
		)
		_comment(doc, message)
		return

	first = parcels[min(parcels)]
	_set_status(
		doc,
		S.LABELLED,
		si_status=aggregate(ParcelStatus(parcel.status) for parcel in parcels.values()).value,
		si_label_error=None,
		si_label_next_attempt_at=None,
		carrier=carrier_title,
		carrier_service=carrier_service,
		awb_number=first.tracking_number,
		tracking_url=first.tracking_url,
		shipment_id=carrier_shipment_id,
		status="Booked",
	)
	tracking.schedule_first_poll([parcel.name for parcel in parcels.values()], carrier)
	event = "return_label_created" if cint(doc.si_is_return) else "label_created"
	for index in sorted(parcels):
		emit(event, doc.name, parcels[index].name)  # one event per parcel (ADR-016)
	numbers = ", ".join(parcels[index].tracking_number for index in sorted(parcels))
	_comment(doc, _("Label created with {0}: {1}").format(carrier_title, numbers))
	if not cint(doc.si_is_return):
		returns.queue_in_the_box_return(doc)


def _parcel_for(doc, label, parcels, specs, carrier):
	"""The Shipping Parcel for `label`: same tracking key, else same parcel index, else a new one."""
	owner = frappe.db.get_value(
		"Shipping Parcel",
		{"tracking_key": f"{carrier}:{label.tracking_number}"},
		["name", "shipment"],
		as_dict=True,
	)
	if owner:
		if owner.shipment != doc.name:
			raise ShippingValidationError(
				[f"Tracking number {label.tracking_number} already belongs to Shipment {owner.shipment}"]
			)
		return frappe.get_doc("Shipping Parcel", owner.name)
	if label.index not in specs:
		raise CarrierServerError(
			f"The carrier returned a label for parcel {label.index}; Shipment {doc.name} has {len(specs)}",
			details={"shipment": doc.name},
		)
	parcel = parcels.get(label.index)
	if parcel and parcel.label_file:
		raise CarrierServerError(
			f"Parcel {label.index} of {doc.name} already has label {parcel.tracking_number}; "
			f"the carrier sent {label.tracking_number}",
			details={"shipment": doc.name},
		)
	return parcel or _new_parcel(doc, label.index, specs, carrier=carrier)


def _new_parcel(doc, index: int, specs: dict, *, carrier: str):
	return frappe.get_doc(
		{
			"doctype": "Shipping Parcel",
			"shipment": doc.name,
			"parcel_index": index,
			"is_return": cint(doc.si_is_return),
			"carrier": carrier,
			"status": ParcelStatus.CREATED.value,
			**specs[index],
		}
	)


def _parcel_specs(doc) -> dict[int, dict]:
	"""Weights and dimensions per parcel index; a row with count n is n parcels (as in requests)."""
	specs = {}
	for row in doc.get("shipment_parcel") or []:
		for _copy in range(cint(row.count)):
			specs[len(specs) + 1] = {
				"weight_kg": flt(row.weight, 3),
				"length_cm": flt(row.length, 1),
				"width_cm": flt(row.width, 1),
				"height_cm": flt(row.height, 1),
			}
	return specs


def _parcels_by_index(shipment: str) -> dict:
	rows = frappe.get_all(
		"Shipping Parcel",
		filters={"shipment": shipment, "voided": 0},
		fields=["name", "parcel_index"],
		order_by="parcel_index asc, creation asc",
	)
	return {row.parcel_index: frappe.get_doc("Shipping Parcel", row.name) for row in rows}


def _has_labelled_parcels(shipment: str) -> bool:
	return bool(
		frappe.db.exists("Shipping Parcel", {"shipment": shipment, "voided": 0, "label_file": ("is", "set")})
	)


def _has_reserved_numbers(shipment: str) -> bool:
	return bool(
		frappe.db.exists(
			"Shipping Parcel", {"shipment": shipment, "voided": 0, "tracking_number": ("is", "set")}
		)
	)


def _attach_label(parcel, content: bytes, *, field: str = "label_file", prefix: str = "label") -> str:
	"""Save the label as a private File attached to the parcel; returns its URL."""
	number = re.sub(r"[^A-Za-z0-9_-]", "_", parcel.tracking_number or "")
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{prefix}-{parcel.name}-{number}.pdf",
			"attached_to_doctype": "Shipping Parcel",
			"attached_to_name": parcel.name,
			"attached_to_field": field,
			"is_private": 1,
			"content": content,
		}
	)
	file.insert(ignore_permissions=True)
	return file.file_url


def _carrier_service(config, request) -> str | None:
	"""The carrier product used: the account's product map, else our service level."""
	if not request:
		return None
	customer = request.receiver if request.direction == Direction.OUTBOUND else request.sender
	key = (request.direction, customer.country, request.service)
	return config.product_map.get(key) or request.service.value


def _request_or_none(doc):
	try:
		return build_request(doc)
	except ShippingError:
		return None


def _reference(doc) -> str:
	return doc.si_reference or doc.name


def _register(
	shipment, *, carrier_code, tracking_numbers, label_pdfs, tracking_url, allowed, comment
) -> None:
	"""Labels whose tracking numbers we were given (external labels, manual entry)."""
	numbers = [number.strip() for number in tracking_numbers or [] if number and number.strip()]
	if not numbers:
		frappe.throw(_("Give at least one tracking number."))
	if len(set(numbers)) != len(numbers):
		frappe.throw(_("Each tracking number can be given once."))
	if not carrier_code:
		frappe.throw(_("A carrier code is required."))

	values = frappe.db.get_value(
		"Shipment", shipment, ["docstatus", "si_label_status"], as_dict=True, for_update=True
	)
	if not values:
		frappe.throw(_("Shipment {0} not found").format(shipment))
	if values.docstatus != 1:
		frappe.throw(_("Shipment {0} must be submitted first.").format(shipment))

	keys = [f"{carrier_code}:{number}" for number in numbers]
	owners = dict(
		frappe.get_all(
			"Shipping Parcel",
			filters={"tracking_key": ("in", keys)},
			fields=["tracking_key", "shipment"],
			as_list=True,
		)
	)
	if elsewhere := sorted({owner for owner in owners.values() if owner != shipment}):
		frappe.throw(_("These tracking numbers already belong to Shipment {0}.").format(", ".join(elsewhere)))
	status = _status(values.si_label_status)
	if status == S.LABELLED and len(owners) == len(keys):
		return  # already registered
	if status not in allowed:
		frappe.throw(
			_("Shipment {0} has label status {1}; labels can't be registered now.").format(
				shipment, status.value
			)
		)

	doc = frappe.get_doc("Shipment", shipment)
	count = len(_parcel_specs(doc))
	if len(numbers) != count:
		frappe.throw(
			_(
				"Shipment {0} has {1} parcels; give exactly one tracking number per parcel ({2} given)."
			).format(shipment, count, len(numbers))
		)
	pdfs = list(label_pdfs or [])
	if pdfs and len(pdfs) != len(numbers):
		frappe.throw(_("Give one label PDF per tracking number, or none."))

	labels = [
		ParcelLabel(
			index=index,
			tracking_number=number,
			label=pdfs[index - 1] if pdfs else b"",
			label_format=LabelFormat.PDF_A6_PORTRAIT,
			carrier_label_id=None,
			tracking_url=tracking_url,
		)
		for index, number in enumerate(numbers, start=1)
	]
	if status != S.UNKNOWN:
		# Same path as a carrier label: NOT_REQUESTED/FAILED → REQUESTED → LABELLED.
		_set_status(doc, S.REQUESTED, si_label_requested_at=now_datetime())
	_persist(doc, labels, carrier=carrier_code, carrier_title=_carrier_title(carrier_code))
	_comment(doc, comment.format(", ".join(numbers)))


def _carrier_title(code: str) -> str:
	try:
		return registry.get_adapter(code).display_name()
	except CapabilityError:
		return code  # not a registered carrier: its labels aren't tracked


# --- Internals: Delivery Note


def _shipment_of_delivery_note(delivery_note: str) -> str | None:
	row = frappe.qb.DocType("Shipment Delivery Note")
	shipment = frappe.qb.DocType("Shipment")
	names = (
		frappe.qb.from_(row)
		.join(shipment)
		.on(shipment.name == row.parent)
		.select(shipment.name)
		.where(
			(row.parenttype == "Shipment") & (row.delivery_note == delivery_note) & (shipment.docstatus < 2)
		)
		.orderby(shipment.creation)
		.limit(1)
	).run(pluck=True)
	return names[0] if names else None


def _defaults() -> dict:
	settings = frappe.get_cached_doc("Shipping Settings")
	if not cint(settings.enabled):
		return {}
	return {
		"si_carrier_account": settings.default_account,
		"si_service_level": settings.default_service_level,
	}


def _content_of(delivery_note: str) -> str:
	names = frappe.get_all(
		"Delivery Note Item", filters={"parent": delivery_note}, pluck="item_name", order_by="idx asc"
	)
	return ", ".join(dict.fromkeys(name for name in names if name))[:500] or delivery_note


def _default_parcels(delivery_note: str) -> list[dict]:
	items = frappe.get_all(
		"Delivery Note Item",
		filters={"parent": delivery_note},
		fields=["total_weight", "weight_uom"],
	)
	units = {(item.weight_uom or "").lower() for item in items if flt(item.total_weight)}
	weight = flt(sum(flt(item.total_weight) for item in items), 3)
	if weight <= 0 or units - {"kg"}:
		frappe.throw(_("Delivery Note {0} has no net weight in kg; pass the parcels.").format(delivery_note))
	return [{"weight": weight, "count": 1}]


# --- Internals: plumbing


def _enqueue(method, shipment: str) -> None:
	frappe.enqueue(
		method,
		queue="default",
		job_id=job_id(shipment),
		deduplicate=True,
		enqueue_after_commit=True,
		shipment=shipment,
	)


def _check_write(shipment: str) -> None:
	frappe.has_permission("Shipment", "write", doc=shipment, throw=True)


def _require_manager() -> None:
	# Not frappe.only_for: it lets every user through while tests run.
	if "Shipping Manager" not in frappe.get_roles():
		frappe.throw(_("Only a Shipping Manager can do this."), frappe.PermissionError)


def _comment(doc, message: str) -> None:
	doc.add_comment("Comment", escape_html(message).replace("\n", "<br>"))


def _notify(doc, subject: str) -> None:
	"""A desk notification for every enabled user with the notify role of Shipping Settings."""
	role = frappe.db.get_single_value("Shipping Settings", "notify_role")
	notify(subject, role=role, doctype="Shipment", name=doc.name)


def _commit() -> None:
	# Job boundary: record the state (and release the row lock) before or after a carrier call.
	frappe.db.commit()  # nosemgrep
