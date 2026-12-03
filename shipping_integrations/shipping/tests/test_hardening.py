"""Hardening checklist of story 14: scheduler guards, private files, uninstall, restored copies and a
200-shipment bulk label run through the real HTTP client and rate limiter."""

import dataclasses
import functools
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from shipping_integrations import install
from shipping_integrations.setup.custom_fields import CUSTOM_FIELDS
from shipping_integrations.shipping.core.model import LabelResult, ParcelLabel
from shipping_integrations.shipping.http.auth import token_cache_key
from shipping_integrations.shipping.http.client import CarrierHttpClient
from shipping_integrations.shipping.services import accounts, labels, print_runs
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter
from shipping_integrations.shipping.tests.fakes import response
from shipping_integrations.shipping.tests.test_labels import PDF
from shipping_integrations.shipping.tests.test_requests import CARRIERS, RequestTestCase
from shipping_integrations.shipping.tests.utils import (
	CLIENT_ID,
	WEBHOOK_SECRET,
	carrier_hooks,
	ensure_company,
	make_account,
	set_settings,
)

MODULE = "shipping_integrations.shipping.tests.test_hardening"
APP = "shipping_integrations."


def app_scheduler_jobs() -> list[str]:
	events = frappe.get_hooks("scheduler_events")
	methods = [method for key, value in events.items() if key != "cron" for method in value]
	methods += [method for value in events.get("cron", {}).values() for method in value]
	return sorted({method for method in methods if method.startswith(APP)})


class TestSchedulerJobs(FrappeTestCase):
	def setUp(self):
		frappe.db.savepoint("si_hardening_jobs")
		self.addCleanup(frappe.db.rollback, save_point="si_hardening_jobs")

	def test_every_job_does_nothing_while_disabled(self):
		set_settings(enabled=0, tracking_enabled=1)
		jobs = app_scheduler_jobs()
		self.assertEqual(len(jobs), 5, jobs)
		for method in jobs:
			with (
				self.subTest(job=method),
				patch("frappe.enqueue") as enqueue,
				patch("frappe.db.delete") as delete,
				patch("frappe.sendmail") as sendmail,
			):
				frappe.get_attr(method)()
				self.assertEqual((enqueue.call_count, delete.call_count, sendmail.call_count), (0, 0, 0))

	def test_queued_jobs_are_deduplicated(self):
		set_settings(enabled=1, tracking_enabled=1)
		for method in ("services.tracking.poll", "services.events.sweep"):
			with self.subTest(job=method), patch("frappe.enqueue") as enqueue:
				frappe.get_attr(f"{APP}shipping.{method}")()
				kwargs = enqueue.call_args.kwargs
				self.assertTrue(kwargs["job_id"])
				self.assertTrue(kwargs["deduplicate"])
				self.assertTrue(kwargs["enqueue_after_commit"])


class TestPrivateFiles(RequestTestCase):
	def setUp(self):
		frappe.db.savepoint("si_hardening_files")
		self.addCleanup(frappe.db.rollback, save_point="si_hardening_files")
		super().setUp()

	def test_no_public_label_file(self):
		doc = self.shipment()
		doc.name = None
		doc.insert(ignore_permissions=True)
		parcel = frappe.get_doc(
			{
				"doctype": "Shipping Parcel",
				"shipment": doc.name,
				"parcel_index": 1,
				"weight_kg": 1,
				"tracking_number": "3SPRIVATE1",
			}
		).insert(ignore_permissions=True)
		labels._attach_label(parcel, PDF)
		labels._attach_label(parcel, PDF, field="return_code_file", prefix="return-code")
		run = frappe.get_doc({"doctype": "Shipping Print Run", "company": "_Test Shipping Company"})
		run.insert(ignore_permissions=True)
		print_runs._replace_merged_file(run, PDF)

		files = frappe.get_all(
			"File",
			filters={"attached_to_doctype": ("in", ["Shipping Parcel", "Shipping Print Run"])},
			fields=["name", "file_url", "is_private"],
		)
		self.assertGreaterEqual(len(files), 3)
		for file in files:
			with self.subTest(file=file.file_url):
				self.assertEqual(file.is_private, 1)
				self.assertTrue(file.file_url.startswith("/private/files/"))


