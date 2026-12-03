# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from shipping_integrations.shipping.services import print_runs


class ShippingPrintRun(Document):
	"""Labels merged into one PDF for the thermal printer. Build and Mark as printed are actions in
	`services/print_runs.py`; only a Draft's parcels can change."""

	def validate(self):
		if not self.is_new() and self._parcels_changed():
			status = frappe.db.get_value(self.doctype, self.name, "status")
			if status != "Draft":
				frappe.throw(
					_("Only a Draft print run's parcels can change; this one is {0}.").format(_(status))
				)
		self._check_parcels()

	def on_trash(self):
		if self.status == "Printed" and "Shipping Manager" not in frappe.get_roles():
			frappe.throw(_("A printed run is the print record; only a Shipping Manager can delete it."))

	def _parcels_changed(self) -> bool:
		before = frappe.get_all(
			"Shipping Print Run Item",
			filters={"parent": self.name, "parenttype": self.doctype},
			order_by="idx asc",
			pluck="parcel",
		)
		return before != [item.parcel for item in self.parcels]

	def _check_parcels(self):
		names = [item.parcel for item in self.parcels]
		parcels = {
			row.name: row
			for row in frappe.get_all(
				"Shipping Parcel",
				filters={"name": ("in", names)},
				fields=["name", "shipment", "tracking_number", "label_file", "voided", "printed_at"],
			)
		}
		companies = print_runs.parcel_companies(names)
		busy = print_runs.in_open_runs(names, exclude_run=self.name) if self.status in print_runs.OPEN else {}
		problems, seen = [], set()
		for item in self.parcels:
			parcel = parcels.get(item.parcel)
			where = _("Row #{0}: parcel {1}").format(item.idx, item.parcel)
			if item.parcel in seen:
				problems.append(_("{0} is in this run twice").format(where))
			seen.add(item.parcel)
			if not parcel:
				problems.append(_("{0} doesn't exist").format(where))
				continue
			item.shipment, item.tracking_number = parcel.shipment, parcel.tracking_number
			if not parcel.label_file:
				problems.append(_("{0} has no label").format(where))
			if parcel.voided:
				problems.append(_("{0} is voided").format(where))
			if self.status == "Draft":  # a reprint is decided while the parcels can still change
				item.reprint = 1 if parcel.printed_at else 0
				if item.reprint and not self.reprint:
					problems.append(_("{0} was printed before; tick Reprint to print it again").format(where))
			if companies.get(item.parcel) != self.company:
				problems.append(_("{0} belongs to another company").format(where))
			if item.parcel in busy:
				problems.append(_("{0} is already in open print run {1}").format(where, busy[item.parcel]))
		if problems:
			frappe.throw("<br>".join(problems), title=_("Parcels can't be printed in this run"))
