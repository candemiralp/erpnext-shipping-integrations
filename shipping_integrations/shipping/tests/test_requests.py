import dataclasses
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from shipping_integrations.shipping.core.enums import Direction, ServiceLevel
from shipping_integrations.shipping.core.errors import CapabilityError, ShippingValidationError
from shipping_integrations.shipping.services.requests import build_request
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter
from shipping_integrations.shipping.tests.utils import (
	COMPANY,
	TEST_CARRIERS,
	carrier_hooks,
	company_address,
	customer_address,
	customer_contact,
	ensure_company,
	ensure_customer,
	make_account,
	make_shipment,
)

MODULE = "shipping_integrations.shipping.tests.test_requests"


class SingleParcelAdapter(FakeAdapter):
	code = "fake_single"
	capabilities = dataclasses.replace(FakeAdapter.capabilities, multi_parcel=False)


class ContactForCrossBorder(FakeAdapter):
	"""Like PostNL: a cross-border receiver needs an email or phone."""

	code = "fake_cross_border"

	def validate(self, account, request):
		violations = super().validate(account, request)
		receiver = request.receiver
		if request.sender.country != receiver.country and not (receiver.email or receiver.phone):
			violations.append("Receiver email or phone is required for cross-border shipments")
		return violations


class ReturnsAdapter(FakeAdapter):
	code = "fake_returns"
	capabilities = dataclasses.replace(
		FakeAdapter.capabilities, directions=frozenset({Direction.OUTBOUND, Direction.RETURN})
	)

	def available_services(self, account, *, origin, destination, direction):
		return frozenset({ServiceLevel.STANDARD})


CARRIERS = {
	**TEST_CARRIERS,
	"fake_single": [f"{MODULE}.SingleParcelAdapter"],
	"fake_cross_border": [f"{MODULE}.ContactForCrossBorder"],
	"fake_returns": [f"{MODULE}.ReturnsAdapter"],
}


