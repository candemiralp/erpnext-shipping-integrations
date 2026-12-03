# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

POSITIVE_FIELDS = ("label_retention_days", "log_retention_days", "tracking_max_days", "tracking_batch_size")


class ShippingSettings(Document):
	def validate(self):
		for fieldname in POSITIVE_FIELDS:
			if cint(self.get(fieldname)) < 1:
				frappe.throw(_("{0} must be at least 1").format(_(self.meta.get_label(fieldname))))
		if self.default_account and not frappe.db.get_value(
			"Carrier Account", self.default_account, "enabled"
		):
			frappe.throw(_("Default Account {0} is not enabled").format(frappe.bold(self.default_account)))
