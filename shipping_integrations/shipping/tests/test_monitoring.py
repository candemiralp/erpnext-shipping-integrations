"""Monitoring (story 14): checks, number cards, daily digest, immediate alerts and health."""

from datetime import timedelta
from unittest.mock import patch

import frappe
from frappe.utils import get_url_to_form, now_datetime
from redis.exceptions import RedisError

from shipping_integrations.install import NUMBER_CARDS
from shipping_integrations.shipping.core.errors import CarrierAuthError
from shipping_integrations.shipping.services import monitoring
from shipping_integrations.shipping.services.log import write_log
from shipping_integrations.shipping.tests.test_requests import RequestTestCase
from shipping_integrations.shipping.tests.utils import ensure_outgoing_email_account, make_user, set_settings

MANAGER = "si-monitor-manager@example.com"
USER = "si-monitor-user@example.com"
# The test customer's personal data (RequestTestCase): none of it may reach an email.
PII = ("Jansen", "Kerkstraat", "jan@example.com", "Amsterdam")


class MonitoringTestCase(RequestTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(MANAGER, "Shipping Manager")
		make_user(USER, "Shipping User")

	def setUp(self):
		frappe.db.savepoint("si_monitor_test")
		self.addCleanup(frappe.db.rollback, save_point="si_monitor_test")
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		ensure_outgoing_email_account()
		set_settings(enabled=1, notify_role="Shipping Manager")
		frappe.cache.delete_keys("si_alert::")
		# Nothing to report to start with: every check sees the whole site.
		for doctype in ("Shipping Log", "Shipping Event Delivery", "Shipping Parcel"):
			frappe.db.delete(doctype)
		frappe.db.set_value(
			"Shipment", {"si_label_status": ("in", ["FAILED", "UNKNOWN"])}, "si_label_status", "LABELLED"
		)

	def submitted(self, **values) -> str:
		doc = self.shipment()
		doc.name = None
		doc.insert(ignore_permissions=True)
		doc.submit()
		if values:
			frappe.db.set_value("Shipment", doc.name, values)
		return doc.name

	def parcel(self, shipment: str, *, age_hours: float = 0, **values) -> str:
		doc = frappe.get_doc(
			{
				"doctype": "Shipping Parcel",
				"shipment": shipment,
				"parcel_index": 1,
				"weight_kg": 1,
				"carrier": "fake",
				"tracking_number": frappe.generate_hash(length=12).upper(),
				"status": "PRE_ANNOUNCED",
				**values,
			}
		).insert(ignore_permissions=True)
		if age_hours:
			frappe.db.set_value(
				"Shipping Parcel",
				doc.name,
				"creation",
				now_datetime() - timedelta(hours=age_hours),
				update_modified=False,
			)
		return doc.name

	def delivery(self, shipment: str, status: str) -> str:
		event = frappe.get_doc(
			{
				"doctype": "Shipping Event",
				"type": "label_created",
				"shipment": shipment,
				"status": "Pending",
				"created_at": now_datetime(),
			}
		).insert(ignore_permissions=True)
		return (
			frappe.get_doc(
				{
					"doctype": "Shipping Event Delivery",
					"event": event.name,
					"handler": "some.app.handler",
					"status": status,
				}
			)
			.insert(ignore_permissions=True)
			.name
		)

	def emails(self, reference_doctype: str, reference_name: str | None = None) -> list:
		filters = {"reference_doctype": reference_doctype}
		if reference_name:
			filters["reference_name"] = reference_name
		rows = frappe.get_all("Email Queue", filters=filters, fields=["name", "message"])
		for row in rows:
			row.recipients = frappe.get_all(
				"Email Queue Recipient", filters={"parent": row.name}, pluck="recipient"
			)
		return rows


class TestChecks(MonitoringTestCase):
	def test_label_problems(self):
		failed = self.submitted(si_label_status="FAILED")
		self.submitted(si_label_status="UNKNOWN")
		self.submitted(si_label_status="LABELLED")
		self.assertEqual(monitoring.count(monitoring.LABELS), 2)
		self.assertIn(
			failed,
			frappe.get_all("Shipment", filters=monitoring.check_filters("label_problems"), pluck="name"),
		)

	def test_unprinted_after_24_hours_only(self):
		shipment = self.submitted(si_label_status="LABELLED")
		late = self.parcel(shipment, age_hours=25, label_file="/private/files/a.pdf")
		self.parcel(shipment, age_hours=2, label_file="/private/files/b.pdf")  # not late yet
		self.parcel(shipment, age_hours=25, label_file="/private/files/c.pdf", printed_at=now_datetime())
		self.parcel(shipment, age_hours=25, label_file="/private/files/d.pdf", voided=1)
		self.parcel(shipment, age_hours=25, label_file="/private/files/e.pdf", is_return=1)  # emailed
		self.parcel(shipment, age_hours=25, label_file="/private/files/f.pdf", status="IN_TRANSIT")
		self.parcel(shipment, age_hours=25)  # no label
		self.assertEqual(
			frappe.get_all(
				"Shipping Parcel", filters=monitoring.check_filters(monitoring.UNPRINTED), pluck="name"
			),
			[late],
		)

	def test_tracking_problems_stalled_or_exception(self):
		shipment = self.submitted()
		stalled = self.parcel(shipment, status="IN_TRANSIT", stalled=1)
		exception = self.parcel(shipment, status="EXCEPTION")
		self.parcel(shipment, status="IN_TRANSIT")
		self.parcel(shipment, status="EXCEPTION", voided=1)
		self.parcel(shipment, status="DELIVERED", stalled=1)
		names = frappe.get_all(
			"Shipping Parcel", filters=monitoring.check_filters(monitoring.TRACKING), pluck="name"
		)
		self.assertEqual(sorted(names), sorted([stalled, exception]))

	def test_deliveries_and_log_failures(self):
		shipment = self.submitted()
		self.delivery(shipment, "Failed")
		self.delivery(shipment, "Dead")
		self.delivery(shipment, "Done")
		write_log(operation="label_create", error="boom")
		old = write_log(operation="label_create", error="old boom")
		frappe.db.set_value("Shipping Log", old.name, "creation", now_datetime() - timedelta(hours=25))
		write_log(operation="label_create")  # a success
		self.assertEqual(monitoring.count(monitoring.DELIVERIES), 2)
		self.assertEqual(monitoring.count(monitoring.LOGS), 1)

	def test_auth_failures_per_account(self):
		write_log(operation="label_auth", error=CarrierAuthError("401"), carrier_account=self.account)
		write_log(operation="tracking_auth", error=CarrierAuthError("401"), carrier_account=self.account)
		write_log(operation="label_create", error="boom", carrier_account=self.account)
		self.assertEqual(monitoring.auth_failures(), [self.account])


class TestCards(MonitoringTestCase):
	def test_card_counts_and_routes_to_the_filtered_list(self):
		self.submitted(si_label_status="FAILED")
		card = monitoring.card_label_problems()
		self.assertEqual((card["value"], card["fieldtype"], card["route"]), (1, "Int", ["List", "Shipment"]))
		self.assertEqual(
			card["route_options"], {"docstatus": 1, "si_label_status": ["in", ["FAILED", "UNKNOWN"]]}
		)

	def test_every_card_answers(self):
		for method in (
			monitoring.card_label_problems,
			monitoring.card_unprinted,
			monitoring.card_tracking_problems,
			monitoring.card_delivery_problems,
			monitoring.card_log_failures,
		):
			with self.subTest(method=method.__name__):
				self.assertEqual(method()["value"], 0)

	def test_cards_follow_read_permission(self):
		frappe.set_user(USER)
		self.assertEqual(monitoring.card_label_problems()["value"], 0)
		for method in (monitoring.card_delivery_problems, monitoring.card_log_failures):
			with self.subTest(method=method.__name__), self.assertRaises(frappe.PermissionError):
				method()

	def test_cards_are_installed(self):
		for label, method, doctype, _color in NUMBER_CARDS:
			with self.subTest(card=label):
				card = frappe.get_doc("Number Card", label)
				self.assertEqual(
					(card.type, card.document_type, card.module), ("Custom", doctype, "Shipping")
				)
				self.assertTrue(callable(frappe.get_attr(card.method)), method)


class TestDigest(MonitoringTestCase):
	def test_nothing_to_report_sends_nothing(self):
		self.assertIsNone(monitoring.build_digest())
		monitoring.send_digest()
		self.assertEqual(self.emails("Shipping Settings"), [])

	def test_content_counts_links_and_no_personal_data(self):
		failed = self.submitted(si_label_status="FAILED")
		late = self.parcel(failed, age_hours=30, label_file="/private/files/x.pdf")
		stalled = self.parcel(failed, status="IN_TRANSIT", stalled=1)
		dead = self.delivery(failed, "Dead")
		write_log(operation="label_auth", error=CarrierAuthError("401"), carrier_account=self.account)

		digest = monitoring.build_digest()
		self.assertEqual(
			digest["counts"],
			{
				"label_problems": 1,
				"unprinted": 1,
				"tracking_problems": 1,
				"delivery_problems": 1,
				"log_failures": 1,
			},
		)
		message = digest["message"]
		for doctype, name in (
			("Shipment", failed),
			("Shipping Parcel", late),
			("Shipping Parcel", stalled),
			("Shipping Event Delivery", dead),
			("Carrier Account", self.account),
		):
			with self.subTest(link=name):
				self.assertIn(f'href="{get_url_to_form(doctype, name)}"', message)
		for value in PII:
			with self.subTest(pii=value):
				self.assertNotIn(value, message)
				self.assertNotIn(value, digest["subject"])

	def test_label_problem_text_is_not_copied(self):
		# A label error can quote the address the carrier rejected.
		self.submitted(si_label_status="FAILED", si_label_error="Receiver street Kerkstraat 12a is too long")
		self.assertNotIn("Kerkstraat", monitoring.build_digest()["message"])

	def test_long_lists_link_to_all(self):
		for _i in range(monitoring.DIGEST_ROWS + 1):
			self.submitted(si_label_status="UNKNOWN")
		message = monitoring.build_digest()["message"]
		self.assertEqual(message.count("/app/shipment/"), monitoring.DIGEST_ROWS)
		self.assertIn("/app/shipment?", message)
		self.assertIn(f"All {monitoring.DIGEST_ROWS + 1}", message)

	def test_sent_to_the_notify_role(self):
		self.submitted(si_label_status="UNKNOWN")
		monitoring.send_digest()
		[email] = self.emails("Shipping Settings")
		self.assertIn(MANAGER, email.recipients)
		self.assertNotIn(USER, email.recipients)

	def test_disabled_sends_nothing(self):
		self.submitted(si_label_status="UNKNOWN")
		set_settings(enabled=0)
		monitoring.send_digest()
		self.assertEqual(self.emails("Shipping Settings"), [])

	def test_scheduled_at_08_15(self):
		self.assertIn(
			"shipping_integrations.shipping.services.monitoring.send_digest",
			frappe.get_hooks("scheduler_events")["cron"]["15 8 * * *"],
		)


class TestAlerts(MonitoringTestCase):
	def notifications(self, name) -> int:
		return frappe.db.count("Notification Log", {"document_name": name, "for_user": MANAGER})

	def test_desk_notification_and_email(self):
		shipment = self.submitted()
		self.assertTrue(
			monitoring.alert("label_unknown", "Shipment X: unknown", doctype="Shipment", name=shipment)
		)
		self.assertEqual(self.notifications(shipment), 1)
		[email] = self.emails("Shipment", shipment)
		self.assertIn(MANAGER, email.recipients)

	def test_throttled_per_kind_for_an_hour(self):
		first, second = self.submitted(), self.submitted()
		self.assertTrue(monitoring.alert("label_unknown", "first", doctype="Shipment", name=first))
		self.assertFalse(monitoring.alert("label_unknown", "second", doctype="Shipment", name=second))
		self.assertEqual((self.notifications(second), self.emails("Shipment", second)), (0, []))
		# Another kind isn't held back.
		self.assertTrue(monitoring.alert("auth_error", "auth", doctype="Carrier Account", name=self.account))
		ttl = frappe.cache.ttl(monitoring.alert_key("label_unknown"))
		self.assertTrue(0 < ttl <= monitoring.ALERT_SECONDS, ttl)

	def test_redis_down_alerts_anyway(self):
		shipment = self.submitted()
		with patch.object(frappe.cache, "set", side_effect=RedisError("down")):
			self.assertTrue(monitoring.alert("label_unknown", "a", doctype="Shipment", name=shipment))
			self.assertTrue(monitoring.alert("label_unknown", "b", doctype="Shipment", name=shipment))

	def test_email_failure_keeps_the_desk_notification(self):
		shipment = self.submitted()
		with patch("frappe.sendmail", side_effect=frappe.OutgoingEmailError("no account")):
			self.assertTrue(monitoring.alert("label_unknown", "a", doctype="Shipment", name=shipment))
		self.assertEqual(self.notifications(shipment), 1)
		self.assertTrue(
			frappe.db.exists("Shipping Log", {"operation": "alert_email", "reference_name": shipment})
		)

	def test_unknown_kind_is_a_bug(self):
		with self.assertRaises(ValueError):
			monitoring.alert("something", "x", doctype="Shipment", name="x")


class TestHealth(MonitoringTestCase):
	def test_per_account(self):
		polled = now_datetime() - timedelta(minutes=5)
		frappe.db.set_value("Carrier Account", self.account, "last_poll_at", polled)
		shipment = self.submitted()
		parcel = self.parcel(shipment)
		self.parcel(shipment, tracking_number=None, parcel_index=2)  # no label yet

		[row] = [row for row in monitoring.get_health() if row["account"] == self.account]
		self.assertEqual(row["last_poll_at"], polled)
		self.assertEqual(row["last_label_at"], frappe.db.get_value("Shipping Parcel", parcel, "creation"))
		self.assertFalse(row["webhooks"])
		self.assertIsNone(row["last_webhook_at"])

	def test_manager_only(self):
		frappe.set_user(USER)
		with self.assertRaises(frappe.PermissionError):
			monitoring.get_health()
