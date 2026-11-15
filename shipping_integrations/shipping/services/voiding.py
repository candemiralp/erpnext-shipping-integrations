"""Void and reprint (story 08, ADR-013): labels that won't be used are voided, damaged ones are printed
again from the stored PDF. A tracking number is never reused: a new label means a new Shipment.

Public API: `void_labels`, `duplicate_for_new_label`, `reprint_label`; `before_cancel` is a doc event.
"""

from contextlib import suppress

import frappe
from frappe import _
from frappe.utils import cint, escape_html, format_datetime, getdate, now_datetime, today

from ..core.enums import LabelStatus, ParcelStatus
from ..core.errors import CarrierNotFoundError, ShippingError
from . import accounts, print_runs, registry
from .desk import SHIPPING_ROLES
from .events import emit
from .labels import _check_write, _comment, _set_status, _status, _summary
from .log import notify, write_log

S = LabelStatus
VOIDABLE = frozenset({ParcelStatus.CREATED, ParcelStatus.PRE_ANNOUNCED})  # not with the carrier yet
LABEL_MAY_EXIST = frozenset({S.REQUESTED, S.UNKNOWN, S.LABELLED})

_SAVEPOINT = "si_void_parcel"


# --- Public API


def void_labels(shipment: str, reason: str) -> dict:
	"""Void every non-voided label of `shipment`: at the carrier when it can void, else here only.
	Idempotent: voided parcels are skipped, so after a partial failure it can simply run again.
	Returns `{status, voided, local, failed}` (`failed`: `{parcel, tracking_number, error}`)."""
	reason = (reason or "").strip()
	if not reason:
		frappe.throw(_("Give a reason for voiding the labels."))
	_voidable_parcels(shipment)  # a clear refusal without waiting for the lock
	frappe.db.get_value("Shipment", shipment, "name", for_update=True)
	parcels = _voidable_parcels(shipment)  # the state may have changed while waiting
	doc = frappe.get_doc("Shipment", shipment)

	account = doc.si_carrier_account
	carrier = frappe.db.get_value("Carrier Account", account, "carrier")
	adapter = config = None
	if registry.get_adapter(carrier).capabilities.void:
		try:
			config = accounts.get_account_config(account)
			adapter = accounts.get_adapter(config, reference=("Shipment", doc.name))
		except ShippingError as exc:
			frappe.throw(_("Carrier Account {0} can't be used: {1}").format(account, exc.message))

	voided, local, failed = [], [], []
	for parcel in parcels:
		at_carrier = bool(adapter and parcel.tracking_number)
		try:
			if at_carrier:
				_carrier_void(adapter, config, parcel.tracking_number)
			frappe.db.savepoint(_SAVEPOINT)
			try:
				_mark_voided(parcel.name, reason, at_carrier=at_carrier)
			except Exception:
				frappe.db.rollback(save_point=_SAVEPOINT)
				raise
		except Exception as exc:  # never marked voided; logged, listed, and Void can be pressed again
			write_log(operation="label_void", error=exc, carrier_account=account, reference=_ref(parcel.name))
			failed.append(
				{"parcel": parcel.name, "tracking_number": parcel.tracking_number, "error": _summary(exc)}
			)
			continue
		write_log(
			operation="label_void",
			carrier_account=account,
			reference=_ref(parcel.name),
			response=_("Voided at the carrier")
			if at_carrier
			else _("Voided here only: the carrier has no void"),
		)
		(voided if at_carrier else local).append(parcel.tracking_number or parcel.name)
		print_runs.remove_voided([parcel.name])

	if failed:
		lines = "\n".join(
			f"- {row['parcel']} ({row['tracking_number'] or '-'}): {row['error']}" for row in failed
		)
		_comment(
			doc,
			_(
				"Voiding failed for these parcels, so Shipment {0} stays LABELLED. Press Void labels again:"
			).format(doc.name)
			+ f"\n{lines}",
		)
	else:
		_set_status(doc, S.VOIDED, si_status=ParcelStatus.CANCELLED.value, status="Submitted")
		message = _("Labels voided by {0}. Reason: {1}").format(frappe.session.user, reason)
		if local:
			message += "\n" + _(
				"{0} can't void labels, so these were voided here only. Destroy the printed labels: {1}"
			).format(doc.carrier or carrier, ", ".join(local))
		_comment(doc, message)
		# One event per parcel (ADR-016), also for parcels voided by an earlier, partly failed call.
		for parcel in frappe.get_all(
			"Shipping Parcel",
			filters={"shipment": doc.name, "voided": 1},
			pluck="name",
			order_by="parcel_index asc",
		):
			emit("label_voided", doc.name, parcel, extra={"reason": reason})
	return {"status": doc.si_label_status, "voided": voided, "local": local, "failed": failed}


def duplicate_for_new_label(shipment: str) -> str:
	"""A new draft Shipment for the same Delivery Notes, addresses and parcels, for a new label. The
	VOIDED Shipment is cancelled first: ERPNext allows a Delivery Note in one submitted Shipment only."""
	values = frappe.db.get_value(
		"Shipment", shipment, ["docstatus", "si_label_status"], as_dict=True, for_update=True
	)
	if not values or values.docstatus != 1 or _status(values.si_label_status) != S.VOIDED:
		frappe.throw(_("Only a Shipment whose labels are voided can be duplicated for a new label."))

	old = frappe.get_doc("Shipment", shipment)
	new = frappe.copy_doc(old, ignore_no_copy=False)  # no_copy clears the label and carrier fields
	new.docstatus = 0  # copy_doc keeps it while tests run
	new.si_label_status = S.NOT_REQUESTED.value
	if getdate(new.pickup_date) < getdate(today()):
		new.pickup_date = today()

	old.flags.ignore_permissions = True  # Shipping Users can't cancel; a voided Shipment has nothing left
	old.cancel()
	new.insert()
	_comment(
		old,
		_("Cancelled by {0} and duplicated as {1} for a new label.").format(frappe.session.user, new.name),
	)
	_comment(new, _("Duplicate of {0}, whose labels were voided.").format(old.name))
	return new.name