class RequestTestCase(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_company()

	def setUp(self):
		hooks = carrier_hooks(CARRIERS)
		hooks.start()
		self.addCleanup(hooks.stop)
		frappe.db.delete("Carrier Account")
		self.account = make_account().name
		self.nl = customer_address("_Test NL", "Kerkstraat 12a", "1012 lg", "Amsterdam", "Netherlands")
		self.contact = customer_contact(email_ids=[{"email_id": "jan@example.com", "is_primary": 1}])

	def shipment(self, **overrides):
		values = {
			"si_carrier_account": self.account,
			"delivery_address_name": self.nl,
			"delivery_contact_name": self.contact,
		}
		return make_shipment(insert=False, **{**values, **overrides})

	def violations(self, shipment, error=ShippingValidationError) -> list[str]:
		with self.assertRaises(error) as caught:
			build_request(shipment)
		return caught.exception.details["violations"]


class TestBuildRequest(RequestTestCase):
	def test_outbound_request(self):
		request = build_request(self.shipment())

		self.assertEqual((request.reference, request.direction), ("_Test Shipment", Direction.OUTBOUND))
		self.assertEqual((request.service, request.options), (ServiceLevel.STANDARD, frozenset()))
		self.assertEqual(request.sender.company, COMPANY)
		self.assertEqual(
			(request.sender.street, request.sender.house_number, request.sender.postal_code),
			("Industrieweg", "10", "3542AD"),
		)
		receiver = request.receiver
		self.assertEqual(
			(receiver.name, receiver.company, receiver.email),
			("Jan Jansen", "_Test Shipping Customer", "jan@example.com"),
		)
		self.assertEqual(
			(receiver.street, receiver.house_number, receiver.house_number_addition, receiver.postal_code),
			("Kerkstraat", "12", "a", "1012LG"),
		)
		self.assertIsNone(request.insured_value)

	def test_parcel_rows_expanded_by_count(self):
		request = build_request(
			self.shipment(
				parcels=[
					{"weight": 2, "count": 2, "length": 30, "width": 20, "height": 10},
					{"weight": 0.75, "count": 1},
				]
			)
		)
		self.assertEqual([p.index for p in request.parcels], [1, 2, 3])
		self.assertEqual(
			[p.weight_kg for p in request.parcels], [Decimal("2.0"), Decimal("2.0"), Decimal("0.75")]
		)
		self.assertEqual(request.parcels[0].length_cm, Decimal("30.0"))
		self.assertIsNone(request.parcels[2].length_cm)

	def test_missing_weight_and_no_parcels(self):
		violations = self.violations(
			self.shipment(parcels=[{"weight": 1, "count": 1}, {"weight": 0, "count": 1}])
		)
		self.assertEqual(
			violations,
			["Shipment _Test Shipment, parcel row 2: Weight (kg) is required and must be more than 0"],
		)
		self.assertEqual(
			self.violations(self.shipment(parcels=[])), ["Shipment _Test Shipment: add at least one parcel"]
		)

	def test_single_parcel_carrier(self):
		self.account = make_account("_Test Single", carrier="fake_single").name
		violations = self.violations(self.shipment(parcels=[{"weight": 1, "count": 2}]), CapabilityError)
		self.assertIn("takes one parcel per shipment, this one has 2", violations[0])

	def test_unsupported_country(self):
		paris = customer_address("_Test FR", "Rue de Rivoli 10", "75001", "Paris", "France")
		violations = self.violations(self.shipment(delivery_address_name=paris), CapabilityError)
		self.assertEqual(
			violations, [f"Delivery address {paris}: Destination country FR is not supported yet"]
		)

	def test_unsupported_option_named(self):
		violations = self.violations(
			self.shipment(si_options='["SIGNATURE", "AGE_CHECK_18"]'), CapabilityError
		)
		self.assertEqual(
			violations, ["Shipment _Test Shipment: not available with fake from NL to NL: AGE_CHECK_18"]
		)

	def test_options_parsed(self):
		request = build_request(self.shipment(si_options='["SIGNATURE"]'))
		self.assertEqual(request.options, frozenset({ServiceLevel.SIGNATURE}))

	def test_bad_options(self):
		for raw, message in (
			("SIGNATURE", "must be a JSON list"),
			('{"a": 1}', "must be a JSON list"),
			('["FAST"]', "unknown Options 'FAST'"),
		):
			with self.subTest(raw=raw):
				violations = self.violations(self.shipment(si_options=raw))
				self.assertIn(message, violations[0])

	def test_email_required_for_cross_border(self):
		self.account = make_account("_Test Cross Border", carrier="fake_cross_border").name
		brussels = customer_address("_Test BE", "Rue Royale 12 bus 3", "1000", "Brussels", "Belgium")
		no_email = customer_contact("Piet", "Peeters")
		violations = self.violations(
			self.shipment(delivery_address_name=brussels, delivery_contact_name=no_email)
		)
		self.assertEqual(
			violations,
			["Shipment _Test Shipment: Receiver email or phone is required for cross-border shipments"],
		)

		with_phone = customer_contact(
			"Piet", "Peeters", phone_nos=[{"phone": "+32470123456", "is_primary_mobile_no": 1}]
		)
		request = build_request(
			self.shipment(delivery_address_name=brussels, delivery_contact_name=with_phone)
		)
		self.assertEqual(
			(request.receiver.house_number_addition, request.receiver.phone), ("bus 3", "+32470123456")
		)

	def test_si_fields_preferred_over_parsing(self):
		address = customer_address(
			"_Test NL split",
			"Kerkstraat 12 3 hoog achter",
			"1012LG",
			"Amsterdam",
			"Netherlands",
			si_street="Kerkstraat",
			si_house_number="12",
			si_house_number_addition="3hg",
		)
		receiver = build_request(self.shipment(delivery_address_name=address)).receiver
		self.assertEqual(
			(receiver.street, receiver.house_number, receiver.house_number_addition),
			("Kerkstraat", "12", "3hg"),
		)

	def test_returns_swap_sender_and_receiver(self):
		# A return (story 12) is picked up at the customer and delivered to the return address.
		self.account = make_account("_Test Returns", carrier="fake_returns").name
		request = build_request(
			self.shipment(
				si_is_return=1,
				pickup_from_type="Customer",
				pickup_company=None,
				pickup_customer=ensure_customer(),
				pickup_address_name=self.nl,
				pickup_contact_name=self.contact,
				delivery_to_type="Company",
				delivery_company=COMPANY,
				delivery_address_name=company_address(),
				delivery_contact_name=None,
			)
		)
		self.assertEqual(request.direction, Direction.RETURN)
		self.assertEqual(
			(request.sender.name, request.sender.company, request.sender.street, request.sender.email),
			("Jan Jansen", "_Test Shipping Customer", "Kerkstraat", "jan@example.com"),
		)
		self.assertEqual((request.receiver.company, request.receiver.street), (COMPANY, "Industrieweg"))

	def test_return_uses_the_return_address(self):
		other = frappe.db.get_value("Address", {"address_title": "_Test Return Depot"}) or (
			frappe.get_doc(
				{
					"doctype": "Address",
					"address_title": "_Test Return Depot",
					"address_line1": "Depotweg 3",
					"city": "Utrecht",
					"pincode": "3542AB",
					"country": "Netherlands",
					"links": [{"link_doctype": "Company", "link_name": COMPANY}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		self.account = make_account("_Test Returns", carrier="fake_returns", return_address=other).name
		shipment = self.shipment(
			si_is_return=1,
			pickup_from_type="Customer",
			pickup_customer=ensure_customer(),
			pickup_address_name=self.nl,
			pickup_contact_name=self.contact,
		)
		self.assertEqual(build_request(shipment).receiver.street, "Depotweg")

	def test_every_problem_at_once(self):
		bad = customer_address("_Test NL bad", "Kerkstraat", "1234", "Amsterdam", "Netherlands")
		violations = self.violations(
			self.shipment(delivery_address_name=bad, parcels=[{"weight": 0, "count": 1}], si_options="x")
		)
		self.assertEqual(len(violations), 4, violations)
		self.assertIn(f"Delivery address {bad}: postcode '1234' is invalid for NL", violations)

	def test_insured_uses_value_of_goods(self):
		self.account = make_account("_Test Returns", carrier="fake_returns").name
		with patch.object(
			ReturnsAdapter,
			"available_services",
			return_value=frozenset({ServiceLevel.STANDARD, ServiceLevel.INSURED}),
		):
			request = build_request(self.shipment(si_options='["INSURED"]', value_of_goods=250))
		self.assertEqual(request.insured_value, Decimal("250.0"))

	def test_disabled_account_and_missing_delivery_address(self):
		frappe.db.set_value("Carrier Account", self.account, "enabled", 0)
		violations = self.violations(self.shipment(delivery_address_name=None))
		self.assertEqual(
			violations,
			[
				f"Carrier Account {self.account} is disabled",
				"Shipment _Test Shipment: Delivery Address is required",
			],
		)

	def test_never_calls_the_carrier(self):
		with patch("requests.Session.request", side_effect=AssertionError("no HTTP in validation")):
			build_request(self.shipment())
