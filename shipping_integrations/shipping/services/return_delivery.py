"""Return label delivery (story 13, ADR-018): the customer gets the return label, or the return code, by
email, once.

On-request returns are emailed automatically: this app registers its own outbox handler
(`on_return_label_created`) for `return_label_created`, like any consumer would. In-the-box returns
travel in the parcel, so they are emailed only by hand, when the customer lost the label.

The email holds only what the return needs: the Email Template is rendered with a minimal context, and
the label PDFs (or only the code, for return codes) go as attachments of their private Files. Frappe
embeds the file content when it sends; the email never holds a link.

Public API (documented in the README): `send_return_label`.
"""

import frappe
from frappe import _
from frappe.email.doctype.email_account.email_account import EmailAccount
from frappe.utils import (
	add_to_date,
	cint,
	format_datetime,
	formatdate,
	getdate,
	now_datetime,
	today,
	validate_email_address,
)

from ..core.enums import LabelStatus
from ..core.events import DeliverLater
from . import desk, labels, registry, returns
from .log import log_once

S = LabelStatus
CONTEXT_KEYS = ("customer_name", "shipment", "original_shipment", "return_code", "expires_on", "carrier")

_SAVEPOINT = "si_return_email"
_PARCEL_FIELDS = ["name", "carrier", "label_file", "return_code", "return_code_file", "return_expires_on"]


class ReturnEmailError(frappe.ValidationError):
	"""The email could not be queued. It is commented on the Shipment and logged; Retry email sends it."""


# --- Public API


def send_return_label(return_shipment: str, *, to: str | None = None, resend: bool = False) -> str:
	"""Email the return label (or return code) of `return_shipment` to the customer; returns the address.

	The address is `to`, else the email of the original Shipment's delivery contact or address. Refused
	with a translated `ValidationError`, nothing sent, when it was sent already and `resend` is false,
	when the label has expired, when the carrier doesn't allow sharing the code yet, or without a valid
	address or an Email Template. A failure to queue the email is commented and logged, and raises
	`ReturnEmailError`. No permission check: the desk action checks."""
	if not frappe.db.get_value("Shipment", return_shipment, "name", for_update=True):
		frappe.throw(_("Shipment {0} not found").format(return_shipment))
	doc = frappe.get_doc("Shipment", return_shipment)
	parcels = _parcels(doc.name)
	if problem := _problem(doc, parcels, resend=resend):
		frappe.throw(problem)
	recipient = _valid_address(to or _default_recipient(doc))
	template = frappe.get_doc("Email Template", _template())
	context = _context(doc, parcels)
	_queue(
		doc,
		recipient,
		subject=template.get_formatted_subject(context),
		message=template.get_formatted_response(context),
		attachments=_attachments(parcels),
		template=template.name,
	)

	first = (doc.si_return_email_to, doc.si_return_email_sent_at)
	doc.db_set({"si_return_email_sent_at": now_datetime(), "si_return_email_to": recipient}, notify=True)
	if resend and first[1]:
		labels._comment(
			doc,
			_("Return label sent again to {0} by {1}. It was first sent to {2} on {3}.").format(
				recipient, frappe.session.user, first[0], format_datetime(first[1])
			),
		)
	return recipient


# --- Outbox handler (hooks.py: shipping_event_handlers)


def on_return_label_created(event: dict) -> None:
	"""Email an on-request return's label once it exists. Each parcel has its own event: the first one
	sends, the others find it sent. A return code the carrier doesn't allow sharing yet is delivered
	later (`DeliverLater`). Problems a person must fix (no address, no template) are commented; a
	failure to queue is commented and logged by `send_return_label`. Anything else raises, and the
	outbox retries it."""
	name = event["shipment"]
	row = frappe.db.get_value(
		"Shipment",
		name,
		["docstatus", "si_return_mode", "si_label_status", "si_return_email_sent_at"],
		as_dict=True,
	)
	if (
		not row
		or row.docstatus != 1
		or row.si_return_mode != returns.ON_REQUEST
		or row.si_label_status != S.LABELLED.value
		or row.si_return_email_sent_at
	):
		return
	if (at := _code_ready_at(_parcels(name))) and at > now_datetime():
		raise DeliverLater(at)
	try:
		send_return_label(name)
	except ReturnEmailError:
		return  # commented and logged; Retry email on the Shipment
	except frappe.ValidationError as exc:
		labels._comment(
			frappe.get_doc("Shipment", name),
			_("The return label was not emailed: {0} Fix this, then use Retry email.").format(
				returns._message(exc)
			),
		)


