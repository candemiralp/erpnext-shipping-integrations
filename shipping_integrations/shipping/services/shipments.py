"""Shipment hooks (doc_events): every problem a label would hit, checked without calling the carrier."""

import frappe
from frappe import _
from frappe.utils import cint

from ..core.errors import CapabilityError, ShippingValidationError
from .requests import build_request


def validate(doc, method=None):
	"""Drafts: warn about every problem, but let the draft be saved."""
	if doc.docstatus != 0 or not doc.si_carrier_account:
		return
	if problems := label_problems(doc):
		frappe.msgprint(
			problems,
			title=_("Shipment {0} is not ready for a label yet").format(doc.name),
			as_list=True,
			indicator="orange",
		)


def before_submit(doc, method=None):
	if doc.si_carrier_account and (problems := label_problems(doc)):
		frappe.throw(problems, title=_("Shipment {0} can't be submitted").format(doc.name), as_list=True)
	doc.si_reference = doc.name


def label_problems(doc) -> list[str]:
	try:
		build_request(doc)
	except (ShippingValidationError, CapabilityError) as exc:
		return exc.details.get("violations") or [exc.message]
	return []


@frappe.whitelist()
def get_defaults() -> dict:
	"""Defaults for a new Shipment form, from Shipping Settings (nothing while shipping is disabled)."""
	frappe.has_permission("Shipment", "create", throw=True)
	settings = frappe.get_cached_doc("Shipping Settings")
	if not cint(settings.enabled):
		return {}
	return {
		"si_carrier_account": settings.default_account,
		"si_service_level": settings.default_service_level,
	}


def dashboard(data=None) -> dict:
	"""The Shipment's Connections: its Shipping Parcels (story 06a). ERPNext's Shipment has none."""
	data = frappe._dict(data or {})
	data.transactions = list(data.get("transactions") or [])
	if data.get("fieldname") and data.fieldname != "shipment":
		data.non_standard_fieldnames = {
			**(data.get("non_standard_fieldnames") or {}),
			"Shipping Parcel": "shipment",
		}
	else:
		data.fieldname = "shipment"
	data.transactions.append({"label": _("Shipping"), "items": ["Shipping Parcel"]})
	return data
