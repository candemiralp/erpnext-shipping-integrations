"""Retention (story 14): label files of finished shipments, expired in-the-box returns, print runs,
logs and events."""

import json
from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, now_datetime, today

from shipping_integrations.shipping.services import labels, retention
from shipping_integrations.shipping.services.log import write_log
from shipping_integrations.shipping.tests.test_labels import PDF
from shipping_integrations.shipping.tests.test_requests import RequestTestCase
from shipping_integrations.shipping.tests.utils import set_settings


class TestRetention(RequestTestCase):
	def setUp(self):
		frappe.db.savepoint("si_retention_test")
		self.addCleanup(frappe.db.rollback, save_point="si_retention_test")
		super().setUp()
		patcher = patch.object(retention, "_commit")  # keep the test transaction
		patcher.start()
		self.addCleanup(patcher.stop)
		set_settings(enabled=1, label_retention_days=30)
		for doctype in ("Shipping Log", "Shipping Parcel"):
			frappe.db.delete(doctype)

	def submitted(self, **values) -> str:
		doc = self.shipment()
		doc.name = None
		doc.insert(ignore_permissions=True)
		doc.submit()
		frappe.db.set_value("Shipment", doc.name, {"si_label_status": "LABELLED", **values})
		return doc.name

	def parcel(self, shipment: str, *, code_file: bool = False, **values):
		doc = frappe.get_doc(
			{
				"doctype": "Shipping Parcel",
				"shipment": shipment,
				"parcel_index": 1,
				"weight_kg": 1,
				"carrier": "fake",
				"tracking_number": frappe.generate_hash(length=12).upper(),
				"status": "DELIVERED",
				**values,
			}
		).insert(ignore_permissions=True)
		doc.db_set("label_file", labels._attach_label(doc, PDF))
		if code_file:
			doc.db_set(
				"return_code_file",
				labels._attach_label(doc, PDF, field="return_code_file", prefix="return-code"),
			)
		frappe.get_doc(
			{
				"doctype": "Shipping Tracking Event",
				"parcel": doc.name,
				"shipment": shipment,
				"occurred_at": now_datetime(),
				"status": doc.status,
				"raw_code": "X",
				"raw_description": "x",
				"source": "poll",
				"dedupe_key": frappe.generate_hash(),
			}
		).insert(ignore_permissions=True)
		return doc.name

	def files(self, doctype: str, name: str) -> int:
		return frappe.db.count("File", {"attached_to_doctype": doctype, "attached_to_name": name})

	def assert_kept(self, parcel: str):
		row = frappe.db.get_value("Shipping Parcel", parcel, ["label_file", "tracking_number"], as_dict=True)
		self.assertTrue(row.label_file)
		self.assertEqual(self.files("Shipping Parcel", parcel), 1)

	def assert_removed(self, parcel: str):
		row = frappe.db.get_value(
			"Shipping Parcel", parcel, ["label_file", "return_code_file", "tracking_number"], as_dict=True
		)
		self.assertEqual((row.label_file, row.return_code_file), (None, None))
		self.assertEqual(self.files("Shipping Parcel", parcel), 0)
		self.assertTrue(row.tracking_number)  # the parcel and its number stay
		self.assertEqual(frappe.db.count("Shipping Tracking Event", {"parcel": parcel}), 1)

	def test_only_final_and_old_shipments(self):
		old = now_datetime() - timedelta(days=31)
		delivered = self.parcel(self.submitted(si_status="DELIVERED"), delivered_at=old, code_file=True)
		returned = self.parcel(
			self.submitted(si_status="RETURNED_TO_SENDER"), status="RETURNED_TO_SENDER", last_event_at=old
		)
		recent = self.parcel(
			self.submitted(si_status="DELIVERED"), delivered_at=now_datetime() - timedelta(days=29)
		)
		moving = self.parcel(self.submitted(si_status="IN_TRANSIT"), status="IN_TRANSIT", last_event_at=old)

		counts = retention.run()

		self.assert_removed(delivered)
		self.assert_removed(returned)
		self.assert_kept(recent)
		self.assert_kept(moving)
		self.assertEqual(counts["final_parcels"], 2)

	def test_cancelled_shipment_by_parcel_creation(self):
		shipment = self.submitted(si_status="CANCELLED")
		parcel = self.parcel(shipment, status="CANCELLED", voided=1)
		frappe.db.set_value(
			"Shipping Parcel", parcel, "creation", now_datetime() - timedelta(days=40), update_modified=False
		)
		retention.run()
		self.assert_removed(parcel)

	def test_unused_expired_in_the_box_returns(self):
		def return_parcel(status: str, expires_on, mode="In the box") -> str:
			shipment = self.submitted(si_is_return=1, si_return_mode=mode, si_status=status)
			return self.parcel(shipment, status=status, is_return=1, return_expires_on=expires_on)

		expired = return_parcel("PRE_ANNOUNCED", add_days(today(), -1))
		valid = return_parcel("PRE_ANNOUNCED", today())
		used = return_parcel("IN_TRANSIT", add_days(today(), -1))
		on_request = return_parcel("PRE_ANNOUNCED", add_days(today(), -1), mode="On request")

		counts = retention.run()

		self.assert_removed(expired)
		for parcel in (valid, used, on_request):
			with self.subTest(parcel=parcel):
				self.assert_kept(parcel)
		self.assertEqual(counts["expired_returns"], 1)

	def test_printed_print_runs(self):
		def run(status: str, days: int) -> str:
			doc = frappe.get_doc({"doctype": "Shipping Print Run", "company": "_Test Shipping Company"})
			doc.insert(ignore_permissions=True)
			file = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"{doc.name}.pdf",
					"attached_to_doctype": "Shipping Print Run",
					"attached_to_name": doc.name,
					"attached_to_field": "merged_file",
					"is_private": 1,
					"content": PDF,
				}
			).insert(ignore_permissions=True)
			frappe.db.set_value(
				"Shipping Print Run",
				doc.name,
				{
					"status": status,
					"merged_file": file.file_url,
					"printed_at": now_datetime() - timedelta(days=days),
				},
			)
			return doc.name

		old, recent, ready = run("Printed", 31), run("Printed", 2), run("Ready", 31)
		counts = retention.run()

		self.assertEqual(self.files("Shipping Print Run", old), 0)
		self.assertIsNone(frappe.db.get_value("Shipping Print Run", old, "merged_file"))
		for name in (recent, ready):
			self.assertEqual(self.files("Shipping Print Run", name), 1)
		self.assertEqual(counts["print_runs"], 1)

	def test_logs_events_and_summary_with_counts_only(self):
		old = write_log(operation="label_create", error="Kerkstraat 12a rejected")
		frappe.db.set_value("Shipping Log", old.name, "creation", add_days(now_datetime(), -91))
		with patch.object(retention.events, "delete_old_events", return_value=3):
			counts = retention.run()

		self.assertFalse(frappe.db.exists("Shipping Log", old.name))
		self.assertEqual((counts["logs"], counts["events"]), (1, 3))
		[summary] = frappe.get_all(
			"Shipping Log", filters={"operation": "retention"}, fields=["outcome", "response", "error"]
		)
		self.assertEqual(summary.outcome, "Success")
		self.assertEqual(json.loads(summary.response), counts)
		self.assertIsNone(summary.error)

	def test_one_failure_doesnt_stop_the_run(self):
		old = now_datetime() - timedelta(days=31)
		first = self.parcel(self.submitted(si_status="DELIVERED"), delivered_at=old)
		second = self.parcel(self.submitted(si_status="DELIVERED"), delivered_at=old)
		real = retention._delete_parcel_files

		def flaky(name):
			if name == first:
				raise RuntimeError("disk full")
			real(name)

		with patch.object(retention, "_delete_parcel_files", side_effect=flaky):
			counts = retention.run()

		self.assert_kept(first)
		self.assert_removed(second)
		self.assertEqual(counts["final_parcels"], 1)
		self.assertTrue(
			frappe.db.exists(
				"Shipping Log", {"operation": "retention", "outcome": "Failure", "reference_name": first}
			)
		)

	def test_disabled_does_nothing(self):
		parcel = self.parcel(
			self.submitted(si_status="DELIVERED"), delivered_at=now_datetime() - timedelta(days=31)
		)
		set_settings(enabled=0)
		self.assertIsNone(retention.run())
		self.assert_kept(parcel)
		self.assertFalse(frappe.db.exists("Shipping Log", {"operation": "retention"}))

	def test_daily_job_registered(self):
		daily = frappe.get_hooks("scheduler_events")["daily"]
		self.assertIn("shipping_integrations.shipping.services.retention.run", daily)
		self.assertNotIn("shipping_integrations.shipping.services.log.delete_old_logs", daily)
