"""Story 09: Shipping Settings saved before story 09 have no Tracking Batch Size, and would then refuse
to save ("must be at least 1"). Settings that were never saved use the field defaults and are left
alone: storing one value would make Frappe drop the defaults of all the others."""

import frappe
from frappe.query_builder import DocType
from frappe.utils import cint

from shipping_integrations.shipping.services.tracking import DEFAULT_BATCH_SIZE

SETTINGS = "Shipping Settings"


def execute():
	singles = DocType("Singles")
	saved = frappe.qb.from_(singles).select(singles.field).where(singles.doctype == SETTINGS).limit(1).run()
	if not saved:
		return  # never saved: the field defaults apply
	if not cint(frappe.db.get_single_value(SETTINGS, "tracking_batch_size")):
		frappe.db.set_single_value(SETTINGS, "tracking_batch_size", DEFAULT_BATCH_SIZE)
