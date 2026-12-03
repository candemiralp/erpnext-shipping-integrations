# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt


class ShippingParcel(Document):
	"""One physical box. Created and written by services only; read-only in the desk. A Shipping
	Manager may delete a parcel the carrier knows nothing about, or one of a cancelled Shipment."""

	def validate(self):
		if flt(self.weight_kg) <= 0:
			frappe.throw(_("Weight must be more than 0 kg"))
		if cint(self.parcel_index) < 1:
			frappe.throw(_("Parcel Index must be 1 or more"))
		# None, not "": parcels without a tracking number must not collide on the unique index.
		self.tracking_key = (
			f"{self.carrier}:{self.tracking_number}" if self.carrier and self.tracking_number else None
		)

	def on_trash(self):
		if not (self.tracking_number or self.label_file):
			return  # nothing exists at the carrier for this parcel
		if frappe.db.get_value("Shipment", self.shipment, "docstatus") == 2:
			return
		frappe.throw(
			_(
				"Parcel {0} has tracking number {1} on Shipment {2}. The label workflow depends on it, "
				"so it can only be deleted after the Shipment is cancelled."
			).format(self.name, frappe.bold(self.tracking_number or "-"), frappe.bold(self.shipment)),
			title=_("Parcel in use"),
		)