class TestUninstallAndRestore(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_company()

	def setUp(self):
		frappe.db.savepoint("si_hardening_install")
		self.addCleanup(frappe.db.rollback, save_point="si_hardening_install")
		self.addCleanup(frappe.clear_cache, doctype="Shipment")
		hooks = carrier_hooks(CARRIERS)
		hooks.start()
		self.addCleanup(hooks.stop)

	def test_custom_fields_go_with_the_module(self):
		# Frappe's uninstall deletes every record linked to the app's modules.
		install.ensure_custom_fields()
		for doctype, fields in CUSTOM_FIELDS.items():
			for df in fields:
				with self.subTest(field=f"{doctype}.{df['fieldname']}"):
					self.assertEqual(
						frappe.db.get_value(
							"Custom Field", {"dt": doctype, "fieldname": df["fieldname"]}, "module"
						),
						install.MODULE,
					)

	def test_before_uninstall_removes_the_shipment_rules(self):
		install.ensure_permissions()
		install.before_uninstall()
		self.assertFalse(
			frappe.db.exists("Custom DocPerm", {"parent": "Shipment", "role": ("in", install.ROLES)})
		)
		self.assertTrue(frappe.db.exists("Custom DocPerm", {"parent": "Shipment"}))  # the others stay

	def test_number_cards_idempotent(self):
		install.ensure_number_cards()
		modified = {
			label: frappe.db.get_value("Number Card", label, "modified") for label, *_ in install.NUMBER_CARDS
		}
		install.ensure_number_cards()
		for label, *_rest in install.NUMBER_CARDS:
			self.assertEqual(frappe.db.count("Number Card", {"name": label}), 1)
			self.assertEqual(frappe.db.get_value("Number Card", label, "modified"), modified[label])

	def test_number_cards_have_no_currency(self):
		# A default currency used to fill the cards' Link on insert, so counts showed as "€ 4.00".
		previous = frappe.db.get_default("currency")
		frappe.db.set_default("currency", "EUR")
		self.addCleanup(frappe.db.set_default, "currency", previous)
		label = install.NUMBER_CARDS[0][0]
		frappe.delete_doc("Number Card", label, force=True, ignore_permissions=True)
		install.ensure_number_cards()
		self.assertFalse(frappe.db.get_value("Number Card", label, "currency"))

	def test_number_cards_lose_a_stored_currency(self):
		install.ensure_number_cards()
		label = install.NUMBER_CARDS[0][0]
		frappe.db.set_value("Number Card", label, "currency", "EUR")
		install.ensure_number_cards()
		self.assertFalse(frappe.db.get_value("Number Card", label, "currency"))

	def test_prepare_restored_copy(self):
		frappe.db.delete("Carrier Account")
		production = make_account("_Test Prod Account", environment="Production").name
		sandbox = make_account("_Test Sandbox Account", webhook_secret=None).name
		set_settings(enabled=1)
		cache = accounts.RedisTokenCache(token_cache_key(production, CLIENT_ID))
		cache.set({"access_token": "tok"}, 600)

		summary = install.prepare_restored_copy()

		self.assertEqual(frappe.db.get_single_value("Shipping Settings", "enabled"), 0)
		self.assertEqual(frappe.db.get_value("Carrier Account", production, "enabled"), 0)
		self.assertEqual(frappe.db.get_value("Carrier Account", sandbox, "enabled"), 1)
		secret = frappe.get_doc("Carrier Account", production).get_password("webhook_secret")
		self.assertTrue(secret)
		self.assertNotEqual(secret, WEBHOOK_SECRET)
		self.assertIsNone(cache.get())
		self.assertEqual(summary, {"disabled": [production], "webhook_secrets_rotated": [production]})


# --- Load test


class Clock:
	"""Time for the rate limiter; sleeping moves it on."""

	def __init__(self):
		self.now = 1_900_000_000.0  # a minute nobody else uses in Redis
		self.slept = 0.0

	def time(self) -> float:
		return self.now

	def sleep(self, seconds: float) -> None:
		self.now += seconds
		self.slept += seconds


class LoadSession:
	"""The carrier: unique barcodes, a label for every request, and when each call came in."""

	def __init__(self, clock: Clock):
		self.clock = clock
		self.windows: dict[int, int] = {}
		self.barcodes = 0
		self.labels: list[str] = []

	def request(self, method, url, **kwargs):
		window = int(self.clock.now // 60)
		self.windows[window] = self.windows.get(window, 0) + 1
		self.clock.now += 0.05  # each call takes a little time
		if url.endswith("/barcodes"):
			count = kwargs["json"]["count"]
			numbers = [f"3SLOAD{self.barcodes + i:07d}" for i in range(1, count + 1)]
			self.barcodes += count
			return response(200, {"barcodes": numbers})
		self.labels.append(kwargs["json"]["reference"])
		return response(200, {"ok": True})


class LoadAdapter(FakeAdapter):
	code = "fake_load"
	capabilities = dataclasses.replace(
		FakeAdapter.capabilities, reserve_tracking_numbers=True, find_by_reference=False
	)
	url = "https://api.load.example"

	def reserve_tracking_numbers(self, account, request, count):
		body = self.http.request(
			"POST",
			f"{self.url}/barcodes",
			json={"count": count},
			operation="reserve_tracking_numbers",
			idempotent=True,
		).json()
		return tuple(body["barcodes"])

	def create_labels(self, account, request):
		self.http.request(
			"POST",
			f"{self.url}/labels",
			json={"reference": request.reference},
			operation="create_labels",
			idempotent=False,
		)
		return LabelResult(
			carrier_shipment_id=None,
			parcels=tuple(
				ParcelLabel(
					index=parcel.index,
					tracking_number=number,
					label=PDF,
					label_format=request.label_format,
					carrier_label_id=None,
					tracking_url=None,
				)
				for parcel, number in zip(request.parcels, request.reserved_tracking_numbers, strict=True)
			),
			raw_reference=request.reference,
		)


def run_inline(method, **kwargs):
	"""frappe.enqueue, but the job runs now."""
	for key in ("queue", "job_id", "deduplicate", "enqueue_after_commit", "timeout"):
		kwargs.pop(key, None)
	return method(**kwargs)


class TestBulkLoad(RequestTestCase):
	SHIPMENTS = 200
	LIMIT = 60

	def setUp(self):
		frappe.db.savepoint("si_hardening_load")
		self.addCleanup(frappe.db.rollback, save_point="si_hardening_load")
		super().setUp()
		hooks = carrier_hooks({**CARRIERS, "fake_load": [f"{MODULE}.LoadAdapter"]})
		hooks.start()
		self.addCleanup(hooks.stop)
		set_settings(enabled=1)
		self.load_account = make_account(
			"_Test Load Account", carrier="fake_load", rate_limit_per_minute=self.LIMIT
		).name
		self.clock = Clock()
		self.session = LoadSession(self.clock)
		frappe.cache.delete_keys("si_rate::_Test Load Account")
		self.addCleanup(frappe.cache.delete_keys, "si_rate::_Test Load Account")
		for patcher in (
			patch.object(accounts, "new_session", return_value=self.session),
			patch.object(
				accounts, "RateLimiter", functools.partial(accounts.RateLimiter, clock=self.clock.time)
			),
			patch.object(
				accounts, "CarrierHttpClient", functools.partial(CarrierHttpClient, sleep=self.clock.sleep)
			),
			patch.object(labels, "_commit"),  # keep the test transaction
			patch.object(labels, "emit"),  # the outbox has its own tests
			patch("frappe.enqueue", side_effect=run_inline),
		):
			patcher.start()
			self.addCleanup(patcher.stop)

	def test_200_shipments_through_the_bulk_action(self):
		names = []
		for _i in range(self.SHIPMENTS):
			doc = self.shipment(si_carrier_account=self.load_account)
			doc.name = None
			doc.insert(ignore_permissions=True)
			doc.submit()
			names.append(doc.name)

		result = labels.create_labels_bulk(names)

		self.assertEqual((len(result["queued"]), result["skipped"]), (self.SHIPMENTS, []))
		statuses = frappe.get_all(
			"Shipment", filters={"name": ("in", names)}, pluck="si_label_status", distinct=True
		)
		self.assertEqual(statuses, ["LABELLED"])
		parcels = frappe.get_all(
			"Shipping Parcel", filters={"shipment": ("in", names)}, fields=["shipment", "tracking_number"]
		)
		self.assertEqual(len(parcels), self.SHIPMENTS)
		self.assertEqual(len({parcel.shipment for parcel in parcels}), self.SHIPMENTS)
		self.assertEqual(len({parcel.tracking_number for parcel in parcels}), self.SHIPMENTS)
		self.assertEqual(len(self.session.labels), self.SHIPMENTS)  # one paid label each

		# 2 calls per label, never more than the account's limit in a minute: the jobs waited.
		self.assertEqual(sum(self.session.windows.values()), 2 * self.SHIPMENTS)
		self.assertLessEqual(max(self.session.windows.values()), self.LIMIT)
		self.assertGreater(self.clock.slept, 0)

		# A second click on the bulk action labels nothing again.
		again = labels.create_labels_bulk(names)
		self.assertEqual(again["queued"], [])
		self.assertEqual(len(again["skipped"]), self.SHIPMENTS)
		self.assertEqual(len(self.session.labels), self.SHIPMENTS)
