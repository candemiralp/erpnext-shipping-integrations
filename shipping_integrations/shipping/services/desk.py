"""Label UX (story 06a): ship a Delivery Note in one step, a Shipment's labels on its form, printing,
and the rows of the shipping desk report. Every desk action checks permission on its target."""

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import add_days, cint, flt, getdate, strip_html, today

from ..core.enums import LabelStatus
from . import labels, print_runs
from .shipments import label_problems

S = LabelStatus
_SAVEPOINT = "si_ship_delivery_note"
SHIPPING_ROLES = ("Shipping User", "Shipping Manager")

# Shipping status of a Delivery Note (values of the desk's Status filter).
NOT_SHIPPED = "Not shipped"
DRAFT = "Shipment draft"
AWAITING = "Awaiting label"
UNKNOWN = "Label unknown"
FAILED = "Label failed"
VOIDED = "Label voided"
NOT_PRINTED = "Labelled, not printed"
PRINTED = "Printed"
NOT_REQUIRED = "Not required"
STATUSES = (NOT_SHIPPED, DRAFT, AWAITING, UNKNOWN, FAILED, NOT_PRINTED, PRINTED, VOIDED, NOT_REQUIRED)
TO_DO = "To do"  # every status that still needs someone
DONE = frozenset({PRINTED, NOT_REQUIRED, VOIDED})


# --- Ship with carrier


def ship_delivery_note(
	delivery_note: str, *, account: str | None = None, service: str | None = None, parcels=None
) -> dict:
	"""Create (or reuse) the Delivery Note's Shipment, submit it and request its label.

	Returns `{shipment, submitted, queued, problems, message}`. A Shipment that can't be submitted
	stays a draft with every problem listed; nothing is thrown, so the draft is kept."""
	values = frappe.db.get_value(
		"Delivery Note", delivery_note, ["docstatus", "is_return", "si_no_shipment_needed"], as_dict=True
	)
	if not values:
		frappe.throw(_("Delivery Note {0} not found").format(delivery_note))
	if values.docstatus != 1:
		frappe.throw(_("Submit Delivery Note {0} before shipping it.").format(delivery_note))
	if values.is_return:
		frappe.throw(
			_("Delivery Note {0} is a return; returns are shipped from the Shipment.").format(delivery_note)
		)
	if values.si_no_shipment_needed:
		frappe.throw(_("Delivery Note {0} is marked No Shipment Needed.").format(delivery_note))

	messages = len(frappe.local.message_log)
	shipment = labels.create_shipment_from_delivery_note(
		delivery_note, account=account, service=service, parcels=parcels, submit=False
	)
	del frappe.local.message_log[messages:]  # the draft's warnings come back as `problems`
	doc = frappe.get_doc("Shipment", shipment)
	if doc.docstatus == 0 and (problems := _submit(doc)):
		return {
			"shipment": shipment,
			"submitted": False,
			"queued": False,
			"problems": problems,
			"message": _("Shipment {0} is saved as a draft. Fix these problems, then submit it:").format(
				shipment
			),
		}

	refusal = labels.label_refusal(shipment)
	if refusal is None:
		labels.request_labels(shipment)
	return {
		"shipment": shipment,
		"submitted": True,
		"queued": refusal is None,
		"problems": [],
		"message": refusal or _("Shipment {0} is submitted; the label is being created.").format(shipment),
	}


def _submit(doc) -> list[str]:
	"""Submit `doc`; on failure undo it and return the problems instead."""
	if problems := label_problems(doc):
		return problems
	messages = len(frappe.local.message_log)
	frappe.db.savepoint(_SAVEPOINT)
	try:
		doc.submit()
	except frappe.ValidationError as exc:
		frappe.db.rollback(save_point=_SAVEPOINT)
		del frappe.local.message_log[messages:]
		return [strip_html(str(exc)) or type(exc).__name__]
	return []