def reprint_label(parcel: str) -> dict:
	"""Open the stored label again; never a new label from the carrier (that would be a new barcode).
	Returns `{ok, file_url}`, or `{ok: False, message}` when the file is gone: not thrown, so the log
	and the managers' notification are kept."""
	row = frappe.db.get_value(
		"Shipping Parcel",
		parcel,
		["name", "voided", "label_file", "tracking_number", "print_count"],
		as_dict=True,
	)
	if not row:
		frappe.throw(_("Shipping Parcel {0} not found").format(parcel))
	if row.voided:
		frappe.throw(_("Parcel {0} is voided; its label can't be printed again.").format(parcel))
	try:
		print_runs.read_label(parcel)
	except print_runs.LabelProblem as exc:
		message = _(
			"The label of parcel {0} can't be reprinted: {1}. A Shipping Manager has been notified. Don't "
			"request a new label: it would get a new barcode."
		).format(row.tracking_number or parcel, str(exc))
		write_log(operation="label_reprint", error=message, reference=_ref(parcel))
		notify(
			_("Parcel {0}: the stored label can't be reprinted").format(parcel),
			role="Shipping Manager",
			doctype="Shipping Parcel",
			name=parcel,
		)
		return {"ok": False, "message": message}

	when, user = now_datetime(), frappe.session.user
	frappe.db.set_value(
		"Shipping Parcel",
		parcel,
		{"printed_at": when, "printed_by": user, "print_count": cint(row.print_count) + 1},
	)
	frappe.get_doc("Shipping Parcel", parcel).add_comment(
		"Comment", escape_html(_("Reprinted by {0} at {1}").format(user, format_datetime(when)))
	)
	return {"ok": True, "file_url": row.label_file}


# --- Doc event


def before_cancel(doc, method=None):
	"""A Shipment whose labels may exist at the carrier can't be cancelled: void them first."""
	status = _status(doc.si_label_status)
	labelled = frappe.db.exists(
		"Shipping Parcel", {"shipment": doc.name, "voided": 0, "label_file": ("is", "set")}
	)
	if status in LABEL_MAY_EXIST or labelled:
		frappe.throw(
			_(
				"Shipment {0} has labels that are not voided (label status {1}). Void the labels first."
			).format(doc.name, status.value),
			title=_("Void the labels first"),
		)


# --- Internals


def _voidable_parcels(shipment: str) -> list:
	values = frappe.db.get_value("Shipment", shipment, ["docstatus", "si_label_status"], as_dict=True)
	if not values:
		frappe.throw(_("Shipment {0} not found").format(shipment))
	status = _status(values.si_label_status)
	if values.docstatus != 1 or status != S.LABELLED:
		frappe.throw(
			_(
				"Only the labels of a submitted Shipment with label status LABELLED can be voided; "
				"{0} is {1}."
			).format(shipment, status.value)
		)
	parcels = frappe.get_all(
		"Shipping Parcel",
		filters={"shipment": shipment, "voided": 0},
		fields=["name", "tracking_number", "status"],
		order_by="parcel_index asc, creation asc",
	)
	for parcel in parcels:
		if ParcelStatus(parcel.status or ParcelStatus.CREATED.value) not in VOIDABLE:
			frappe.throw(
				_("Parcel {0} is already with the carrier; create a return instead").format(
					parcel.tracking_number or parcel.name
				)
			)
	return parcels


def _carrier_void(adapter, config, tracking_number: str) -> None:
	with suppress(CarrierNotFoundError):  # already gone at the carrier: as good as voided
		adapter.void(config, tracking_number)


def _mark_voided(parcel: str, reason: str, *, at_carrier: bool) -> None:
	doc = frappe.get_doc("Shipping Parcel", parcel)
	doc.update({"voided": 1, "status": ParcelStatus.CANCELLED.value, "next_poll_at": None})
	doc.save(ignore_permissions=True)  # a Version keeps the change
	message = _("Voided by {0}. Reason: {1}").format(frappe.session.user, reason)
	if not at_carrier:
		message += " " + _("The carrier has no void: destroy the printed label.")
	doc.add_comment("Comment", escape_html(message))


def _ref(parcel: str) -> tuple[str, str]:
	return ("Shipping Parcel", parcel)


# --- Desk actions (each checks permission on its target)


@frappe.whitelist()
def void(shipment: str, reason: str) -> dict:
	if not set(SHIPPING_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only Shipping Users and Managers can void labels."), frappe.PermissionError)
	_check_write(shipment)
	return void_labels(shipment, reason)


@frappe.whitelist()
def duplicate(shipment: str) -> str:
	_check_write(shipment)
	frappe.has_permission("Shipment", "create", throw=True)
	return duplicate_for_new_label(shipment)


@frappe.whitelist()
def reprint(parcel: str) -> dict:
	frappe.has_permission("Shipping Parcel", "read", doc=parcel, throw=True)
	return reprint_label(parcel)
