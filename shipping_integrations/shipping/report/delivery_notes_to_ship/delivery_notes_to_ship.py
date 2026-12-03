# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

"""The shipping desk (story 06a): every Delivery Note still to ship or print, with its status."""

from frappe import _

from shipping_integrations.shipping.services import desk


def execute(filters=None):
	return columns(), desk.desk_rows(filters or {})


def columns() -> list[dict]:
	return [
		{
			"fieldname": "delivery_note",
			"label": _("Delivery Note"),
			"fieldtype": "Link",
			"options": "Delivery Note",
			"width": 190,
		},
		{"fieldname": "posting_date", "label": _("Date"), "fieldtype": "Date", "width": 100},
		{"fieldname": "customer_name", "label": _("Customer"), "fieldtype": "Data", "width": 170},
		{
			"fieldname": "country",
			"label": _("Country"),
			"fieldtype": "Link",
			"options": "Country",
			"width": 110,
		},
		{"fieldname": "status", "label": _("Shipping Status"), "fieldtype": "Data", "width": 160},
		{"fieldname": "action", "label": _("Action"), "fieldtype": "Data", "width": 100},
		{
			"fieldname": "shipment",
			"label": _("Shipment"),
			"fieldtype": "Link",
			"options": "Shipment",
			"width": 150,
		},
		{"fieldname": "tracking_number", "label": _("Tracking Number"), "fieldtype": "Data", "width": 160},
		{"fieldname": "parcels", "label": _("Labels"), "fieldtype": "Int", "width": 70},
		{"fieldname": "problem", "label": _("Problem"), "fieldtype": "Data", "width": 260},
		{"fieldname": "tracking_url", "label": _("Tracking URL"), "fieldtype": "Data", "hidden": 1},
		{
			"fieldname": "customer",
			"label": _("Customer ID"),
			"fieldtype": "Link",
			"options": "Customer",
			"hidden": 1,
		},
	]
