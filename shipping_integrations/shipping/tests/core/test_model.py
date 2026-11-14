import dataclasses
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from shipping_integrations.shipping.core.enums import Direction, Environment, ParcelStatus, ServiceLevel
from shipping_integrations.shipping.core.errors import ShippingValidationError
from shipping_integrations.shipping.core.model import AccountConfig, TrackingEvent
from shipping_integrations.shipping.core.testing.factories import (
	make_account,
	make_address,
	make_parcel,
	make_request,
)


class TestAddress(unittest.TestCase):
	def test_country_is_normalised_to_upper_case(self):
		self.assertEqual(make_address(country=" nl ").country, "NL")

	def test_country_must_be_alpha_2(self):
		for country in ("NLD", "N", "", "1A"):
			with self.subTest(country=country), self.assertRaisesRegex(ShippingValidationError, "country"):
				make_address(country=country)

	def test_house_number_digits_only(self):
		for number in ("12a", "", "twelve", "²"):
			with self.subTest(number=number), self.assertRaisesRegex(ShippingValidationError, "house number"):
				make_address(house_number=number)

	def test_all_violations_reported_together(self):
		with self.assertRaises(ShippingValidationError) as caught:
			make_address(name="", street=" ", city="", postal_code="", house_number="x", country="")
		self.assertEqual(len(caught.exception.violations), 6)

	def test_frozen(self):
		with self.assertRaises(dataclasses.FrozenInstanceError):
			make_address().city = "Rotterdam"


class TestParcel(unittest.TestCase):
	def test_weight_must_be_positive(self):
		for weight in (Decimal("0"), Decimal("-1"), None):
			with self.subTest(weight=weight), self.assertRaisesRegex(ShippingValidationError, "weight"):
				make_parcel(weight_kg=weight)

	def test_dimensions_positive_when_given(self):
		self.assertEqual(make_parcel(length_cm=Decimal("30")).length_cm, Decimal("30"))
		with self.assertRaisesRegex(ShippingValidationError, "height"):
			make_parcel(height_cm=Decimal("0"))

	def test_index_starts_at_one(self):
		with self.assertRaisesRegex(ShippingValidationError, "index"):
			make_parcel(index=0)


class TestShipmentRequest(unittest.TestCase):
	def test_needs_at_least_one_parcel(self):
		with self.assertRaisesRegex(ShippingValidationError, "at least one parcel"):
			make_request(parcels=())

	def test_parcel_indexes_are_one_to_n(self):
		with self.assertRaisesRegex(ShippingValidationError, "1..n"):
			make_request(parcels=(make_parcel(1), make_parcel(3)))

	def test_collections_are_made_immutable(self):
		request = make_request(parcels=[make_parcel(1)], options=[ServiceLevel.SIGNATURE])
		self.assertIsInstance(request.parcels, tuple)
		self.assertEqual(request.options, frozenset({ServiceLevel.SIGNATURE}))
		self.assertEqual(request.services, {ServiceLevel.STANDARD, ServiceLevel.SIGNATURE})

	def test_reference_required(self):
		with self.assertRaisesRegex(ShippingValidationError, "reference"):
			make_request(reference=" ")

	def test_insured_needs_a_value(self):
		with self.assertRaisesRegex(ShippingValidationError, "INSURED"):
			make_request(options={ServiceLevel.INSURED})
		with self.assertRaisesRegex(ShippingValidationError, "INSURED"):
			make_request(service=ServiceLevel.INSURED, insured_value=Decimal("0"))
		make_request(options={ServiceLevel.INSURED}, insured_value=Decimal("100"))

	def test_insured_value_not_negative(self):
		with self.assertRaisesRegex(ShippingValidationError, "negative"):
			make_request(insured_value=Decimal("-1"))

	def test_reserved_tracking_numbers_one_per_parcel(self):
		with self.assertRaisesRegex(ShippingValidationError, "one tracking number per parcel"):
			make_request(parcel_count=2, reserved_tracking_numbers=("3S1",))
		request = make_request(parcel_count=2, reserved_tracking_numbers=["3S1", "3S2"])
		self.assertEqual(request.reserved_tracking_numbers, ("3S1", "3S2"))

	def test_direction_defaults_outbound(self):
		self.assertEqual(make_request().direction, Direction.OUTBOUND)


class TestTrackingEvent(unittest.TestCase):
	def event(self, occurred_at):
		return TrackingEvent("3S1", occurred_at, ParcelStatus.IN_TRANSIT, "J01", "Sorted", None)

	def test_needs_tz_aware_time(self):
		with self.assertRaisesRegex(ValueError, "tz-aware"):
			self.event(datetime(2026, 11, 13, 9, 0))
		self.event(datetime(2026, 11, 13, 9, 0, tzinfo=timezone.utc))

	def test_dedupe_key_ignores_the_offset(self):
		utc = self.event(datetime(2026, 11, 13, 9, 0, tzinfo=timezone.utc))
		amsterdam = self.event(datetime(2026, 11, 13, 10, 0, tzinfo=timezone(timedelta(hours=1))))
		self.assertEqual(utc.dedupe_key("postnl"), amsterdam.dedupe_key("postnl"))
		self.assertEqual(len(utc.dedupe_key("postnl")), 64)

	def test_dedupe_key_differs_per_carrier_code_and_time(self):
		at = datetime(2026, 11, 13, 9, 0, tzinfo=timezone.utc)
		key = self.event(at).dedupe_key("postnl")
		self.assertNotEqual(key, self.event(at).dedupe_key("dhl"))
		self.assertNotEqual(key, self.event(at + timedelta(seconds=1)).dedupe_key("postnl"))
		other_code = TrackingEvent("3S1", at, ParcelStatus.IN_TRANSIT, "J02", "Sorted", None)
		self.assertNotEqual(key, other_code.dedupe_key("postnl"))


class TestAccountConfig(unittest.TestCase):
	def test_repr_masks_every_credential(self):
		account = make_account(
			credentials={"client_id": "id-1234567890", "client_secret": "secret-0987654321"}
		)
		text = repr(account)
		self.assertNotIn("id-1234567890", text)
		self.assertNotIn("secret-0987654321", text)
		self.assertIn("'client_secret': '***'", text)
		self.assertEqual(str(account), text)
		self.assertIn("DEVC", text)  # customer codes are not secrets

	def test_mappings_are_read_only(self):
		credentials = {"api_key": "key-1234567890"}
		account = AccountConfig("A", "fake", Environment.SANDBOX, credentials)
		credentials["api_key"] = "changed"
		self.assertEqual(account.credentials["api_key"], "key-1234567890")
		with self.assertRaises(TypeError):
			account.credentials["api_key"] = "x"

	def test_product_map(self):
		key = (Direction.OUTBOUND, "BE", ServiceLevel.STANDARD)
		account = make_account(product_map={key: "4946"})
		self.assertEqual(account.product_map[key], "4946")
