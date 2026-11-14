# Copyright (c) 2026, Magnatlas and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class ShippingTrackingEvent(Document):
	"""One carrier event of a parcel. Append-only: written by `services.tracking` only, read-only for
	everyone in the desk; `dedupe_key` (unique) keeps the same event from being stored twice."""
