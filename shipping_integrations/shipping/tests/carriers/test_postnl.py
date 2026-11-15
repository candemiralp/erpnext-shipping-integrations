"""The PostNL adapter: contract suite, request mapping, label decoding and error parsing.

HTTP goes through a real `CarrierHttpClient` over a scripted session that returns the fixtures in
`tests/fixtures/postnl/` (derived from the v4 specs, see `docs/carriers/postnl/SOURCES.md`).
"""

import dataclasses
import json
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from shipping_integrations.shipping.carriers.postnl import mapping, returns, tracking
from shipping_integrations.shipping.carriers.postnl.adapter import PostNLAdapter
from shipping_integrations.shipping.core.enums import Direction, Environment, ParcelStatus, ServiceLevel
from shipping_integrations.shipping.core.errors import (
	CapabilityError,
	CarrierAuthError,
	CarrierRateLimitError,
	CarrierServerError,
	CarrierValidationError,
)
from shipping_integrations.shipping.core.testing import factories
from shipping_integrations.shipping.core.testing.contract import AdapterContractTests
from shipping_integrations.shipping.http.client import CarrierHttpClient
from shipping_integrations.shipping.tests.fakes import FakeSession, response

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "postnl"
API_KEY = "pnl-key-7f3a9c2e5b1d"
SANDBOX = "https://api-sandbox.postnl.nl"
S = ServiceLevel

PRODUCT_ROWS = {
	("NL", S.STANDARD): "standard",
	("NL", S.SIGNATURE): "signature",
	("NL", S.NO_NEIGHBOUR): "stated_address_only",
	("NL", S.AGE_CHECK_18): "age_check_18",
	("NL", S.INSURED): "insured",
	("BE", S.STANDARD): "standard",
	("BE", S.SIGNATURE): "signature",
	("BE", S.NO_NEIGHBOUR): "stated_address_only",
	("BE", S.INSURED): "insured",
	("DE", S.STANDARD): "eu_track_trace",
	("DE", S.INSURED): "eu_insured_plus",
}
# RETURN rows are keyed on the customer's (origin) country (ADR-017).
RETURN_ROWS = {("NL", S.STANDARD): "return_label", ("BE", S.STANDARD): "return_label"}
BE_RECEIVER = {
	"name": "Marie Peeters",
	"street": "Rue Royale",
	"house_number": "12",
	"house_number_addition": "bus 3",
	"postal_code": "1000",
	"city": "Bruxelles",
	"country": "BE",
	"email": "marie@example.be",
}
DE_RECEIVER = {
	"name": "Max Mustermann",
	"street": "Hauptstraße",
	"house_number": "5",
	"postal_code": "10115",
	"city": "Berlin",
	"country": "DE",
	"email": "max@example.de",
}


def fixture(name: str) -> dict:
	return json.loads((FIXTURES / f"{name}.json").read_text())


def make_account(rows=None, return_rows=None, **overrides):
	rows = PRODUCT_ROWS if rows is None else rows
	return_rows = RETURN_ROWS if return_rows is None else return_rows
	values = {
		"carrier": "postnl",
		"credentials": {"api_key": API_KEY},
		"customer_codes": {"customer_code": "DEVC", "customer_number": "11223344"},
		"product_map": {
			**{(Direction.OUTBOUND, country, service): code for (country, service), code in rows.items()},
			**{
				(Direction.RETURN, country, service): code for (country, service), code in return_rows.items()
			},
		},
	}
	return factories.make_account(**{**values, **overrides})


def make_request(receiver=None, **overrides):
	if receiver is not None:
		overrides["receiver"] = factories.make_address(**receiver)
	return factories.make_request(**overrides)


def make_adapter(*outcomes, account=None):
	"""The adapter over a session that answers with `outcomes` (fixture names, responses or errors)."""
	account = account or make_account()
	session = FakeSession(*(response(200, fixture(o)) if isinstance(o, str) else o for o in outcomes))
	client = CarrierHttpClient(
		session,
		auth=PostNLAdapter.make_auth(account, cache=None, session=session),
		parse_error=PostNLAdapter.parse_error,
		secrets=[API_KEY],
		sleep=lambda seconds: None,
	)
	return PostNLAdapter(client), session


def error(status: int, name: str):
	return response(status, fixture(name))


class RoutedSession(FakeSession):
	"""Answers by URL: labelconfirm with the label fixture, status calls with the barcode's fixture."""

	def __init__(self, label_fixture: str, statuses: dict[str, str]):
		super().__init__()
		self.label_fixture = label_fixture
		self.statuses = statuses

	def request(self, method, url, **kwargs):
		self.calls.append({"method": method, "url": url, **kwargs})
		if url.endswith(mapping.SHIPMENT_PATH):
			return response(200, fixture(self.label_fixture))
		barcode = url.rsplit("/", 1)[-1]
		if "/status/barcode/" in url and barcode in self.statuses:
			return response(200, fixture(self.statuses[barcode]))
		raise AssertionError(f"unexpected call: {method} {url}")


STATUS_FIXTURES = {"3SDEVC000000011": "status_nl_delivered", "3SDEVC000000012": "status_be_in_transit"}


class _PostNLContract(AdapterContractTests):
	label_fixture = "labelconfirm_nl_multi"
	receiver = None
	parcel_count = 2

	def make_adapter(self):
		account = make_account()
		session = RoutedSession(self.label_fixture, STATUS_FIXTURES)
		client = CarrierHttpClient(
			session,
			auth=PostNLAdapter.make_auth(account, cache=None, session=session),
			parse_error=PostNLAdapter.parse_error,
			secrets=[API_KEY],
			sleep=lambda seconds: None,
		)
		return PostNLAdapter(client)

	def tracking_numbers(self):
		return list(STATUS_FIXTURES)

	def make_account(self):
		return make_account()

	def make_request(self):
		return make_request(self.receiver, parcel_count=self.parcel_count)

	def failing_calls(self, adapter, account):
		unauthorized, _session = make_adapter(error(401, "error_401"), error(401, "error_401"))
		rejected, _session = make_adapter(error(400, "error_400_validation"))
		return [
			lambda: unauthorized.create_labels(account, self.request),
			lambda: rejected.create_labels(account, self.request),
		]


class TestPostNLContractNL(_PostNLContract, unittest.TestCase):
	pass


class TestPostNLContractBE(_PostNLContract, unittest.TestCase):
	label_fixture = "labelconfirm_be"
	receiver = BE_RECEIVER
	parcel_count = 1


