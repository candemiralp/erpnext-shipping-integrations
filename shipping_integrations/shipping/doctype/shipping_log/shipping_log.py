# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class ShippingLog(Document):
	"""Written by `services.log` only; read-only in the desk. A Shipping Manager may delete rows."""
