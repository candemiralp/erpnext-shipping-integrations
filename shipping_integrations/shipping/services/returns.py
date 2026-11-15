"""Return shipments (story 12, ADR-017): a return is a Shipment in the other direction, so labels,
tracking, print runs and events are the outbound ones.

The return Shipment's pickup side is the customer (the original delivery address and contact), its
delivery side the company's return address. `build_request` swaps sender and receiver for it.

Public API (documented in the README): `create_return`, `register_customer_return`.
"""

import frappe
from frappe import _
from frappe.contacts.doctype.address.address import render_address
from frappe.utils import cint, flt, today

from ..core.enums import Direction, LabelStatus, ServiceLevel
from ..core.errors import CapabilityError, ShippingError
from . import accounts, desk, labels, registry
from .log import write_log

S = LabelStatus
ON_REQUEST = "On request"
IN_THE_BOX = "In the box"
MODES = (ON_REQUEST, IN_THE_BOX)
IN_THE_BOX_REASON = "in the box"
# A return whose label is (or may be) on its way: Retry return label has nothing to do.
ACTIVE = frozenset({S.REQUESTED, S.LABELLED, S.UNKNOWN})

_SAVEPOINT = "si_return_in_the_box"


def job_id(shipment: str) -> str:
	return f"si_return::{shipment}"


# --- Public API


def create_return(
	original_shipment: str,
	*,
	parcels: list[dict] | None = None,
	reason: str | None = None,
	mode: str = ON_REQUEST,
) -> str:
	"""Create, submit and label a return of `original_shipment`; returns the return Shipment's name.

	The original must be a submitted, LABELLED outbound Shipment, and the caller needs write permission
	on it. Idempotent: an open return (submitted, label not voided) is returned instead of a second one,
	and its label is requested again when it isn't labelled yet. `parcels` are Shipment Parcel rows
	(`weight` in kg, `count`, optional `length`/`width`/`height` in cm); default: one parcel with the
	original's first parcel weight. Raises `CapabilityError` when the account has no return product for
	the customer's country."""
	frappe.has_permission("Shipment", "write", doc=original_shipment, throw=True)
	return _create_return(
		original_shipment, parcels=parcels, reason=reason, mode=mode, ignore_permissions=False
	)


def register_customer_return(
	original_shipment: str,
	*,
	carrier_code: str,
	tracking_numbers: list[str],
	parcels: list[dict] | None = None,
	reason: str | None = None,
) -> str:
	"""The fallback when there is no return product: the customer ships the parcel and gives us the
	tracking number. Creates the return Shipment without a Carrier Account (so no carrier label is
	asked for) and registers the number on it (story 05's `register_external_label`). Idempotent like
	`create_return`; returns the return Shipment's name."""
	frappe.has_permission("Shipment", "write", doc=original_shipment, throw=True)
	original = _original(original_shipment)
	if existing := _open_return(original.name):
		if frappe.db.get_value("Shipment", existing, "si_carrier_account"):
			frappe.throw(
				_("Shipment {0} already has return {1} with a carrier label.").format(original.name, existing)
			)
		name = existing
	else:
		doc = _new_return(original, account=None, parcels=parcels, mode=ON_REQUEST)
		doc.insert()
		doc.submit()
		_comment_both(original, doc.name, reason)
		name = doc.name
	labels.register_external_label(name, carrier_code=carrier_code, tracking_numbers=tracking_numbers)
	return name


# --- In the box (called by the label workflow)


def queue_in_the_box_return(doc) -> None:
	"""After an outbound label: queue its in-the-box return when the account wants one. Runs as its
	own job, so a failing return label never touches the outbound label."""
	account = doc.si_carrier_account
	if not account or frappe.db.get_value("Carrier Account", account, "return_mode_default") != IN_THE_BOX:
		return
	if problem := _in_the_box_problem(doc):
		labels._comment(doc, problem)
		return
	frappe.enqueue(
		create_in_the_box_return,
		queue="default",
		job_id=job_id(doc.name),
		deduplicate=True,
		enqueue_after_commit=True,
		shipment=doc.name,
	)


def create_in_the_box_return(shipment: str) -> None:
	"""The follow-up job. A failure is logged and commented on the outbound Shipment, whose label state
	is never changed; **Retry return label** runs it again."""
	frappe.db.savepoint(_SAVEPOINT)
	try:
		_create_return(shipment, reason=IN_THE_BOX_REASON, mode=IN_THE_BOX, ignore_permissions=True)
	except Exception as exc:  # isolated from the outbound label: log, comment, keep going
		frappe.db.rollback(save_point=_SAVEPOINT)
		write_log(
			operation="return_in_the_box",
			error=exc,
			carrier_account=frappe.db.get_value("Shipment", shipment, "si_carrier_account"),
			reference=("Shipment", shipment),
		)
		labels._comment(
			frappe.get_doc("Shipment", shipment),
			_("The in-the-box return label could not be created: {0}. Use Retry return label.").format(
				_message(exc)
			),
		)
	_commit()


