# Copyright (c) 2026, Magnatlas and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class ShippingParcel(Document):
	"""One physical box. Created and written by services only; read-only in the desk."""

	def validate(self):
		if flt(self.weight_kg) <= 0:
			frappe.throw(_("Weight must be more than 0 kg"))
		if cint(self.parcel_index) < 1:
			frappe.throw(_("Parcel Index must be 1 or more"))
		# None, not "": parcels without a tracking number must not collide on the unique index.
		self.tracking_key = (
			f"{self.carrier}:{self.tracking_number}" if self.carrier and self.tracking_number else None
		)