class TestPostNLContractDE(_PostNLContract, unittest.TestCase):
	label_fixture = "labelconfirm_de"
	receiver = DE_RECEIVER
	parcel_count = 1


class TestShipmentMapping(unittest.TestCase):
	def setUp(self):
		self.account = make_account()

	def body(self, request=None, account=None):
		return mapping.to_postnl_shipment(request or make_request(), account or self.account)

	def test_nl_body(self):
		body = self.body()
		self.assertEqual(
			body["sender"],
			{
				"customerNumber": "11223344",
				"customerCode": "DEVC",
				"address": {
					"street": "Industrieweg",
					"houseNumber": "10",
					"postalCode": "3542AD",
					"city": "Utrecht",
					"countryIso": "NL",
					"companyName": "Magnatlas B.V.",
				},
				"contact": {"email": "jan@example.com"},
			},
		)
		self.assertEqual(
			body["receiver"],
			{
				"address": {
					"street": "Damrak",
					"houseNumber": "1",
					"postalCode": "1012LG",
					"city": "Amsterdam",
					"countryIso": "NL",
				},
				"contact": {"lastName": "Jan Jansen", "email": "jan@example.com"},
			},
		)
		self.assertEqual(body["shipmentType"], "parcel")
		self.assertEqual(
			body["labelSettings"], {"outputType": "pdf", "pageOrientation": "portrait", "resolution": "200"}
		)
		self.assertEqual(
			body["items"],
			[{"dimensions": {"weight": 1500}, "customerReferences": {"shipmentReference": "SHIPMENT-00001"}}],
		)
		self.assertNotIn("services", body)  # STANDARD has no services
		self.assertNotIn("internationalShipmentData", body)

	def test_address_with_addition(self):
		for addition in ("bis", "A", "-3"):
			with self.subTest(addition=addition):
				request = make_request(
					{"street": "Kerkstraat", "house_number": "12", "house_number_addition": addition}
				)
				address = self.body(request)["receiver"]["address"]
				self.assertEqual(
					(address["street"], address["houseNumber"], address["houseNumberAddition"]),
					("Kerkstraat", "12", addition),
				)

	def test_be_bus_number(self):
		body = self.body(make_request(BE_RECEIVER))
		self.assertEqual(body["receiver"]["address"]["houseNumberAddition"], "bus 3")
		self.assertEqual(body["receiver"]["address"]["countryIso"], "BE")
		self.assertNotIn("type", body["receiver"])  # receiver.type is for EU parcels only

	def test_de_uses_bundle_and_receiver_type(self):
		body = self.body(make_request(DE_RECEIVER))
		self.assertEqual(body["internationalShipmentData"], {"bundle": "track_trace"})
		self.assertEqual(body["receiver"]["type"], "consumer")
		self.assertNotIn("services", body)

		business = self.body(make_request({**DE_RECEIVER, "company": "Muster GmbH"}))
		self.assertEqual(business["receiver"]["type"], "business")
		self.assertEqual(business["receiver"]["address"]["companyName"], "Muster GmbH")

	def test_weight_in_grams_rounded_up_and_dimensions_in_mm(self):
		parcel = factories.make_parcel(
			1,
			weight_kg=Decimal("1.2345"),
			length_cm=Decimal("30"),
			width_cm=Decimal("20.5"),
			height_cm=Decimal("9.96"),
		)
		item = self.body(make_request(parcels=(parcel,)))["items"][0]
		self.assertEqual(item["dimensions"], {"weight": 1235, "length": 300, "width": 205, "height": 100})
		self.assertEqual(mapping.grams(Decimal("2")), 2000)
		self.assertEqual(mapping.grams(Decimal("0.0001")), 1)

	def test_product_per_country_and_service(self):
		cases = [
			("NL", S.SIGNATURE, {"deliveryConfirmation": "signature"}),
			("NL", S.NO_NEIGHBOUR, {"statedAddressOnly": True}),
			("NL", S.AGE_CHECK_18, {"minimalAgeCheck": "18+"}),
			("BE", S.SIGNATURE, {"deliveryConfirmation": "signature"}),
			("BE", S.NO_NEIGHBOUR, {"statedAddressOnly": True}),
		]
		for country, service, services in cases:
			with self.subTest(country=country, service=service):
				receiver = BE_RECEIVER if country == "BE" else None
				body = self.body(make_request(receiver, service=service))
				self.assertEqual(body["services"], services)

	def test_insured_value(self):
		body = self.body(make_request(service=S.INSURED, insured_value=Decimal("250")))
		self.assertEqual(body["services"], {"insuredValue": 250.0})

		de = self.body(make_request(DE_RECEIVER, service=S.INSURED, insured_value=Decimal("250")))
		self.assertEqual(de["internationalShipmentData"], {"bundle": "insured_plus"})
		self.assertNotIn("services", de)

	def test_options_are_merged(self):
		request = make_request(service=S.SIGNATURE, options={S.NO_NEIGHBOUR})
		self.assertEqual(
			self.body(request)["services"], {"deliveryConfirmation": "signature", "statedAddressOnly": True}
		)

	def test_combined_tokens(self):
		account = make_account({("NL", S.SIGNATURE): "signature + stated_address_only"})
		body = self.body(make_request(service=S.SIGNATURE), account)
		self.assertEqual(body["services"], {"deliveryConfirmation": "signature", "statedAddressOnly": True})

	def test_reserved_barcodes_are_sent_in_parcel_order(self):
		request = make_request(
			parcel_count=2, reserved_tracking_numbers=("3SDEVC000000011", "3SDEVC000000012")
		)
		self.assertEqual(
			[item["barcode"] for item in self.body(request)["items"]], ["3SDEVC000000011", "3SDEVC000000012"]
		)
		self.assertTrue(
			all("barcode" not in item for item in self.body(make_request(parcel_count=2))["items"])
		)

	def test_unmapped_or_invalid_products_raise_capability_error(self):
		cases = {
			"no row": (make_account({("NL", S.STANDARD): "standard"}), make_request(service=S.SIGNATURE)),
			"unknown token": (make_account({("NL", S.STANDARD): "3085"}), make_request()),
			"other country": (
				make_account({("BE", S.STANDARD): "eu_track_trace"}),
				make_request(BE_RECEIVER),
			),
			"age check to BE": (
				make_account({("BE", S.STANDARD): "age_check_18"}),
				make_request(BE_RECEIVER),
			),
			"two bundles": (
				make_account({("DE", S.STANDARD): "eu_track_trace", ("DE", S.INSURED): "eu_insured"}),
				make_request(DE_RECEIVER, options={S.INSURED}, insured_value=Decimal("40")),
			),
		}
		for case, (account, request) in cases.items():
			with self.subTest(case=case), self.assertRaises(CapabilityError):
				mapping.to_postnl_shipment(request, account)

	def test_missing_customer_codes(self):
		account = make_account(customer_codes={"customer_code": "DEVC"})
		with self.assertRaisesRegex(CapabilityError, "customer code and customer number"):
			mapping.to_postnl_shipment(make_request(), account)

	def test_capability_error_comes_before_any_call(self):
		account = make_account({("NL", S.STANDARD): "no_such_product"})
		adapter, session = make_adapter(account=account)
		with self.assertRaises(CapabilityError):
			adapter.create_labels(account, make_request())
		self.assertEqual(session.calls, [])


