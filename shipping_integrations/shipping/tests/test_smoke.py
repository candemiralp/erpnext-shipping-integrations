"""Smoke test script (story 14), with a scripted adapter instead of the carrier's sandbox."""

import contextlib
import dataclasses
import io
import os
import shutil

import frappe
from frappe.tests.utils import FrappeTestCase

from shipping_integrations.shipping import smoke
from shipping_integrations.shipping.core.enums import Direction
from shipping_integrations.shipping.core.errors import CarrierValidationError
from shipping_integrations.shipping.core.model import LabelResult, ParcelLabel
from shipping_integrations.shipping.tests.test_labels import PDF
from shipping_integrations.shipping.tests.test_requests import CARRIERS, ReturnsAdapter
from shipping_integrations.shipping.tests.utils import (
	carrier_hooks,
	ensure_company,
	make_account,
	make_user,
)

MODULE = "shipping_integrations.shipping.tests.test_smoke"
ACCOUNT = "_Test Smoke Account"


class Calls:
	def reset(self):
		self.reserved = []
		self.created = []
		self.tracked = []
		self.fail_for = None  # receiver country whose label call fails


CALLS = Calls()


class SmokeAdapter(ReturnsAdapter):
	code = "fake_smoke"
	capabilities = dataclasses.replace(ReturnsAdapter.capabilities, reserve_tracking_numbers=True)

	def reserve_tracking_numbers(self, account, request, count):
		CALLS.reserved.append(request.reference)
		return tuple(f"3S{request.reference}{i}" for i in range(1, count + 1))

	def create_labels(self, account, request):
		CALLS.created.append(request)
		if request.receiver.country == CALLS.fail_for and request.direction == Direction.OUTBOUND:
			raise CarrierValidationError(["Receiver house number is invalid"])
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
					return_code_label=PDF if request.direction == Direction.RETURN else None,
				)
				for parcel, number in zip(request.parcels, request.reserved_tracking_numbers, strict=True)
			),
			raw_reference=request.reference,
		)

	def fetch_tracking(self, account, tracking_numbers):
		CALLS.tracked.append(tuple(tracking_numbers))
		return []


class TestSmoke(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_company()
		make_user("si-smoke-user@example.com", "Shipping User")

	def setUp(self):
		hooks = carrier_hooks({**CARRIERS, "fake_smoke": [f"{MODULE}.SmokeAdapter"]})
		hooks.start()
		self.addCleanup(hooks.stop)
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.db.delete("Carrier Account", {"name": ACCOUNT})
		frappe.db.delete("Carrier Product Map", {"parent": ACCOUNT})
		CALLS.reset()

	def account(self, *, returns: bool = True, **overrides) -> str:
		products = [
			{"direction": direction, "country": country, "service_level": "STANDARD", "carrier_product": "1"}
			for direction, country in (
				("OUTBOUND", "Netherlands"),
				("OUTBOUND", "Belgium"),
				("OUTBOUND", "Germany"),
				*((("RETURN", "Netherlands"), ("RETURN", "Belgium")) if returns else ()),
			)
		]
		return make_account(ACCOUNT, carrier="fake_smoke", products=products, **overrides).name

	def run_smoke(self, account: str) -> tuple[dict, str]:
		out = io.StringIO()
		with contextlib.redirect_stdout(out):
			result = smoke.run(account)
		self.addCleanup(shutil.rmtree, result["folder"], ignore_errors=True)
		return result, out.getvalue()

	def test_refuses_a_production_account(self):
		account = self.account(environment="Production")
		with self.assertRaises(frappe.ValidationError) as caught:
			smoke.run(account)
		self.assertIn("Sandbox", str(caught.exception))
		self.assertEqual(CALLS.created, [])

	def test_shipping_manager_only(self):
		account = self.account()
		frappe.set_user("si-smoke-user@example.com")
		with self.assertRaises(frappe.PermissionError):
			smoke.run(account)

	def test_every_step_passes_and_writes_no_documents(self):
		account = self.account()
		before = {doctype: frappe.db.count(doctype) for doctype in ("Shipment", "Shipping Parcel", "File")}

		result, output = self.run_smoke(account)

		self.assertTrue(result["ok"], output)
		self.assertEqual(
			[(step["step"], step["result"]) for step in result["steps"]],
			[
				("token", "PASS"),
				("outbound NL", "PASS"),
				("outbound BE", "PASS"),
				("outbound DE", "PASS"),
				("2 parcels NL", "PASS"),
				("return BE", "PASS"),
				("return NL", "PASS"),
				("tracking", "PASS"),
				("webhook signature", "SKIP"),
			],
		)
		self.assertIn("PASS outbound BE:", output)
		self.assertEqual(
			[
				(request.direction, request.sender.country, request.receiver.country)
				for request in CALLS.created
			],
			[
				(Direction.OUTBOUND, "NL", "NL"),
				(Direction.OUTBOUND, "NL", "BE"),
				(Direction.OUTBOUND, "NL", "DE"),
				(Direction.OUTBOUND, "NL", "NL"),
				(Direction.RETURN, "BE", "NL"),
				(Direction.RETURN, "NL", "NL"),
			],
		)
		self.assertEqual(len(CALLS.created[3].parcels), 2)
		self.assertEqual(len(CALLS.tracked[0]), 7)  # every label made
		# 7 labels plus 2 return codes, for a test print.
		self.assertEqual(len(os.listdir(result["folder"])), 9)
		self.assertEqual({doctype: frappe.db.count(doctype) for doctype in before}, before)

	def test_a_failed_step_doesnt_stop_the_others(self):
		CALLS.fail_for = "BE"
		result, output = self.run_smoke(self.account())

		self.assertFalse(result["ok"])
		steps = {step["step"]: step for step in result["steps"]}
		self.assertEqual(steps["outbound BE"]["result"], "FAIL")
		self.assertIn("Receiver house number is invalid", steps["outbound BE"]["detail"])
		self.assertEqual(steps["outbound DE"]["result"], "PASS")
		self.assertEqual(steps["tracking"]["result"], "PASS")
		self.assertIn("FAIL outbound BE: Receiver house number is invalid", output)

	def test_no_return_products_is_skipped(self):
		result, _output = self.run_smoke(self.account(returns=False))

		self.assertTrue(result["ok"])
		self.assertIn(("return", "SKIP"), [(step["step"], step["result"]) for step in result["steps"]])
