"""The contract suite runs against a tiny FakeAdapter, and fails adapters that break it."""

import dataclasses
import unittest
from datetime import datetime

from shipping_integrations.shipping.core.adapter import BaseAdapter, Capabilities
from shipping_integrations.shipping.core.enums import Direction, LabelFormat, ParcelStatus, ServiceLevel
from shipping_integrations.shipping.core.errors import CarrierAuthError
from shipping_integrations.shipping.core.model import LabelResult, ParcelLabel, TrackingEvent
from shipping_integrations.shipping.core.testing import factories
from shipping_integrations.shipping.core.testing.contract import AdapterContractTests

PDF = b"%PDF-1.4 fake label"

FIXTURES = {
	"labels": {"shipment_id": "FK-1", "barcodes": ["3SFAKE0000001", "3SFAKE0000002"]},
	"tracking": [
		{"barcode": "3SFAKE0000001", "code": "A01", "text": "Accepted", "at": "2026-11-13T09:00:00+01:00"},
		{"barcode": "3SFAKE0000001", "code": "I01", "text": "Delivered", "at": "2026-11-13T15:00:00+01:00"},
	],
}

STATUS_MAP = {"A01": ParcelStatus.HANDED_OVER, "I01": ParcelStatus.DELIVERED}


class FakeHttp:
	"""Returns fixture payloads by operation and records what it was asked."""

	def __init__(self, fixtures):
		self.fixtures = fixtures
		self.calls = []

	def get(self, operation, account):
		self.calls.append(operation)
		if operation not in self.fixtures:
			raise CarrierAuthError(
				"Carrier rejected the credentials", details={"operation": operation, "account": account.name}
			)
		return self.fixtures[operation]


class FakeAdapter(BaseAdapter):
	code = "fake"
	capabilities = Capabilities(
		directions=frozenset({Direction.OUTBOUND}),
		multi_parcel=True,
		void=False,
		reserve_tracking_numbers=False,
		find_by_reference=True,
		tracking_pull=True,
		tracking_push=False,
		return_in_box=False,
		label_formats=frozenset({LabelFormat.PDF_A6_PORTRAIT}),
		required_credentials=frozenset({"client_id", "client_secret"}),
	)
	countries = frozenset({"NL", "BE", "DE"})

	def available_services(self, account, *, origin, destination, direction):
		if origin != "NL" or destination not in self.countries:
			return frozenset()
		return frozenset({ServiceLevel.STANDARD, ServiceLevel.SIGNATURE})

	def create_labels(self, account, request):
		payload = self.http.get("labels", account)
		labels = tuple(
			ParcelLabel(
				index=parcel.index,
				tracking_number=barcode,
				label=PDF,
				label_format=request.label_format,
				carrier_label_id=None,
				tracking_url=None,
			)
			for parcel, barcode in zip(request.parcels, payload["barcodes"], strict=False)
		)
		return LabelResult(carrier_shipment_id=payload["shipment_id"], parcels=labels, raw_reference=None)

	def find_by_reference(self, account, reference):
		return None

	def fetch_tracking(self, account, tracking_numbers):
		return [
			TrackingEvent(
				tracking_number=row["barcode"],
				occurred_at=datetime.fromisoformat(row["at"]),
				status=STATUS_MAP[row["code"]],
				raw_code=row["code"],
				raw_description=row["text"],
				location=None,
			)
			for row in self.http.get("tracking", account)
			if row["barcode"] in tracking_numbers
		]


class FakeContract(AdapterContractTests):
	adapter_class = FakeAdapter

	def make_adapter(self):
		return self.adapter_class(FakeHttp(FIXTURES))

	def make_account(self):
		return factories.make_account(carrier=self.adapter_class.code)

	def make_request(self):
		return factories.make_request(parcel_count=2)

	def tracking_numbers(self):
		return ["3SFAKE0000001"]

	def failing_calls(self, adapter, account):
		empty = FakeAdapter(FakeHttp({}))
		return [lambda: empty.create_labels(account, self.request)]


class TestFakeAdapterContract(FakeContract, unittest.TestCase):
	pass


# --- Adapters that break the contract; the suite must fail them.


class LiesAboutVoid(FakeAdapter):
	capabilities = dataclasses.replace(FakeAdapter.capabilities, void=True)


class DropsAParcel(FakeAdapter):
	def create_labels(self, account, request):
		result = super().create_labels(account, request)
		return LabelResult(result.carrier_shipment_id, result.parcels[:1], result.raw_reference)


class EmptyPdf(FakeAdapter):
	def create_labels(self, account, request):
		result = super().create_labels(account, request)
		labels = tuple(dataclasses.replace(label, label=b"") for label in result.parcels)
		return LabelResult(result.carrier_shipment_id, labels, result.raw_reference)


class LeaksSecret(FakeAdapter):
	def void(self, account, tracking_number):
		raise self._unsupported(f"void with {account.credentials['client_secret']}")


class ShipsEverywhere(FakeAdapter):
	def available_services(self, account, *, origin, destination, direction):
		return frozenset({ServiceLevel.STANDARD})


class DropsRawCode(FakeAdapter):
	def fetch_tracking(self, account, tracking_numbers):
		events = super().fetch_tracking(account, tracking_numbers)
		return [TrackingEvent(e.tracking_number, e.occurred_at, e.status, "", "", None) for e in events]


class TestContractCatchesBrokenAdapters(unittest.TestCase):
	def assert_contract_fails(self, adapter_class, test_name):
		case_class = type("Case", (FakeContract, unittest.TestCase), {"adapter_class": adapter_class})
		result = unittest.TestResult()
		case_class(test_name).run(result)
		self.assertTrue(result.failures, f"{test_name} should fail for {adapter_class.__name__}")

	def test_capability_flag_without_implementation(self):
		self.assert_contract_fails(LiesAboutVoid, "test_contract_capability_flags_match_behaviour")

	def test_missing_label(self):
		self.assert_contract_fails(DropsAParcel, "test_contract_create_labels_one_label_per_parcel")

	def test_empty_pdf(self):
		self.assert_contract_fails(EmptyPdf, "test_contract_create_labels_one_label_per_parcel")

	def test_secret_in_error_message(self):
		self.assert_contract_fails(LeaksSecret, "test_contract_no_credential_in_errors_or_repr")

	def test_unsupported_destination_accepted(self):
		self.assert_contract_fails(ShipsEverywhere, "test_contract_validate_rejects_unsupported_destination")

	def test_raw_code_dropped(self):
		self.assert_contract_fails(DropsRawCode, "test_contract_fetch_tracking_maps_statuses")


class TestBaseAdapterDefaults(unittest.TestCase):
	def test_no_auth_generic_errors_and_no_op_ping(self):
		account = factories.make_account()
		self.assertIsNone(FakeAdapter.make_auth(account, cache=None, session=None))
		self.assertEqual(FakeAdapter.parse_error(object()), [])
		self.assertIsNone(FakeAdapter(FakeHttp({})).ping(account))