def delivery_note_shipping(delivery_note: str) -> dict:
	"""What the Delivery Note form needs: its Shipment and shipping status, and the Ship defaults."""
	dn = frappe.db.get_value(
		"Delivery Note",
		delivery_note,
		["name", "docstatus", "is_return", "si_no_shipment_needed"],
		as_dict=True,
	)
	shipment = _active_shipments([delivery_note]).get(delivery_note)
	counts = _parcel_counts([shipment.name] if shipment else [])
	settings = frappe.get_cached_doc("Shipping Settings")
	return {
		"shipment": shipment.name if shipment else None,
		"status": _status(dn, shipment, counts.get(shipment.name) if shipment else None),
		"label_error": shipment.si_label_error if shipment else None,
		"can_ship": bool(
			dn.docstatus == 1 and not dn.is_return and not shipment and not dn.si_no_shipment_needed
		),
		"enabled": cint(settings.enabled),
		"account": settings.default_account if cint(settings.enabled) else None,
		"service": (settings.default_service_level if cint(settings.enabled) else None) or "STANDARD",
		"weight_kg": _net_weight_kg(delivery_note),
	}


def _net_weight_kg(delivery_note: str) -> float | None:
	items = frappe.get_all(
		"Delivery Note Item", filters={"parent": delivery_note}, fields=["total_weight", "weight_uom"]
	)
	units = {(item.weight_uom or "").lower() for item in items if flt(item.total_weight)}
	weight = flt(sum(flt(item.total_weight) for item in items), 3)
	return weight if weight > 0 and not units - {"kg"} else None


# --- Labels on the Shipment


def shipment_labels(shipment: str) -> list[dict]:
	"""The Shipment's parcels for its Labels section, in parcel order."""
	rows = frappe.get_all(
		"Shipping Parcel",
		filters={"shipment": shipment},
		fields=[
			"name",
			"parcel_index",
			"tracking_number",
			"tracking_url",
			"status",
			"label_file",
			"voided",
			"printed_at",
			"printed_by",
			"print_count",
		],
		order_by="parcel_index asc, creation asc",
	)
	for row in rows:
		row.printed_by_name = frappe.utils.get_fullname(row.printed_by) if row.printed_by else None
	return rows


def print_shipments(shipments: list[str]) -> dict:
	"""One print run with the unprinted labels of `shipments` (story 07's `print_parcels`)."""
	parcels = frappe.get_all(
		"Shipping Parcel",
		filters={
			"shipment": ("in", shipments),
			"voided": 0,
			"label_file": ("is", "set"),
			"printed_at": ("is", "not set"),
		},
		order_by="shipment asc, parcel_index asc",
		pluck="name",
	)
	if not parcels:
		# Printed labels are skipped: a reprint is Reprint on the label (story 08).
		frappe.throw(_("Nothing to print: the labels are printed already or don't exist yet."))
	order = {name: position for position, name in enumerate(shipments)}
	shipment_of = dict(
		frappe.get_all(
			"Shipping Parcel", filters={"name": ("in", parcels)}, fields=["name", "shipment"], as_list=True
		)
	)
	parcels.sort(key=lambda parcel: order.get(shipment_of[parcel], len(order)))
	result = print_runs.print_parcels(parcels)
	result["labels"] = len(parcels)
	return result


# --- No shipment needed


def set_no_shipment_needed(delivery_notes: list[str], value: bool) -> list[dict]:
	"""Mark (or unmark) Delivery Notes that leave without a carrier label. One with an active
	Shipment can't be marked."""
	active = _active_shipments(delivery_notes)
	results = []
	for name in delivery_notes:
		if value and name in active:
			results.append(
				{
					"delivery_note": name,
					"ok": False,
					"message": _("Delivery Note {0} already has Shipment {1}").format(
						name, active[name].name
					),
				}
			)
			continue
		frappe.db.set_value("Delivery Note", name, "si_no_shipment_needed", cint(value))
		results.append({"delivery_note": name, "ok": True})
	return results


# --- Shipping desk report


