from frappe.tests.utils import FrappeTestCase

from shipping_integrations.shipping.carriers.external.adapter import ExternalAdapter
from shipping_integrations.shipping.carriers.postnl.adapter import PostNLAdapter
from shipping_integrations.shipping.core.errors import CapabilityError
from shipping_integrations.shipping.services import registry
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter
from shipping_integrations.shipping.tests.utils import FAKE_PATH, carrier_hooks


class TestRegistryService(FrappeTestCase):
	def test_this_app_registers_its_carriers(self):
		self.assertEqual(registry.get_adapters(), {"external": ExternalAdapter, "postnl": PostNLAdapter})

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