# --- Internals


def _parcels(shipment: str) -> list:
	return frappe.get_all(
		"Shipping Parcel",
		filters={"shipment": shipment, "voided": 0},
		fields=_PARCEL_FIELDS,
		order_by="parcel_index asc",
	)


def _problem(doc, parcels: list, *, resend: bool = False) -> str | None:
	"""Why the return label of `doc` can't be emailed now, or None."""
	if not cint(doc.si_is_return) or not doc.si_return_against:
		return _("Shipment {0} is not a return.").format(doc.name)
	if doc.docstatus != 1 or doc.si_label_status != S.LABELLED.value:
		return _("Return {0} has no label to send (label status {1}).").format(doc.name, doc.si_label_status)
	if not parcels or not all(parcel.return_code_file or parcel.label_file for parcel in parcels):
		return _("Return {0} has a parcel without a label file.").format(doc.name)
	if doc.si_return_email_sent_at and not resend:
		return _("The return label was already sent to {0} on {1}. Use Resend return label.").format(
			doc.si_return_email_to, format_datetime(doc.si_return_email_sent_at)
		)
	if (expires := _expires_on(parcels)) and expires < getdate(today()):
		return _(
			"The return label expired on {0}. Void this return and create a new return label instead."
		).format(formatdate(expires))
	if (at := _code_ready_at(parcels)) and at > now_datetime():
		return _("The carrier allows sharing the return code from {0}. Send it then.").format(
			format_datetime(at)
		)
	if not _template():
		return _("Set a Return Email Template in Shipping Settings first.")
	return None


def _expires_on(parcels: list):
	dates = [getdate(parcel.return_expires_on) for parcel in parcels if parcel.return_expires_on]
	return min(dates, default=None)


def _code_ready_at(parcels: list):
	"""When the carrier allows sharing the return codes (`Capabilities.return_code_delay` after the code
	was stored), or None when there is no such rule."""
	ready = None
	for parcel in parcels:
		adapter = registry.get_adapters().get(parcel.carrier or "")
		delay = adapter.capabilities.return_code_delay if adapter else None
		if not (parcel.return_code_file and delay):
			continue
		created = _file(parcel, parcel.return_code_file).creation
		at = add_to_date(created, seconds=delay.total_seconds())
		ready = max(ready, at) if ready else at
	return ready


def _template() -> str | None:
	return frappe.db.get_single_value("Shipping Settings", "return_email_template")


def _default_recipient(doc) -> str | None:
	"""The email of the original Shipment's delivery contact, else of its Contact, else of its Address."""
	original = frappe.db.get_value(
		"Shipment",
		doc.si_return_against,
		["delivery_contact_email", "delivery_contact_name", "delivery_address_name"],
		as_dict=True,
	)
	if not original:
		return None
	return (
		original.delivery_contact_email
		or (
			original.delivery_contact_name
			and frappe.db.get_value("Contact", original.delivery_contact_name, "email_id")
		)
		or (
			original.delivery_address_name
			and frappe.db.get_value("Address", original.delivery_address_name, "email_id")
		)
		or None
	)


def _valid_address(address: str | None) -> str:
	"""Exactly one valid email address."""
	address = (address or "").strip()
	if not address:
		frappe.throw(
			_("The customer has no email address. Give one, or add it to the delivery contact or address.")
		)
	if any(separator in address for separator in ",;") or validate_email_address(address) != address:
		frappe.throw(_("{0} is not a valid email address.").format(frappe.bold(address)))
	return address


def _context(doc, parcels: list) -> dict:
	"""What the Email Template may use: only what the return needs. No prices, items or addresses."""
	expires = _expires_on(parcels)
	codes = [parcel.return_code for parcel in parcels if parcel.return_code_file and parcel.return_code]
	return {
		"customer_name": _customer_name(doc.si_return_against),
		"shipment": doc.name,
		"original_shipment": doc.si_return_against,
		"return_code": ", ".join(codes) or None,
		"expires_on": formatdate(expires) if expires else None,
		"carrier": doc.carrier or (parcels[0].carrier if parcels else None),
	}


def _customer_name(original: str) -> str | None:
	row = frappe.db.get_value(
		"Shipment", original, ["delivery_contact_name", "delivery_to_type", "delivery_customer"], as_dict=True
	)
	if not row:
		return None
	if row.delivery_contact_name and (
		name := frappe.db.get_value("Contact", row.delivery_contact_name, "full_name")
	):
		return name
	if row.delivery_to_type == "Customer" and row.delivery_customer:
		return frappe.db.get_value("Customer", row.delivery_customer, "customer_name")
	return None


