"""Retention (story 14): a daily job that deletes label files and old records nobody needs any more.

- Label and return-code files of parcels whose Shipment is final (DELIVERED, RETURNED_TO_SENDER,
  CANCELLED) for more than `label_retention_days`. The parcel, its tracking number and its events stay.
- Files of in-the-box return labels that were never used and have expired.
- Merged PDFs of print runs printed more than `label_retention_days` ago: they hold the same labels.
- Shipping Log rows (`log_retention_days`) and dispatched outbox events (90 days).

Address data on the Shipment is ERPNext's own record and isn't touched. Each run writes one Shipping
Log row with the counts only.
"""

import json

import frappe
from frappe.query_builder import DocType
from frappe.query_builder.functions import Coalesce
from frappe.utils import add_days, cint, now_datetime, today

from ..core.enums import ParcelStatus
from ..core.status import FINAL
from . import events, log, returns

S = ParcelStatus
PARCEL, RUN = "Shipping Parcel", "Shipping Print Run"
PARCEL_FILE_FIELDS = ("label_file", "return_code_file")
DEFAULT_LABEL_DAYS = 90

_SAVEPOINT = "si_retention"


def run() -> dict | None:
	"""Daily. Commits after each record, so one failure never blocks the rest; returns the counts."""
	if not cint(frappe.db.get_single_value("Shipping Settings", "enabled")):
		return None
	counts = {
		"final_parcels": _each(_final_parcels(), _delete_parcel_files),
		"expired_returns": _each(_expired_returns(), _delete_parcel_files),
		"print_runs": _each(_old_print_runs(), _delete_run_file),
		"logs": log.delete_old_logs(),
		"events": events.delete_old_events(),
	}
	log.write_log(operation="retention", outcome="Success", response=json.dumps(counts, sort_keys=True))
	_commit()
	return counts


def _final_parcels() -> list[str]:
	parcel, shipment = DocType(PARCEL), DocType("Shipment")
	finished_at = Coalesce(parcel.delivered_at, parcel.last_event_at, parcel.creation)
	return (
		frappe.qb.from_(parcel)
		.join(shipment)
		.on(shipment.name == parcel.shipment)
		.select(parcel.name)
		.where(
			shipment.si_status.isin([status.value for status in FINAL])
			& (finished_at < add_days(now_datetime(), -_label_days()))
			& _has_files(parcel)
		)
		.orderby(parcel.name)
	).run(pluck=True)


def _expired_returns() -> list[str]:
	"""In-the-box return labels never handed to the carrier, past their last valid day."""
	parcel, shipment = DocType(PARCEL), DocType("Shipment")
	return (
		frappe.qb.from_(parcel)
		.join(shipment)
		.on(shipment.name == parcel.shipment)
		.select(parcel.name)
		.where(
			(parcel.is_return == 1)
			& (shipment.si_return_mode == returns.IN_THE_BOX)
			& parcel.status.isin([S.CREATED.value, S.PRE_ANNOUNCED.value])
			& parcel.return_expires_on.isnotnull()
			& (parcel.return_expires_on < today())
			& _has_files(parcel)
		)
		.orderby(parcel.name)
	).run(pluck=True)


def _old_print_runs() -> list[str]:
	return frappe.get_all(
		RUN,
		filters=[
			["status", "=", "Printed"],
			["printed_at", "<", add_days(now_datetime(), -_label_days())],
			["merged_file", "is", "set"],
		],
		pluck="name",
		order_by="name asc",
	)


def _delete_parcel_files(name: str) -> None:
	_delete_files(PARCEL, name, PARCEL_FILE_FIELDS)
	frappe.db.set_value(PARCEL, name, dict.fromkeys(PARCEL_FILE_FIELDS), update_modified=False)


def _delete_run_file(name: str) -> None:
	_delete_files(RUN, name, ("merged_file",))
	frappe.db.set_value(RUN, name, "merged_file", None, update_modified=False)


def _delete_files(doctype: str, name: str, fields: tuple[str, ...]) -> None:
	for file in frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": doctype,
			"attached_to_name": name,
			"attached_to_field": ("in", list(fields)),
		},
		pluck="name",
	):
		frappe.delete_doc("File", file, ignore_permissions=True)


def _has_files(parcel):
	return (parcel.label_file.isnotnull() & (parcel.label_file != "")) | (
		parcel.return_code_file.isnotnull() & (parcel.return_code_file != "")
	)


def _each(names: list[str], function) -> int:
	done = 0
	for name in names:
		frappe.db.savepoint(_SAVEPOINT)
		try:
			function(name)
		except Exception as exc:  # logged; the next run tries again
			frappe.db.rollback(save_point=_SAVEPOINT)
			log.write_log(operation="retention", error=exc, reference=_reference(function, name))
		else:
			done += 1
		_commit()
	return done


def _reference(function, name: str) -> tuple[str, str]:
	return (RUN, name) if function is _delete_run_file else (PARCEL, name)


def _label_days() -> int:
	days = cint(frappe.db.get_single_value("Shipping Settings", "label_retention_days"))
	return days or DEFAULT_LABEL_DAYS


def _commit() -> None:
	# Job boundary: one record per transaction.
	frappe.db.commit()  # nosemgrep