class TestLabelMapping(unittest.TestCase):
	def setUp(self):
		self.account = make_account()

	def test_multi_parcel_matched_by_reserved_barcode(self):
		payload = fixture("labelconfirm_nl_multi")
		payload["items"].reverse()  # the order of the response doesn't matter with our barcodes
		request = make_request(
			parcel_count=2, reserved_tracking_numbers=("3SDEVC000000011", "3SDEVC000000012")
		)
		result = mapping.from_postnl_labels(payload, request)
		self.assertEqual(
			[(label.index, label.tracking_number) for label in result.parcels],
			[(1, "3SDEVC000000011"), (2, "3SDEVC000000012")],
		)
		self.assertTrue(all(label.label.startswith(b"%PDF") for label in result.parcels))
		self.assertEqual(result.carrier_shipment_id, "3SDEVC000000011")
		self.assertEqual(result.raw_reference, "0f8fad5b-d9cb-469f-a165-70867728950e")

	def test_without_reserved_numbers_items_follow_parcel_order(self):
		result = mapping.from_postnl_labels(fixture("labelconfirm_nl_multi"), make_request(parcel_count=2))
		self.assertEqual(
			[label.tracking_number for label in result.parcels], ["3SDEVC000000011", "3SDEVC000000012"]
		)
		self.assertIsNone(result.parcels[0].carrier_label_id)

	def test_create_labels_sends_one_label_call(self):
		adapter, session = make_adapter("labelconfirm_nl_single")
		request = make_request(reserved_tracking_numbers=("3SDEVC000000011",))
		result = adapter.create_labels(self.account, request)
		self.assertEqual(result.parcels[0].tracking_number, "3SDEVC000000011")
		(call,) = session.calls
		self.assertEqual(
			(call["method"], call["url"]), ("POST", f"{SANDBOX}/shipment/delivery/v4/labelconfirm")
		)
		self.assertEqual(call["timeout"], (5, 60))
		self.assertEqual(call["headers"]["apikey"], API_KEY)
		self.assertEqual(call["json"]["items"][0]["barcode"], "3SDEVC000000011")

	def test_production_base_url(self):
		account = make_account(environment=Environment.PRODUCTION)
		adapter, session = make_adapter("labelconfirm_nl_single", account=account)
		adapter.create_labels(account, make_request())
		self.assertEqual(session.calls[0]["url"], "https://api.postnl.nl/shipment/delivery/v4/labelconfirm")

	def test_fewer_labels_than_parcels(self):
		adapter, _session = make_adapter("labelconfirm_missing_label")
		with self.assertRaisesRegex(CarrierServerError, "PostNL returned 1 labels for 2 parcels"):
			adapter.create_labels(self.account, make_request(parcel_count=2))

	def test_unknown_barcode(self):
		request = make_request(reserved_tracking_numbers=("3SDEVC000000099",))
		with self.assertRaisesRegex(CarrierServerError, "not requested"):
			mapping.from_postnl_labels(fixture("labelconfirm_nl_single"), request)

	def test_same_barcode_twice(self):
		payload = fixture("labelconfirm_nl_multi")
		payload["items"][1]["barcode"] = payload["items"][0]["barcode"]
		request = make_request(
			parcel_count=2, reserved_tracking_numbers=("3SDEVC000000011", "3SDEVC000000012")
		)
		with self.assertRaises(CarrierServerError):
			mapping.from_postnl_labels(payload, request)

	def test_malformed_labels(self):
		for name, message in (
			("labelconfirm_bad_base64", "not valid base64"),
			("labelconfirm_not_pdf", "not a PDF"),
		):
			with self.subTest(fixture=name):
				adapter, _session = make_adapter(name)
				with self.assertRaisesRegex(CarrierServerError, message) as caught:
					adapter.create_labels(self.account, make_request())
				self.assertNotIn("R0lG", f"{caught.exception} {caught.exception.details}")  # no label bytes

	def test_item_without_label_or_barcode(self):
		for change in (
			{"labels": []},
			{"barcode": None},
			{"labels": [{"labelType": "Label", "label": None}]},
		):
			with self.subTest(change=change):
				payload = fixture("labelconfirm_nl_single")
				payload["items"][0].update(change)
				with self.assertRaises(CarrierServerError):
					mapping.from_postnl_labels(payload, make_request())

	def test_label_type_label_is_chosen(self):
		payload = fixture("labelconfirm_nl_single")
		labels = payload["items"][0]["labels"]
		labels.insert(0, {**labels[0], "labelType": "CN23", "label": "R0lGODlh"})
		result = mapping.from_postnl_labels(payload, make_request())
		self.assertTrue(result.parcels[0].label.startswith(b"%PDF"))

		labels[1]["labelType"] = "Other"
		with self.assertRaisesRegex(CarrierServerError, "2 labels for parcel 1"):
			mapping.from_postnl_labels(payload, make_request())

	def test_unparseable_responses(self):
		for outcome in (response(200, content=b"<html>"), response(200, ["not", "an", "object"])):
			with self.subTest(outcome=outcome.content[:10]):
				adapter, _session = make_adapter(outcome)
				with self.assertRaises(CarrierServerError):
					adapter.create_labels(self.account, make_request())


