# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document


class ShippingEventDelivery(Document):
	"""The delivery of one Shipping Event to one handler (a dotted path from the
	`shipping_event_handlers` hook). Written by `services.events` only; Retry and Mark done are the
	only desk actions."""


def on_doctype_update():
	# One delivery per (event, handler): creating the missing rows twice is harmless.
	frappe.db.add_unique(
		"Shipping Event Delivery", ["event", "handler"], constraint_name="unique_event_handler"
	)
