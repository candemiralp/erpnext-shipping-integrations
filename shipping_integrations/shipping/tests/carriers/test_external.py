"""The External carrier passes the adapter contract; it never creates labels itself."""

import unittest

from shipping_integrations.shipping.carriers.external.adapter import ExternalAdapter
from shipping_integrations.shipping.core.enums import Direction, ServiceLevel
from shipping_integrations.shipping.core.errors import CapabilityError
from shipping_integrations.shipping.core.testing import factories
from shipping_integrations.shipping.core.testing.contract import AdapterContractTests


class TestExternalContract(AdapterContractTests, unittest.TestCase):
	def make_adapter(self):
		return ExternalAdapter(None)

	def make_account(self):
		return factories.make_account(carrier="external")

	def make_request(self):
		return factories.make_request(parcel_count=2)


class TestExternalAdapter(unittest.TestCase):
	def setUp(self):
		self.adapter = ExternalAdapter(None)
		self.account = factories.make_account(carrier="external")

	def test_capabilities(self):
		caps = ExternalAdapter.capabilities
		self.assertEqual(caps.directions, {Direction.OUTBOUND, Direction.RETURN})
		self.assertTrue(caps.multi_parcel)
		self.assertFalse(caps.tracking_pull or caps.void or caps.find_by_reference)
		self.assertEqual(ExternalAdapter.display_name(), "External")

	def test_create_labels_is_not_supported(self):
		with self.assertRaises(CapabilityError):
			self.adapter.create_labels(self.account, factories.make_request())

	def test_services_only_on_supported_routes(self):
		services = self.adapter.available_services(
			self.account, origin="NL", destination="DE", direction=Direction.RETURN
		)
		self.assertEqual(services, frozenset(ServiceLevel))
		self.assertEqual(
			self.adapter.available_services(
				self.account, origin="NL", destination="US", direction=Direction.OUTBOUND
			),
			frozenset(),
		)