class TestParseError(unittest.TestCase):
	def violations(self, status, name):
		return PostNLAdapter.parse_error(error(status, name))

	def test_rfc9457_errors(self):
		self.assertEqual(
			self.violations(400, "error_400_validation"),
			[
				"Receiver.Address.postalCode is invalid or missing.",
				"Items.Barcode is not a valid 3S barcode.",
			],
		)
		self.assertEqual(
			self.violations(400, "error_400_barcode_spec_example"), ["CustomerCode must be 1-4 letters."]
		)

	def test_field_is_prefixed_when_the_message_lacks_it(self):
		self.assertEqual(
			self.violations(400, "error_400_customer"),
			[
				"Sender: The user is not authorized for this operation based on the provided customerCode "
				"or customerNumber."
			],
		)

	def test_title_or_message_without_errors(self):
		self.assertEqual(
			self.violations(400, "error_400_title_only"),
			["An error occurred calling the back-end webservice."],
		)
		self.assertEqual(
			self.violations(401, "error_401"), ["Failed to resolve API Key variable 'request.header.apikey'"]
		)

	def test_non_json_body(self):
		self.assertEqual(PostNLAdapter.parse_error(response(400, content=b"<html>Bad Request</html>")), [])
		self.assertEqual(PostNLAdapter.parse_error(response(400, ["x"])), [])

	def test_validation_error_reaches_the_shipment(self):
		adapter, _session = make_adapter(error(400, "error_400_validation"))
		with self.assertRaises(CarrierValidationError) as caught:
			adapter.create_labels(make_account(), make_request())
		self.assertIn("Receiver.Address.postalCode is invalid or missing.", caught.exception.violations)


class TestPostNLAdapter(unittest.TestCase):
	def setUp(self):
		self.account = make_account()
		self.adapter = PostNLAdapter(None)

	def test_capabilities(self):
		caps = PostNLAdapter.capabilities
		self.assertEqual(caps.directions, {Direction.OUTBOUND, Direction.RETURN})
		self.assertTrue(caps.multi_parcel and caps.reserve_tracking_numbers and caps.tracking_pull)
		self.assertTrue(caps.return_in_box)
		self.assertFalse(caps.void or caps.find_by_reference or caps.tracking_push)
		self.assertEqual(caps.required_credentials, {"api_key", "customer_code", "customer_number"})
		self.assertEqual(PostNLAdapter.display_name(), "PostNL")

	def test_valid_requests(self):
		requests = {
			"NL 2 parcels": make_request(parcel_count=2),
			"NL signature + no neighbour": make_request(service=S.SIGNATURE, options={S.NO_NEIGHBOUR}),
			"BE": make_request(BE_RECEIVER, parcel_count=2),
			"DE insured": make_request(DE_RECEIVER, service=S.INSURED, insured_value=Decimal("500")),
			"NL insured": make_request(service=S.INSURED, insured_value=Decimal("5000")),
			"31.5 kg": make_request(parcels=(factories.make_parcel(1, weight_kg=Decimal("31.5")),)),
		}
		for case, request in requests.items():
			with self.subTest(case=case):
				self.assertEqual(self.adapter.validate(self.account, request), [])

	def assert_invalid(self, request, expected, account=None):
		violations = self.adapter.validate(account or self.account, request)
		self.assertTrue(any(expected in v for v in violations), violations)

	def test_rejected_requests(self):
		cases = [
			(make_request({"country": "US"}), "does not ship OUTBOUND from NL to US"),
			(
				make_request(parcels=(factories.make_parcel(1, weight_kg=Decimal("32")),)),
				"maximum of 31.5 kg",
			),
			(make_request(DE_RECEIVER, parcel_count=2), "one parcel per shipment to DE"),
			(make_request(parcel_count=51), "at most 50 parcels"),
			(
				make_request({**BE_RECEIVER, "email": None}),
				"Receiver email is required for PostNL shipments to BE",
			),
			(
				make_request({**DE_RECEIVER, "email": None}),
				"Receiver email is required for PostNL shipments to DE",
			),
			(make_request(sender=factories.make_sender(email=None)), "Sender email is required"),
			(make_request(service=S.INSURED, insured_value=Decimal("5001")), "insures up to EUR 5000"),
			(
				make_request(DE_RECEIVER, service=S.INSURED, insured_value=Decimal("501")),
				"insures up to EUR 500",
			),
			(
				make_request(DE_RECEIVER, service=S.SIGNATURE),
				"Not available with postnl from NL to DE: SIGNATURE",
			),
			(make_request(BE_RECEIVER, service=S.AGE_CHECK_18), "Not available with postnl from NL to BE"),
			(make_request({"city": "C" * 36}), "Receiver city is longer than PostNL's 35 characters"),
			(make_request({"house_number_addition": "verdieping3"}), "house number addition is longer"),
			(make_request({"phone": "123"}), "Receiver phone must be 7 to 17 characters"),
		]
		for request, expected in cases:
			with self.subTest(expected=expected):
				self.assert_invalid(request, expected)

	def test_bad_product_rows_are_validation_problems(self):
		self.assert_invalid(
			make_request(), "'3085' is not a PostNL product", make_account({("NL", S.STANDARD): "3085"})
		)
		self.assert_invalid(
			make_request(BE_RECEIVER),
			"which PostNL offers only for NL",
			make_account({("BE", S.STANDARD): "age_check_18"}),
		)
		self.assert_invalid(
			make_request(), "customer code and customer number", make_account(customer_codes={})
		)

	def test_available_services(self):
		services = self.adapter.available_services(
			self.account, origin="NL", destination="BE", direction=Direction.OUTBOUND
		)
		self.assertEqual(services, {S.STANDARD, S.SIGNATURE, S.NO_NEIGHBOUR, S.INSURED})
		self.assertEqual(
			self.adapter.available_services(
				self.account, origin="NL", destination="DE", direction=Direction.OUTBOUND
			),
			{S.STANDARD, S.INSURED},
		)
		for origin, destination, direction in (
			("BE", "NL", Direction.OUTBOUND),
			("NL", "FR", Direction.OUTBOUND),
			("DE", "NL", Direction.RETURN),  # Return v4 has no international returns
			("NL", "DE", Direction.RETURN),
		):
			with self.subTest(origin=origin, destination=destination, direction=direction):
				self.assertEqual(
					self.adapter.available_services(
						self.account, origin=origin, destination=destination, direction=direction
					),
					frozenset(),
				)
		self.assertEqual(
			self.adapter.available_services(
				make_account({}), origin="NL", destination="NL", direction=Direction.OUTBOUND
			),
			frozenset(),
		)

	def test_tracking_url(self):
		self.assertEqual(
			self.adapter.tracking_url(self.account, "3SDEVC000000011", "1012 lg", "nl"),
			"https://jouw.postnl.nl/track-and-trace/3SDEVC000000011-NL-1012LG",
		)
		self.assertEqual(
			self.adapter.tracking_url(self.account, "3SDEVC000000031", "10115", "DE"),
			"https://jouw.postnl.nl/track-and-trace/3SDEVC000000031-DE-10115",
		)

	def test_reserve_tracking_numbers(self):
		adapter, session = make_adapter("barcode_two")
		numbers = adapter.reserve_tracking_numbers(self.account, make_request(parcel_count=2), 2)
		self.assertEqual(numbers, ("3SDEVC000000011", "3SDEVC000000012"))
		(call,) = session.calls
		self.assertEqual(call["url"], f"{SANDBOX}/shipment/delivery/v4/barcode")
		self.assertEqual(
			call["json"], {"customerNumber": "11223344", "customerCode": "DEVC", "numberOfBarcodes": 2}
		)

	def test_reserve_count_mismatch(self):
		adapter, _session = make_adapter("barcode_one")
		with self.assertRaisesRegex(CarrierServerError, "1 barcodes for 2 parcels"):
			adapter.reserve_tracking_numbers(self.account, make_request(parcel_count=2), 2)

	def test_ping_reserves_one_barcode(self):
		adapter, session = make_adapter("barcode_one")
		adapter.ping(self.account)
		self.assertEqual(session.calls[0]["json"]["numberOfBarcodes"], 1)
		self.assertTrue(session.calls[0]["url"].endswith("/shipment/delivery/v4/barcode"))

	def test_auth_error(self):
		adapter, session = make_adapter(error(401, "error_401"), error(401, "error_401"))
		with self.assertRaises(CarrierAuthError) as caught:
			adapter.create_labels(self.account, make_request())
		self.assertEqual(len(session.calls), 2)  # one retry after invalidating the auth
		self.assertNotIn(API_KEY, f"{caught.exception} {caught.exception.details}")

	def test_missing_api_key(self):
		with self.assertRaisesRegex(CarrierAuthError, "no PostNL API key"):
			PostNLAdapter.make_auth(make_account(credentials={}), cache=None, session=None)

	def test_rate_limit(self):
		adapter, _session = make_adapter(*(error(429, "error_429") for _attempt in range(4)))
		with self.assertRaises(CarrierRateLimitError):
			adapter.create_labels(self.account, make_request())

	def test_request_with_reserved_numbers_passes_validate(self):
		request = dataclasses.replace(make_request(parcel_count=2), reserved_tracking_numbers=("3SA", "3SB"))
		self.assertEqual(self.adapter.validate(self.account, request), [])