def _attachments(parcels: list) -> list[dict]:
	"""The private Files to attach, by id: Frappe embeds their content when it sends the email. A return
	code goes alone, without the full label (ADR-017: share only the code)."""
	return [{"fid": _file(parcel, parcel.return_code_file or parcel.label_file).name} for parcel in parcels]


def _file(parcel, file_url: str):
	row = frappe.db.get_value(
		"File",
		{"file_url": file_url, "attached_to_doctype": "Shipping Parcel", "attached_to_name": parcel.name},
		["name", "is_private", "creation"],
		as_dict=True,
	)
	if not row or not row.is_private:
		frappe.throw(_("The label file of parcel {0} is missing or not private.").format(parcel.name))
	return row


def _queue(doc, recipient: str, *, subject: str, message: str, attachments: list, template: str) -> None:
	"""A Communication on the return Shipment (its timeline) and the queued email. On a failure nothing
	of it is kept: the failure is commented and logged, and `ReturnEmailError` is raised."""
	frappe.db.savepoint(_SAVEPOINT)
	try:
		sender = _sender()
		communication = frappe.get_doc(
			{
				"doctype": "Communication",
				"communication_type": "Communication",
				"communication_medium": "Email",
				"sent_or_received": "Sent",
				"subject": subject,
				"content": message,
				"sender": sender,
				"recipients": recipient,
				"reference_doctype": "Shipment",
				"reference_name": doc.name,
				"email_template": template,
			}
		).insert(ignore_permissions=True)
		frappe.sendmail(
			recipients=[recipient],
			sender=sender,
			subject=subject,
			message=message,
			reference_doctype="Shipment",
			reference_name=doc.name,
			communication=communication.name,
			attachments=attachments,
		)
	except Exception as exc:  # the email isn't queued: record it, the user retries
		frappe.db.rollback(save_point=_SAVEPOINT)
		log_once("return_email", doc.name, error=exc, reference=("Shipment", doc.name))
		text = _("The return label could not be emailed to {0}: {1}. Use Retry email.").format(
			recipient, returns._message(exc)
		)
		labels._comment(doc, text)
		frappe.throw(text, ReturnEmailError)


def _sender() -> str:
	"""Shipping Settings' Return Email Sender, else the default outgoing account."""
	account = frappe.db.get_single_value("Shipping Settings", "return_email_sender")
	if account:
		row = frappe.db.get_value("Email Account", account, ["email_id", "enable_outgoing"], as_dict=True)
		if not (row and row.enable_outgoing):
			frappe.throw(_("Email Account {0} can't send email.").format(account), frappe.OutgoingEmailError)
		return row.email_id
	return EmailAccount.find_outgoing(match_by_doctype="Shipment", _raise_error=True).default_sender


# --- Desk actions (each checks permission on its target)


def _check_role() -> None:
	if not set(desk.SHIPPING_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only Shipping Users and Managers can send return labels."), frappe.PermissionError)


@frappe.whitelist()
def get_return_email_state(shipment: str) -> dict:
	"""For the return Shipment's form: whether and to whom the label was sent, the address it would go
	to, and why it can't be sent now (`problem`) when not sent yet."""
	frappe.has_permission("Shipment", "read", doc=shipment, throw=True)
	doc = frappe.get_doc("Shipment", shipment)
	return {
		"mode": doc.si_return_mode,
		"sent_at": doc.si_return_email_sent_at,
		"sent_to": doc.si_return_email_to,
		"recipient": _default_recipient(doc) if doc.si_return_against else None,
		"problem": _problem(doc, _parcels(doc.name), resend=True),
	}


@frappe.whitelist()
def send_return_label_from_desk(shipment: str, to: str | None = None, resend: int | str = 0) -> dict:
	"""Send (or with `resend`, send again) the return label. `{ok, recipient}`, or `{ok: False, message}`
	when the email couldn't be queued: the request then keeps the comment and the log."""
	_check_role()
	frappe.has_permission("Shipment", "write", doc=shipment, throw=True)
	try:
		recipient = send_return_label(shipment, to=(to or "").strip() or None, resend=bool(cint(resend)))
	except ReturnEmailError as exc:
		frappe.clear_last_message()
		return {"ok": False, "message": returns._message(exc)}
	return {"ok": True, "recipient": recipient}