def desk_rows(filters: dict) -> list[dict]:
	"""One row per submitted, non-return Delivery Note the user may read, with its shipping status."""
	conditions = [["docstatus", "=", 1], ["is_return", "=", 0]]
	if filters.get("company"):
		conditions.append(["company", "=", filters["company"]])
	if filters.get("customer"):
		conditions.append(["customer", "=", filters["customer"]])
	from_date = getdate(filters.get("from_date") or add_days(today(), -30))
	to_date = getdate(filters.get("to_date") or today())
	conditions.append(["posting_date", "between", [from_date, to_date]])

	notes = frappe.get_list(
		"Delivery Note",
		filters=conditions,
		fields=[
			"name",
			"posting_date",
			"customer",
			"customer_name",
			"shipping_address_name",
			"customer_address",
			"si_no_shipment_needed",
		],
		order_by="posting_date desc, name desc",
		limit_page_length=0,
	)
	names = [note.name for note in notes]
	shipments = _active_shipments(names)
	counts = _parcel_counts([shipment.name for shipment in shipments.values()])
	# The delivery address as ERPNext's Shipment mapper picks it: shipping address, else customer address.
	address_of = {note.name: note.shipping_address_name or note.customer_address for note in notes}
	countries = dict(
		frappe.get_all(
			"Address",
			filters={"name": ("in", list({a for a in address_of.values() if a}))},
			fields=["name", "country"],
			as_list=True,
		)
	)

	wanted = filters.get("status") or TO_DO
	rows = []
	for note in notes:
		shipment = shipments.get(note.name)
		count = counts.get(shipment.name) if shipment else None
		status = _status(note, shipment, count)
		if wanted == TO_DO and status in DONE:
			continue
		if wanted not in (TO_DO, "All") and status != wanted:
			continue
		rows.append(
			{
				"delivery_note": note.name,
				"posting_date": note.posting_date,
				"customer": note.customer,
				"customer_name": note.customer_name,
				"country": countries.get(address_of[note.name]),
				"status": status,
				"shipment": shipment.name if shipment else None,
				"tracking_number": shipment.awb_number if shipment else None,
				"tracking_url": shipment.tracking_url if shipment else None,
				"parcels": count["labelled"] if count else 0,
				"problem": shipment.si_label_error if shipment else None,
			}
		)
	return rows


def _status(note, shipment, count) -> str:
	if note.si_no_shipment_needed:
		return NOT_REQUIRED
	if not shipment:
		return NOT_SHIPPED
	if shipment.docstatus == 0:
		return DRAFT
	label = shipment.si_label_status or S.NOT_REQUESTED.value
	if label in (S.NOT_REQUESTED.value, S.REQUESTED.value):
		return AWAITING
	if label == S.UNKNOWN.value:
		return UNKNOWN
	if label == S.FAILED.value:
		return FAILED
	if label == S.VOIDED.value:
		return VOIDED
	if count and count["labelled"] and count["printed"] >= count["labelled"]:
		return PRINTED
	return NOT_PRINTED


def _active_shipments(delivery_notes: list[str]) -> dict:
	"""`{delivery_note: shipment row}` for the non-cancelled Shipment of each Delivery Note."""
	if not delivery_notes:
		return {}
	row, shipment = DocType("Shipment Delivery Note"), DocType("Shipment")
	found = (
		frappe.qb.from_(row)
		.join(shipment)
		.on(shipment.name == row.parent)
		.select(
			row.delivery_note,
			shipment.name,
			shipment.docstatus,
			shipment.si_label_status,
			shipment.si_label_error,
			shipment.awb_number,
			shipment.tracking_url,
		)
		.where(
			(row.parenttype == "Shipment") & row.delivery_note.isin(delivery_notes) & (shipment.docstatus < 2)
		)
		.orderby(shipment.creation, order=frappe.qb.desc)
	).run(as_dict=True)
	return {entry.delivery_note: entry for entry in found}  # the oldest wins: later rows overwrite