class TestTrackingMapping(unittest.TestCase):
	"""Shippingstatus v2 (ADR-014): the status list, unknown codes, returns and timestamps."""

	def events(self, name, barcode="3SDEVC000000011"):
		notices = []
		events = tracking.events_from_status(barcode, fixture(name), notices)
		return events, notices

	def test_every_postnl_status_code_maps(self):
		codes = fixture("status_codes")
		self.assertEqual(len(codes), 23, "PostNL's list: 1-23 without 10, plus 99")
		for row in codes:
			with self.subTest(code=row["code"], description=row["description_en"]):
				status, known = mapping.parcel_status(row["code"], row["phase"])
				self.assertTrue(known, "every listed code is in POSTNL_STATUS_MAP or ignored")
				if row["code"] in mapping.IGNORED_STATUS_CODES:
					self.assertIsNone(status)
				else:
					self.assertIsInstance(status, ParcelStatus)
		self.assertEqual(
			set(mapping.POSTNL_STATUS_MAP) | mapping.IGNORED_STATUS_CODES, {row["code"] for row in codes}
		)

	def test_key_codes(self):
		expected = {
			"1": ParcelStatus.PRE_ANNOUNCED,
			"2": ParcelStatus.HANDED_OVER,
			"5": ParcelStatus.IN_TRANSIT,
			"7": ParcelStatus.OUT_FOR_DELIVERY,
			"8": ParcelStatus.EXCEPTION,
			"11": ParcelStatus.DELIVERED,
			"12": ParcelStatus.AVAILABLE_FOR_PICKUP,
		}
		for code, status in expected.items():
			with self.subTest(code=code):
				self.assertEqual(mapping.POSTNL_STATUS_MAP[code], status)

	def test_unknown_code_falls_back_by_phase(self):
		self.assertEqual(mapping.parcel_status("24", "2"), (ParcelStatus.IN_TRANSIT, False))
		self.assertEqual(mapping.parcel_status("27", "3"), (ParcelStatus.EXCEPTION, False))
		self.assertEqual(mapping.parcel_status("28", None), (ParcelStatus.EXCEPTION, False))

	def test_unknown_codes_become_events_and_notices(self):
		events, notices = self.events("status_unknown_code", "3SDEVC000000014")
		self.assertEqual(
			[(e.raw_code, e.status) for e in events],
			[
				("1", ParcelStatus.PRE_ANNOUNCED),
				("24", ParcelStatus.IN_TRANSIT),
				("27", ParcelStatus.EXCEPTION),
			],
		)
		self.assertEqual(
			[(n.kind, n.key) for n in notices], [("postnl_status", "24"), ("postnl_status", "27")]
		)
		self.assertIn("mapped to EXCEPTION", notices[1].message)

	def test_delivered_history(self):
		events, notices = self.events("status_nl_delivered")
		self.assertEqual(notices, [])
		self.assertEqual(
			[(e.raw_code, e.status) for e in sorted(events, key=lambda e: e.occurred_at)],
			[
				("1", ParcelStatus.PRE_ANNOUNCED),
				("2", ParcelStatus.HANDED_OVER),
				("5", ParcelStatus.IN_TRANSIT),
				("7", ParcelStatus.OUT_FOR_DELIVERY),
				("11", ParcelStatus.DELIVERED),
			],
		)
		delivered = max(events, key=lambda e: e.occurred_at)
		self.assertEqual(delivered.raw_description, "Shipment delivered")
		self.assertTrue(all(e.tracking_number == "3SDEVC000000011" for e in events))

	def test_timestamps_are_amsterdam_time(self):
		events, _notices = self.events("status_nl_delivered")
		delivered = max(events, key=lambda e: e.occurred_at)
		# 13-11-2026 13:41:27 in Amsterdam (CET, UTC+1)
		self.assertEqual(
			delivered.occurred_at.astimezone(timezone.utc),
			datetime(2026, 11, 13, 12, 41, 27, tzinfo=timezone.utc),
		)
		summer = tracking._time({"TimeStamp": "01-07-2026 12:00:00"})
		self.assertEqual(summer.utcoffset(), timedelta(hours=2))

	def test_current_status_only(self):
		events, _notices = self.events("status_be_in_transit", "3SDEVC000000012")
		self.assertEqual([(e.raw_code, e.status) for e in events], [("5", ParcelStatus.IN_TRANSIT)])

	def test_return_to_sender_is_not_delivered(self):
		events, _notices = self.events("status_returned", "3SDEVC000000013")
		final = [e for e in events if e.occurred_at == max(e.occurred_at for e in events)]
		self.assertEqual(
			sorted((e.raw_code, e.status) for e in final),
			[("11", ParcelStatus.RETURNED_TO_SENDER), ("J63", ParcelStatus.RETURNED_TO_SENDER)],
		)
		self.assertNotIn(ParcelStatus.DELIVERED, {e.status for e in events})
		j63 = next(e for e in events if e.raw_code == "J63")
		self.assertEqual(j63.location, "123456")

	def test_return_shipment_delivered_is_a_delivery_to_us(self):
		"""Return v4 parcels (ADR-018): "return shipment delivered" means arrived with us."""
		events, notices = self.events("status_return_delivered", "3SDEVC000000021")
		self.assertEqual(notices, [])
		self.assertEqual(
			[(e.raw_code, e.status, e.return_status) for e in events],
			[
				("1", ParcelStatus.PRE_ANNOUNCED, None),
				("2", ParcelStatus.HANDED_OVER, None),
				("5", ParcelStatus.IN_TRANSIT, None),
				("11", ParcelStatus.RETURNED_TO_SENDER, ParcelStatus.DELIVERED),
				("J63", ParcelStatus.RETURNED_TO_SENDER, ParcelStatus.DELIVERED),
			],
		)

	def test_a_return_going_back_to_the_customer_is_not_delivered(self):
		events, _notices = self.events("status_returned", "3SDEVC000000013")
		final = [e for e in events if e.raw_code in {"11", "J63"}]
		self.assertEqual(
			{(e.status, e.return_status) for e in final}, {(ParcelStatus.RETURNED_TO_SENDER, None)}
		)

	def test_outbound_delivery_has_no_return_status(self):
		events, _notices = self.events("status_nl_delivered")
		self.assertEqual({e.return_status for e in events}, {None})

	def test_return_code_delay(self):
		self.assertEqual(PostNLAdapter.capabilities.return_code_delay, timedelta(minutes=10))

	def test_not_found_has_no_events(self):
		events, notices = self.events("status_not_found", "3SDEVC000000099")
		self.assertEqual((events, notices), ([], []))

	def test_malformed_entries_are_skipped_with_a_notice(self):
		events, notices = self.events("status_malformed", "3SDEVC000000015")
		self.assertEqual([e.raw_code for e in sorted(events, key=lambda e: e.occurred_at)], ["1", "7"])
		self.assertEqual([n.kind for n in notices], ["postnl_tracking_malformed"] * 2)
		self.assertTrue(all(n.key == "3SDEVC000000015" for n in notices))

	def test_sandbox_multicollo_is_matched_by_barcode(self):
		"""Captured from the sandbox (redacted): both parcels of a multicollo shipment come back for
		either barcode, in no particular order."""
		payload = fixture("status_sandbox_multicollo")
		for barcode, expected in (
			("3SDEVC676319578", "15:13:57.910000"),
			("3SDEVC567173522", "15:13:58.470000"),
		):
			with self.subTest(barcode=barcode):
				notices = []
				events = tracking.events_from_status(barcode, payload, notices)
				self.assertEqual(notices, [])
				self.assertTrue(events)
				self.assertEqual({e.tracking_number for e in events}, {barcode})
				# The current status is repeated in OldStatus; it comes out once.
				self.assertEqual(
					[(e.raw_code, e.status) for e in events], [("1", ParcelStatus.PRE_ANNOUNCED)]
				)
				self.assertEqual({e.occurred_at.time().isoformat() for e in events}, {expected})

	def test_another_parcels_status_is_never_taken(self):
		payload = fixture("status_sandbox_multicollo")
		self.assertEqual(tracking.events_from_status("3SDEVC000000001", payload, []), [])

	def test_fractions_of_a_second_and_empty_objects(self):
		at = tracking._time({"TimeStamp": "14-11-2026 15:11:26.871"})
		self.assertEqual((at.second, at.microsecond), (26, 871000))
		self.assertIsNone(tracking._time({"TimeStamp": {}}))
		self.assertEqual(tracking._text({}), "")
		event = tracking._event("3S1", at, ParcelStatus.IN_TRANSIT, "5", {}, {})
		self.assertEqual((event.raw_description, event.location), ("", None))

	def test_garbage_payloads_give_no_events(self):
		for payload in (None, [], "text", {"CompleteStatus": None}, {"CompleteStatus": {"Shipment": "x"}}):
			with self.subTest(payload=payload):
				self.assertEqual(tracking.events_from_status("3S1", payload, []), [])