# --- Internals


def _create_return(original_shipment, *, parcels=None, reason=None, mode, ignore_permissions) -> str:
	if mode not in MODES:
		frappe.throw(_("Unknown return mode {0}").format(mode))
	original = _original(original_shipment)
	if existing := _open_return(original.name):
		status = frappe.db.get_value("Shipment", existing, "si_label_status")
		if S(status) in labels.REQUESTABLE and frappe.db.get_value(
			"Shipment", existing, "si_carrier_account"
		):
			labels.request_labels(existing)
		return existing

	if not original.si_carrier_account:
		frappe.throw(_("Shipment {0} has no Carrier Account.").format(original.name))
	service = _return_service(original)
	doc = _new_return(original, account=original.si_carrier_account, parcels=parcels, mode=mode)
	doc.si_service_level = service.value
	doc.insert(ignore_permissions=ignore_permissions)
	doc.flags.ignore_permissions = ignore_permissions
	doc.submit()
	_comment_both(original, doc.name, reason)
	labels.request_labels(doc.name)
	return doc.name


def _original(name: str):
	"""The original Shipment, row-locked, checked to be a labelled outbound Shipment."""
	if not frappe.db.get_value("Shipment", name, "name", for_update=True):
		frappe.throw(_("Shipment {0} not found").format(name))
	doc = frappe.get_doc("Shipment", name)
	if cint(doc.si_is_return):
		frappe.throw(_("Shipment {0} is a return itself; create the return from the original.").format(name))
	if doc.docstatus != 1:
		frappe.throw(_("Shipment {0} must be submitted before a return can be created.").format(name))
	if doc.si_label_status != S.LABELLED.value:
		frappe.throw(
			_("Shipment {0} has label status {1}; a return needs a labelled Shipment.").format(
				name, doc.si_label_status
			)
		)
	return doc


def _open_return(original: str) -> str | None:
	"""The original's open return: submitted and its label not voided (a voided one allows a new one)."""
	names = frappe.get_all(
		"Shipment",
		filters={
			"si_return_against": original,
			"si_is_return": 1,
			"docstatus": 1,
			"si_label_status": ("!=", S.VOIDED.value),
		},
		order_by="creation asc",
		limit=1,
		pluck="name",
	)
	return names[0] if names else None


def _return_service(original) -> ServiceLevel:
	"""STANDARD (or the account's only return service) when the account has a return product for the
	customer's country, else the story's `CapabilityError`."""
	config = accounts.get_account_config(original.si_carrier_account)
	adapter = registry.get_adapter(config.carrier)(None)
	origin = _country_code(original.delivery_address_name)
	destination = _country_code(_return_address(original.si_carrier_account))
	available = frozenset()
	if Direction.RETURN in adapter.capabilities.directions:
		available = adapter.available_services(
			config, origin=origin, destination=destination, direction=Direction.RETURN
		)
	if not available:
		raise CapabilityError(
			_(
				"No return product for {0} on this account. Ask the customer to ship it and register "
				"their tracking number"
			).format(origin or _("this country")),
			details={"shipment": original.name, "origin": origin, "destination": destination},
		)
	if ServiceLevel.STANDARD in available:
		return ServiceLevel.STANDARD
	return min(available, key=lambda service: service.value)


def _in_the_box_problem(doc) -> str | None:
	"""Why no in-the-box return is made for outbound `doc`, or None."""
	try:
		config = accounts.get_account_config(doc.si_carrier_account)
		if not registry.get_adapter(config.carrier).capabilities.return_in_box:
			return _("Carrier {0} has no in-the-box returns; no return label was made.").format(
				config.carrier
			)
		_return_service(doc)
	except ShippingError as exc:
		return _("No in-the-box return label: {0}").format(exc.message)
	return None


def _new_return(original, *, account, parcels, mode):
	"""A draft return Shipment of `original`: pickup = the customer, delivery = the return address."""
	company = frappe.db.get_value("Carrier Account", original.si_carrier_account, "company")
	return_address = _return_address(original.si_carrier_account)
	party_type = original.delivery_to_type
	doc = frappe.new_doc("Shipment")
	doc.update(
		{
			"pickup_from_type": party_type,
			f"pickup_{frappe.scrub(party_type)}": original.get(f"delivery_{frappe.scrub(party_type)}"),
			"pickup_address_name": original.delivery_address_name,
			"pickup_address": original.delivery_address,
			"pickup_contact_name": original.delivery_contact_name,
			"pickup_contact_email": original.delivery_contact_email,
			"pickup_contact": original.delivery_contact,
			"delivery_to_type": "Company",
			"delivery_company": company or original.pickup_company,
			"delivery_address_name": return_address,
			# The account's address: a Shipping User needn't be able to read it (like the account).
			"delivery_address": render_address(return_address, check_permissions=False),
			"pickup_date": today(),
			"shipment_type": original.shipment_type,
			"value_of_goods": original.value_of_goods,
			"description_of_content": original.description_of_content,
			"si_carrier_account": account,
			"si_service_level": ServiceLevel.STANDARD.value,
			"si_is_return": 1,
			"si_return_against": original.name,
			"si_return_mode": mode,
		}
	)
	if party_type == "Company":
		doc.pickup_contact_person = original.pickup_contact_person or frappe.session.user
	for row in parcels or _default_parcels(original):
		doc.append("shipment_parcel", row)
	return doc


