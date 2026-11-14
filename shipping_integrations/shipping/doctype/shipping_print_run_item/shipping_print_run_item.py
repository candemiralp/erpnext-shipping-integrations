# Copyright (c) 2026, Magnatlas and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class ShippingPrintRunItem(Document):
	"""One parcel in a print run; checked by the run."""