class TestFetchTracking(unittest.TestCase):
	def setUp(self):
		self.account = make_account()

	def test_one_get_per_barcode_with_history(self):
		adapter, session = make_adapter("status_nl_delivered", "status_be_in_transit")
		events = adapter.fetch_tracking(
			self.account, ["3SDEVC000000011", "3SDEVC000000012", "3SDEVC000000011"]
		)
		self.assertEqual({e.tracking_number for e in events}, {"3SDEVC000000011", "3SDEVC000000012"})
		self.assertEqual([call["method"] for call in session.calls], ["GET", "GET"])
		self.assertEqual(session.calls[0]["url"], f"{SANDBOX}/shipment/v2/status/barcode/3SDEVC000000011")
		self.assertEqual(session.calls[0]["params"], {"detail": "true", "language": "EN"})
		self.assertEqual(session.calls[0]["headers"]["apikey"], API_KEY)

	def test_404_skips_only_that_barcode(self):
		adapter, _session = make_adapter(response(404, {"message": "Not found"}), "status_be_in_transit")
		events = adapter.fetch_tracking(self.account, ["3SDEVC000000099", "3SDEVC000000012"])
		self.assertEqual({e.tracking_number for e in events}, {"3SDEVC000000012"})

	def test_unknown_codes_are_collected_on_the_adapter(self):
		adapter, _session = make_adapter("status_unknown_code")
		adapter.fetch_tracking(self.account, ["3SDEVC000000014"])
		self.assertEqual([n.key for n in adapter.notices], ["24", "27"])

	def test_auth_error_fails_the_batch(self):
		adapter, _session = make_adapter(error(401, "error_401"), error(401, "error_401"))  # one refresh
		with self.assertRaises(CarrierAuthError):
			adapter.fetch_tracking(self.account, ["3SDEVC000000011"])

	def test_rate_limit_fails_the_batch(self):
		adapter, _session = make_adapter(*[error(429, "error_429")] * 4)
		with self.assertRaises(CarrierRateLimitError):
			adapter.fetch_tracking(self.account, ["3SDEVC000000011"])

	def test_non_json_answer(self):
		adapter, _session = make_adapter(response(200, content=b"<html>"))
		with self.assertRaises(CarrierServerError):
			adapter.fetch_tracking(self.account, ["3SDEVC000000011"])

	def test_production_base_url(self):
		account = make_account(environment=Environment.PRODUCTION)
		adapter, session = make_adapter("status_be_in_transit", account=account)
		adapter.fetch_tracking(account, ["3SDEVC000000012"])
		self.assertTrue(session.calls[0]["url"].startswith("https://api.postnl.nl/shipment/v2/status/"))


