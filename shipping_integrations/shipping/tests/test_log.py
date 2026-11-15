from unittest.mock import patch

import frappe
import redis
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, now_datetime

from shipping_integrations.shipping.core.errors import CarrierAuthError
from shipping_integrations.shipping.http.client import CallRecord
from shipping_integrations.shipping.services import log
from shipping_integrations.shipping.tests.utils import set_settings

SECRET = "s3cr3t-9b8c7d6e5f4a"


def record(method="POST", error=None, **overrides) -> CallRecord:
	values = {
		"operation": "create_label",
		"method": method,
		"url_path": "/v1/shipments",
		"request": '{"json": {"ref": "SHIPMENT-1"}}',
		"status_code": 200,
		"response": '{"id": 1}',
		"duration_ms": 120,
		"error": error,
		"attempts": 1,
	}
	return CallRecord(**{**values, **overrides})


class LogTestCase(FrappeTestCase):
	def setUp(self):
		frappe.db.delete("Shipping Log")
		set_settings(enabled=0, debug_logging=0, log_retention_days=90)


class TestLogCall(LogTestCase):
	def test_successful_get_not_logged(self):
		self.assertIsNone(log.log_call(record("GET"), account=None))
		self.assertEqual(frappe.db.count("Shipping Log"), 0)

	def test_successful_get_logged_with_debug_logging(self):
		set_settings(debug_logging=1)
		row = log.log_call(record("GET"), account=None)
		self.assertEqual((row.method, row.outcome), ("GET", "Success"))

	def test_successful_post_logged(self):
		row = log.log_call(record("POST"), account=None)
		self.assertEqual(row.outcome, "Success")
		self.assertEqual(
			(row.operation, row.url_path, row.status_code, row.duration_ms),
			("create_label", "/v1/shipments", 200, 120),
		)
		self.assertFalse(row.error)

	def test_failure_always_logged_with_traceback_and_reference(self):
		try:
			raise CarrierAuthError(f"rejected {SECRET}")
		except CarrierAuthError as exc:
			error = exc
		row = log.log_call(
			record("GET", error=error, status_code=401, response=f'{{"echo": "{SECRET}"}}'),
			account=None,
			reference=("User", "Administrator"),
			secrets=[SECRET],
		)
		self.assertEqual(row.outcome, "Failure")
		self.assertTrue(row.error.startswith("CarrierAuthError: rejected"))
		self.assertIn("Traceback", row.traceback)
		self.assertEqual((row.reference_doctype, row.reference_name), ("User", "Administrator"))
		for value in (row.error, row.traceback, row.response):
			self.assertNotIn(SECRET, value)

	def test_long_text_truncated(self):
		row = log.write_log(operation="probe", response="x" * 200_000)
		self.assertLess(len(row.response), 70_000)

	def test_redact_is_exposed(self):
		self.assertEqual(
			log.redact({"Password": "p", "City": "Utrecht"}), {"Password": "***", "City": "Utrecht"}
		)


class TestLogOnce(LogTestCase):
	def setUp(self):
		super().setUp()
		key = frappe.cache.make_key("si_log_once::postnl_status::Z99")
		frappe.cache.delete(key)
		self.addCleanup(frappe.cache.delete, key)

	def test_once_per_key(self):
		self.assertTrue(log.log_once("postnl_status", "Z99", error="Unknown status code Z99"))
		self.assertFalse(log.log_once("postnl_status", "Z99", error="Unknown status code Z99"))
		rows = frappe.get_all("Shipping Log", fields=["operation", "outcome", "error"])
		self.assertEqual(
			rows, [{"operation": "postnl_status", "outcome": "Failure", "error": "Unknown status code Z99"}]
		)

	def test_expires_after_6_hours(self):
		log.log_once("postnl_status", "Z99", error="Unknown status code Z99")
		ttl = frappe.cache.ttl(frappe.cache.make_key("si_log_once::postnl_status::Z99"))
		self.assertTrue(6 * 3600 - 60 < ttl <= 6 * 3600)

	def test_logs_when_redis_is_down(self):
		with patch.object(frappe.cache, "set", side_effect=redis.exceptions.ConnectionError("down")):
			self.assertTrue(log.log_once("postnl_status", "Z99", error="Unknown status code Z99"))
			self.assertTrue(log.log_once("postnl_status", "Z99", error="Unknown status code Z99"))
		self.assertEqual(frappe.db.count("Shipping Log"), 2)


class TestDeleteOldLogs(LogTestCase):
	def make_logs(self):
		old = log.write_log(operation="old")
		recent = log.write_log(operation="recent")
		frappe.db.set_value("Shipping Log", old.name, "creation", add_days(now_datetime(), -40))
		frappe.db.set_value("Shipping Log", recent.name, "creation", add_days(now_datetime(), -20))
		return old.name, recent.name

	def test_deletes_logs_older_than_the_setting(self):
		old, recent = self.make_logs()
		set_settings(enabled=1, log_retention_days=30)
		log.delete_old_logs()
		self.assertFalse(frappe.db.exists("Shipping Log", old))
		self.assertTrue(frappe.db.exists("Shipping Log", recent))

	def test_default_retention_keeps_both(self):
		set_settings(enabled=1)
		names = self.make_logs()
		log.delete_old_logs()
		self.assertEqual(frappe.db.count("Shipping Log", {"name": ("in", names)}), 2)

	def test_does_nothing_while_disabled(self):
		set_settings(enabled=0, log_retention_days=30)
		old, _recent = self.make_logs()
		log.delete_old_logs()
		self.assertTrue(frappe.db.exists("Shipping Log", old))

	def test_daily_job_registered(self):
		# Through the retention job (story 14).
		self.assertIn(
			"shipping_integrations.shipping.services.retention.run",
			frappe.get_hooks("scheduler_events")["daily"],
		)


class TestShippingSettings(FrappeTestCase):
	def test_values_must_be_positive(self):
		for fieldname in ("label_retention_days", "log_retention_days", "tracking_max_days"):
			with self.subTest(fieldname=fieldname), self.assertRaises(frappe.ValidationError):
				set_settings(**{fieldname: 0})

	def test_defaults(self):
		settings = frappe.get_single("Shipping Settings")
		self.assertEqual(settings.notify_role, "Shipping Manager")
		self.assertEqual(
			(settings.label_retention_days, settings.tracking_max_days, settings.default_service_level),
			(90, 30, "STANDARD"),
		)
