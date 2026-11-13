from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from shipping_integrations.shipping.core.errors import CapabilityError
from shipping_integrations.shipping.services import registry
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter

FAKE_PATH = "shipping_integrations.shipping.tests.core.test_contract.FakeAdapter"


def carrier_hooks(value):
	"""Patch the `shipping_carriers` hook as frappe.get_hooks returns it: {code: [path, ...]}."""
	real = frappe.get_hooks

	def fake(hook=None, *args, **kwargs):
		return value if hook == "shipping_carriers" else real(hook, *args, **kwargs)

	return patch("frappe.get_hooks", side_effect=fake)


class TestRegistryService(FrappeTestCase):
	def test_this_app_registers_no_carriers_yet(self):
		self.assertEqual(registry.get_adapters(), {})

	def test_loads_registered_adapter(self):
		with carrier_hooks({"fake": [FAKE_PATH]}):
			self.assertIs(registry.get_adapter("fake"), FakeAdapter)

	def test_same_path_registered_twice_is_fine(self):
		with carrier_hooks({"fake": [FAKE_PATH, FAKE_PATH]}):
			self.assertEqual(registry.get_adapters(), {"fake": FakeAdapter})

	def test_code_registered_by_two_apps_fails_loudly(self):
		with (
			carrier_hooks({"fake": [FAKE_PATH, "other_app.carriers.FakeAdapter"]}),
			self.assertRaisesRegex(ImportError, "registered once"),
		):
			registry.get_adapters()

	def test_broken_path_fails_loudly(self):
		with (
			carrier_hooks({"fake": ["shipping_integrations.no_such_module.Adapter"]}),
			self.assertRaisesRegex(ImportError, "can't be imported"),
		):
			registry.get_adapters()

	def test_unknown_code(self):
		with self.assertRaises(CapabilityError):
			registry.get_adapter("dhl")