def _parcel_counts(shipments: list[str]) -> dict[str, dict]:
	counts = {name: {"labelled": 0, "printed": 0} for name in shipments}
	if not shipments:
		return counts
	for parcel in frappe.get_all(
		"Shipping Parcel",
		filters={"shipment": ("in", shipments), "voided": 0, "label_file": ("is", "set")},
		fields=["shipment", "printed_at"],
	):
		counts[parcel.shipment]["labelled"] += 1
		counts[parcel.shipment]["printed"] += 1 if parcel.printed_at else 0
	return counts


# --- Desk actions (each checks permission on its target)


@frappe.whitelist()
def get_delivery_note_shipping(delivery_note: str) -> dict:
	frappe.has_permission("Delivery Note", "read", doc=delivery_note, throw=True)
	return delivery_note_shipping(delivery_note)


@frappe.whitelist()
def ship(
	delivery_note: str,
	account: str | None = None,
	service: str | None = None,
	boxes: int | None = None,
	weight: float | None = None,
) -> dict:
	"""Ship with carrier: `boxes` parcels of `weight` kg each (default: one parcel, the item weight)."""
	_check_ship(delivery_note)
	parcels = [{"weight": flt(weight, 3), "count": cint(boxes) or 1}] if flt(weight) > 0 else None
	return ship_delivery_note(
		delivery_note, account=account or None, service=service or None, parcels=parcels
	)


@frappe.whitelist()
def ship_bulk(delivery_notes: str | list) -> list[dict]:
	"""Ship selected: each Delivery Note with its default parcel, in its own savepoint."""
	results = []
	for name in _names(delivery_notes):
		messages = len(frappe.local.message_log)
		frappe.db.savepoint(_SAVEPOINT + "_bulk")
		try:
			_check_ship(name)
			result = ship_delivery_note(name)
		except frappe.ValidationError as exc:  # includes PermissionError
			frappe.db.rollback(save_point=_SAVEPOINT + "_bulk")
			del frappe.local.message_log[messages:]
			results.append({"delivery_note": name, "ok": False, "message": strip_html(str(exc))})
			continue
		ok = result["submitted"] and result["queued"]
		results.append({"delivery_note": name, "ok": ok, **result})
	return results


@frappe.whitelist()
def get_shipment_labels(shipment: str) -> list[dict]:
	frappe.has_permission("Shipment", "read", doc=shipment, throw=True)
	return shipment_labels(shipment)


@frappe.whitelist()
def print_shipment_labels(shipments: str | list) -> dict:
	names = _names(shipments)
	for name in names:
		frappe.has_permission("Shipment", "read", doc=name, throw=True)
	frappe.has_permission("Shipping Print Run", "create", throw=True)
	return print_shipments(names)


@frappe.whitelist()
def print_delivery_notes(delivery_notes: str | list) -> dict:
	"""Print selected (desk): the unprinted labels of the selected Delivery Notes' Shipments."""
	names = _names(delivery_notes)
	for name in names:
		frappe.has_permission("Delivery Note", "read", doc=name, throw=True)
	active = _active_shipments(names)
	return print_shipment_labels([active[name].name for name in names if name in active])


@frappe.whitelist()
def mark_no_shipment_needed(delivery_notes: str | list, value: int = 1) -> list[dict]:
	if not set(SHIPPING_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only Shipping Users and Managers can do this."), frappe.PermissionError)
	names = _names(delivery_notes)
	for name in names:
		frappe.has_permission("Delivery Note", "read", doc=name, throw=True)
	return set_no_shipment_needed(names, bool(cint(value)))


def _check_ship(delivery_note: str) -> None:
	frappe.has_permission("Delivery Note", "read", doc=delivery_note, throw=True)
	frappe.has_permission("Shipment", "create", throw=True)


def _names(value) -> list[str]:
	names = frappe.parse_json(value) if isinstance(value, str) else value
	return list(dict.fromkeys(names or []))
