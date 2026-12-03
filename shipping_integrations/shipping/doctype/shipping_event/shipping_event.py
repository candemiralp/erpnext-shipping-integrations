# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class ShippingEvent(Document):
	"""One shipping event in the outbox (story 11). Written by `services.events.emit` in the
	transaction of the state change it reports; read-only in the desk. `payload` is what consumers
	receive (schema 1)."""