class TestPartnerBarcode(unittest.TestCase):
	def test_cross_border_label_carries_the_partner_number(self):
		request = make_request(DE_RECEIVER)
		result = mapping.from_postnl_labels(fixture("labelconfirm_de"), request)
		self.assertEqual(result.parcels[0].partner_tracking_number, "00340434161094042557")

	def test_domestic_label_has_none(self):
		result = mapping.from_postnl_labels(fixture("labelconfirm_nl_single"), make_request())
		self.assertIsNone(result.parcels[0].partner_tracking_number)


# --- Returns (story 12, ADR-017)

NL_CUSTOMER = {"name": "Jan Jansen", "phone": "0612345678"}  # factories' default address is in NL
BE_CUSTOMER = {**BE_RECEIVER, "phone": "+32470123456"}
DE_CUSTOMER = {**DE_RECEIVER, "phone": "+4915112345678"}


def make_return_request(customer=None, **overrides):
	"""A return: the customer sends, the company (factories' sender) receives."""
	values = {
		"direction": Direction.RETURN,
		"sender": factories.make_address(**{**NL_CUSTOMER, **(customer or {})}),
		"receiver": factories.make_sender(),
	}
	return factories.make_request(**{**values, **overrides})


class ReturnSession(RoutedSession):
	"""Answers Return v4 with the return fixture, status calls as `RoutedSession`."""

	def request(self, method, url, **kwargs):
		if url.endswith(mapping.RETURN_PATH):
			self.calls.append({"method": method, "url": url, **kwargs})
			return response(200, fixture(self.label_fixture))
		return super().request(method, url, **kwargs)


class _PostNLReturnContract(_PostNLContract):
	label_fixture = "return_nl_label"
	customer = None

	def make_adapter(self):
		account = make_account()
		session = ReturnSession(self.label_fixture, STATUS_FIXTURES)
		client = CarrierHttpClient(
			session,
			auth=PostNLAdapter.make_auth(account, cache=None, session=session),
			parse_error=PostNLAdapter.parse_error,
			secrets=[API_KEY],
			sleep=lambda seconds: None,
		)
		return PostNLAdapter(client)

	def make_request(self):
		return make_return_request(self.customer)


class TestPostNLReturnContractNL(_PostNLReturnContract, unittest.TestCase):
	pass


class TestPostNLReturnContractBE(_PostNLReturnContract, unittest.TestCase):
	label_fixture = "return_be_label"
	customer = BE_CUSTOMER


class TestReturnMapping(unittest.TestCase):
	def setUp(self):
		self.account = make_account()

	def test_nl_body_swaps_the_roles(self):
		body = returns.to_postnl_return(make_return_request(), self.account)
		self.assertEqual(
			body,
			{
				"receiver": {
					"customerNumber": "11223344",
					"customerCode": "DEVC",
					"address": {
						"street": "Industrieweg",
						"houseNumber": "10",
						"postalCode": "3542AD",
						"city": "Utrecht",
						"countryIso": "NL",
						"companyName": "Magnatlas B.V.",
					},
					"contact": {"email": "jan@example.com"},
				},
				"sender": {
					"address": {
						"street": "Damrak",
						"houseNumber": "1",
						"postalCode": "1012LG",
						"city": "Amsterdam",
						"countryIso": "NL",
					},
					"contact": {
						"lastName": "Jan Jansen",
						"email": "jan@example.com",
						"mobileNumber": "0612345678",
					},
				},
				"labelSettings": {
					"printMethod": "consumerPrint",
					"outputType": "pdf",
					"pageOrientation": "portrait",
				},
				"returnOptions": {"domestic": {"returnPeriod": "35"}},
				"items": [
					{
						"dimensions": {"weight": 1500},
						"customerReferences": {"shipmentReference": "SHIPMENT-00001"},
					}
				],
				"shipmentType": "parcel",
			},
		)

	def test_return_code_is_retail_print(self):
		account = make_account(return_rows={("NL", S.STANDARD): "return_code"})
		body = returns.to_postnl_return(make_return_request(), account)
		self.assertEqual(body["labelSettings"]["printMethod"], "retailPrint")

	def test_product_per_origin_country(self):
		account = make_account(
			return_rows={("NL", S.STANDARD): "return_label", ("BE", S.STANDARD): "return_code"}
		)
		body = returns.to_postnl_return(make_return_request(BE_CUSTOMER), account)
		self.assertEqual(body["labelSettings"]["printMethod"], "retailPrint")
		self.assertEqual(body["sender"]["address"]["countryIso"], "BE")
		self.assertEqual(body["sender"]["address"]["houseNumberAddition"], "bus 3")

		nl_only = make_account(return_rows={("NL", S.STANDARD): "return_label"})
		with self.assertRaisesRegex(CapabilityError, "no PostNL RETURN product for STANDARD for BE"):
			returns.to_postnl_return(make_return_request(BE_CUSTOMER), nl_only)

	def test_reserved_barcode_is_sent(self):
		request = make_return_request(reserved_tracking_numbers=("3SDEVC000000021",))
		body = returns.to_postnl_return(request, self.account)
		self.assertEqual(body["items"][0]["barcode"], "3SDEVC000000021")

	def test_tokens_belong_to_their_direction(self):
		outbound_token = make_account(return_rows={("NL", S.STANDARD): "standard"})
		with self.assertRaisesRegex(CapabilityError, "'standard' is not a PostNL return product"):
			returns.to_postnl_return(make_return_request(), outbound_token)
		return_token = make_account({("NL", S.STANDARD): "return_label"})
		with self.assertRaisesRegex(CapabilityError, "'return_label' is not a PostNL product"):
			mapping.to_postnl_shipment(make_request(), return_token)

	def test_more_than_one_parcel_is_refused_before_any_call(self):
		adapter, session = make_adapter()
		with self.assertRaisesRegex(CapabilityError, "one parcel per return"):
			adapter.create_labels(self.account, make_return_request(parcel_count=2))
		self.assertEqual(session.calls, [])


