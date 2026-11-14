"""Story 09: parcels labelled before tracking existed get a first poll."""

import frappe

from shipping_integrations.shipping.core.enums import LabelStatus
from shipping_integrations.shipping.core.status import FINAL
from shipping_integrations.shipping.services import tracking


def execute():
	shipments = frappe.get_all(
		"Shipment",
		filters={"docstatus": 1, "si_label_status": LabelStatus.LABELLED.value},
		pluck="name",
	)
	if not shipments:
		return
	rows = frappe.get_all(
		"Shipping Parcel",
		filters={
			"shipment": ("in", shipments),
			"voided": 0,
			"tracking_number": ("is", "set"),
			"next_poll_at": ("is", "not set"),
			"status": ("not in", [status.value for status in FINAL]),
		},
		fields=["name", "carrier"],
	)
	by_carrier = {}
	for row in rows:
		by_carrier.setdefault(row.carrier, []).append(row.name)
	for carrier, parcels in by_carrier.items():
		tracking.schedule_first_poll(parcels, carrier)