def _default_parcels(original) -> list[dict]:
	rows = original.get("shipment_parcel") or []
	if not rows:
		frappe.throw(_("Shipment {0} has no parcels; give the return parcels.").format(original.name))
	first = rows[0]
	return [
		{
			"weight": flt(first.weight, 3),
			"length": first.length,
			"width": first.width,
			"height": first.height,
			"count": 1,
		}
	]


def _return_address(account: str | None) -> str | None:
	if not account:
		return None
	values = frappe.db.get_value(
		"Carrier Account", account, ["return_address", "sender_address"], as_dict=True
	)
	return values and (values.return_address or values.sender_address)


def _country_code(address: str | None) -> str | None:
	country = address and frappe.db.get_value("Address", address, "country")
	return country and (frappe.db.get_value("Country", country, "code") or "").upper()


def _comment_both(original, return_name: str, reason: str | None) -> None:
	reason = (reason or "").strip()
	suffix = " " + _("Reason: {0}").format(reason) if reason else ""
	labels._comment(original, _("Return {0} created.").format(return_name) + suffix)
	labels._comment(
		frappe.get_doc("Shipment", return_name), _("Return of {0}.").format(original.name) + suffix
	)


def _commit() -> None:
	# Job boundary: the return (or the failure's log and comment) is recorded.
	frappe.db.commit()  # nosemgrep


def _message(exc: BaseException) -> str:
	if isinstance(exc, ShippingError):
		return exc.message
	return frappe.utils.strip_html(str(exc)) or type(exc).__name__


# --- Desk actions (each checks permission on its target)


def _check_role() -> None:
	if not set(desk.SHIPPING_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only Shipping Users and Managers can create returns."), frappe.PermissionError)


@frappe.whitelist()
def create_return_from_desk(
	shipment: str, parcels: str | list | None = None, reason: str | None = None
) -> dict:
	"""`{ok, shipment}`, or `{ok: False, no_product: True, message}` when the account has no return
	product for the customer's country (the dialog then offers to register the customer's number)."""
	_check_role()
	frappe.has_permission("Shipment", "create", throw=True)
	rows = frappe.parse_json(parcels) if isinstance(parcels, str) else parcels
	try:
		name = create_return(shipment, parcels=rows or None, reason=reason)
	except CapabilityError as exc:
		return {"ok": False, "no_product": True, "message": exc.message}
	return {"ok": True, "shipment": name}


@frappe.whitelist()
def register_customer_return_from_desk(
	shipment: str,
	carrier_code: str,
	tracking_numbers: str | list,
	parcels: str | list | None = None,
	reason: str | None = None,
) -> str:
	_check_role()
	frappe.has_permission("Shipment", "create", throw=True)
	numbers = frappe.parse_json(tracking_numbers) if isinstance(tracking_numbers, str) else tracking_numbers
	if isinstance(numbers, str):
		numbers = [numbers]
	rows = frappe.parse_json(parcels) if isinstance(parcels, str) else parcels
	return register_customer_return(
		shipment,
		carrier_code=(carrier_code or "").strip(),
		tracking_numbers=numbers or [],
		parcels=rows or None,
		reason=reason,
	)


@frappe.whitelist()
def retry_return_label(shipment: str) -> str:
	"""Retry return label (in the box): the same as the follow-up job, but as the user."""
	_check_role()
	frappe.has_permission("Shipment", "create", throw=True)
	try:
		return create_return(shipment, reason=IN_THE_BOX_REASON, mode=IN_THE_BOX)
	except CapabilityError as exc:
		frappe.throw(exc.message)


@frappe.whitelist()
def get_return_state(shipment: str) -> dict:
	"""For the Shipment form: the account's return mode, the returns, and whether to offer a retry."""
	frappe.has_permission("Shipment", "read", doc=shipment, throw=True)
	account = frappe.db.get_value("Shipment", shipment, "si_carrier_account")
	mode = account and frappe.db.get_value("Carrier Account", account, "return_mode_default")
	returns = frappe.get_all(
		"Shipment",
		filters={"si_return_against": shipment, "si_is_return": 1, "docstatus": 1},
		fields=["name", "si_label_status", "si_return_mode"],
		order_by="creation asc",
	)
	active = any(row.si_label_status in {status.value for status in ACTIVE} for row in returns)
	return {"mode": mode or "None", "returns": returns, "retry": mode == IN_THE_BOX and not active}