class TestReturnValidation(unittest.TestCase):
	def setUp(self):
		self.account = make_account()
		self.adapter = PostNLAdapter(None)

	def test_valid_returns(self):
		for case, request in {
			"NL": make_return_request(),
			"BE": make_return_request(BE_CUSTOMER),
			"BE to a BE return address": make_return_request(
				BE_CUSTOMER, receiver=factories.make_sender(**{**BE_RECEIVER, "name": "Depot"})
			),
			"31.5 kg": make_return_request(parcels=(factories.make_parcel(1, weight_kg=Decimal("31.5")),)),
		}.items():
			with self.subTest(case=case):
				self.assertEqual(self.adapter.validate(self.account, request), [])

	def test_rejected_returns(self):
		cases = [
			(make_return_request(DE_CUSTOMER), "does not ship RETURN from DE to NL"),
			(make_return_request(parcel_count=2), "one parcel per return"),
			(
				make_return_request(parcels=(factories.make_parcel(1, weight_kg=Decimal("32")),)),
				"maximum of 31.5 kg",
			),
			(make_return_request({"email": None}), "Sender email is required by PostNL for returns"),
			(make_return_request({"phone": None}), "Sender mobile number is required by PostNL for returns"),
			(make_return_request({"name": "N" * 36}), "Sender name is longer than PostNL's 35 characters"),
		]
		for request, expected in cases:
			with self.subTest(expected=expected):
				violations = self.adapter.validate(self.account, request)
				self.assertTrue(any(expected in v for v in violations), violations)

	def test_return_services_by_origin(self):
		for origin, destination, expected in (
			("NL", "NL", {S.STANDARD}),
			("BE", "NL", {S.STANDARD}),
			("BE", "BE", {S.STANDARD}),
			("NL", "BE", {S.STANDARD}),
			("DE", "NL", set()),
		):
			with self.subTest(origin=origin, destination=destination):
				self.assertEqual(
					self.adapter.available_services(
						self.account, origin=origin, destination=destination, direction=Direction.RETURN
					),
					expected,
				)
		only_be = make_account(return_rows={("BE", S.STANDARD): "return_label"})
		self.assertEqual(
			self.adapter.available_services(
				only_be, origin="NL", destination="NL", direction=Direction.RETURN
			),
			frozenset(),
		)


class TestReturnLabels(unittest.TestCase):
	def test_create_labels_calls_return_v4(self):
		account = make_account()
		adapter, session = make_adapter("return_nl_label", account=account)
		result = adapter.create_labels(account, make_return_request())

		(call,) = session.calls
		self.assertEqual((call["method"], call["url"]), ("POST", SANDBOX + mapping.RETURN_PATH))
		self.assertEqual(call["headers"]["apikey"], API_KEY)
		self.assertEqual(call["timeout"], (5, 60))  # connect, read
		(label,) = result.parcels
		self.assertEqual((label.index, label.tracking_number), (1, "3SDEVC000000021"))
		self.assertTrue(label.label.startswith(b"%PDF"))
		self.assertIsNone(label.return_code)
		self.assertIsNone(label.return_code_label)
		today = datetime.now(timezone(timedelta(hours=1))).date()
		self.assertIn((label.expires_on - today).days, (34, 35, 36))  # 35 days, Amsterdam date
		self.assertEqual(result.carrier_shipment_id, "3SDEVC000000021")

	def test_return_code_and_expiry(self):
		account = make_account(return_rows={("NL", S.STANDARD): "return_code"})
		result = returns.from_postnl_return(
			fixture("return_code"), make_return_request(), account, today=datetime(2026, 11, 15).date()
		)
		(label,) = result.parcels
		self.assertEqual(label.return_code, "3SDEVC000000023")  # PostNL's code is the barcode
		self.assertTrue(label.return_code_label.startswith(b"%PDF"))
		self.assertTrue(label.label.startswith(b"%PDF"))
		self.assertEqual(label.expires_on, datetime(2026, 12, 20).date())

	def test_printable_label_ignores_nothing_else(self):
		"""consumerPrint: the parcel label only, no code."""
		result = returns.from_postnl_return(
			fixture("return_be_label"),
			make_return_request(BE_CUSTOMER),
			make_account(),
			today=datetime(2026, 11, 15).date(),
		)
		self.assertIsNone(result.parcels[0].return_code)

	def test_malformed_return_responses(self):
		account = make_account()
		code_account = make_account(return_rows={("NL", S.STANDARD): "return_code"})
		request = make_return_request()
		no_code = fixture("return_nl_label")
		not_pdf = fixture("return_nl_label")
		not_pdf["items"][0]["labels"][0]["label"] = "aGVsbG8="
		two_items = fixture("return_nl_label")
		two_items["items"] *= 2
		cases = [
			({"items": []}, account, request, "0 return labels for 1 parcel"),
			(two_items, account, request, "2 return labels for 1 parcel"),
			({"items": [{"labels": []}]}, account, request, "no barcode"),
			(not_pdf, account, request, "is not a PDF"),
			(no_code, code_account, request, "no return code label"),
			(
				fixture("return_nl_label"),
				account,
				dataclasses.replace(request, reserved_tracking_numbers=("3SDEVC000000099",)),
				"was not requested",
			),
		]
		for payload, acc, req, expected in cases:
			with self.subTest(expected=expected), self.assertRaisesRegex(CarrierServerError, expected):
				returns.from_postnl_return(payload, req, acc, today=datetime(2026, 11, 15).date())

	def test_rejected_route_is_a_validation_error(self):
		adapter, _session = make_adapter(error(400, "error_400_return_product"))
		with self.assertRaises(CarrierValidationError) as caught:
			adapter.create_labels(make_account(), make_return_request())
		self.assertIn("can not be mapped to a Product", str(caught.exception.violations))
