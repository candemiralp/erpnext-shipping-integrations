"""Reusable contract suite that every carrier adapter must pass.

Usage, in an adapter's test module::

        class TestPostNLContract(AdapterContractTests, unittest.TestCase):
            def make_adapter(self):
                return PostNLAdapter(FakeHttp(fixtures))

            def make_account(self): ...
            def make_request(self): ...
            def tracking_numbers(self): ...  # when capabilities.tracking_pull

The mixin is deliberately not a TestCase: Frappe's runner loads every TestCase imported into
a test module, and the mixin on its own has nothing to test.
"""

import dataclasses
from collections.abc import Callable, Sequence

from ..adapter import BaseAdapter, Capabilities
from ..enums import Direction, ParcelStatus
from ..errors import CapabilityError, ShippingError
from ..model import AccountConfig, LabelResult, ParcelLabel, ShipmentRequest, TrackingEvent
from . import factories

# Capability flag → (method name, call with dummy arguments).
_GATED: dict[str, tuple[tuple[str, Callable], ...]] = {
	"reserve_tracking_numbers": (
		("reserve_tracking_numbers", lambda a, acc, req: a.reserve_tracking_numbers(acc, req, 1)),
	),
	"find_by_reference": (
		("find_by_reference", lambda a, acc, req: a.find_by_reference(acc, req.reference)),
	),
	"void": (("void", lambda a, acc, req: a.void(acc, "3SCONTRACT000001")),),
	"tracking_pull": (("fetch_tracking", lambda a, acc, req: a.fetch_tracking(acc, ["3SCONTRACT000001"])),),
	"tracking_push": (
		("verify_webhook", lambda a, acc, req: a.verify_webhook(acc, {}, b"{}")),
		("parse_webhook", lambda a, acc, req: a.parse_webhook(acc, b"{}")),
	),
}

_MIN_SECRET_LENGTH = 8


class AdapterContractTests:
	"""Mix into a `unittest.TestCase` together with the hooks below."""

	unsupported_country = "US"

	# --- Hooks for the adapter's test class

	def make_adapter(self) -> BaseAdapter:
		"""The adapter, with an HTTP client that returns fixture responses."""
		raise NotImplementedError

	def make_account(self) -> AccountConfig:
		"""An account with real-looking credential values (8+ characters each)."""
		raise NotImplementedError

	def make_request(self) -> ShipmentRequest:
		"""A request the adapter accepts; with several parcels if it supports multi_parcel."""
		raise NotImplementedError

	def tracking_numbers(self) -> Sequence[str]:
		"""Tracking numbers the fixtures answer `fetch_tracking` for (needed with tracking_pull)."""
		return ()

	def failing_calls(self, adapter: BaseAdapter, account: AccountConfig) -> list[Callable[[], object]]:
		"""Extra calls that raise a ShippingError (e.g. fixture 401/400), checked for leaked secrets."""
		return []

	# --- The contract

	def setUp(self):
		super().setUp()
		self.adapter = self.make_adapter()
		self.account = self.make_account()
		self.request = self.make_request()

	def test_contract_declares_code_and_capabilities(self):
		caps = self.adapter.capabilities
		self.assertIsInstance(self.adapter, BaseAdapter)
		self.assertTrue(self.adapter.code and isinstance(self.adapter.code, str))
		self.assertIsInstance(caps, Capabilities)
		self.assertTrue(caps.directions, "an adapter supports at least one direction")
		self.assertTrue(caps.label_formats, "an adapter supports at least one label format")
		self.assertEqual(self.account.carrier, self.adapter.code)

	def test_contract_valid_request_passes_validate(self):
		self.assertEqual(self.adapter.validate(self.account, self.request), [])

	def test_contract_capability_flags_match_behaviour(self):
		caps = self.adapter.capabilities
		for flag, methods in _GATED.items():
			for method, call in methods:
				with self.subTest(flag=flag, method=method):
					if getattr(caps, flag):
						self.assertIsNot(
							getattr(type(self.adapter), method),
							getattr(BaseAdapter, method),
							f"{flag} is on, but {method} is not implemented",
						)
					else:
						with self.assertRaises(CapabilityError):
							call(self.adapter, self.account, self.request)

	def test_contract_validate_rejects_unsupported_direction(self):
		for direction in set(Direction) - self.adapter.capabilities.directions:
			with self.subTest(direction=direction):
				request = dataclasses.replace(self.request, direction=direction)
				self.assertTrue(self.adapter.validate(self.account, request))

	def test_contract_validate_rejects_multi_parcel_without_capability(self):
		if self.adapter.capabilities.multi_parcel:
			self.skipTest("adapter supports multi_parcel")
		parcels = (factories.make_parcel(1), factories.make_parcel(2))
		request = dataclasses.replace(self.request, parcels=parcels, reserved_tracking_numbers=())
		self.assertTrue(self.adapter.validate(self.account, request))

	def test_contract_validate_rejects_unsupported_destination(self):
		receiver = dataclasses.replace(self.request.receiver, country=self.unsupported_country)
		request = dataclasses.replace(self.request, receiver=receiver)
		self.assertTrue(self.adapter.validate(self.account, request))

	def test_contract_create_labels_one_label_per_parcel(self):
		if type(self.adapter).create_labels is BaseAdapter.create_labels:
			with self.assertRaises(CapabilityError):
				self.adapter.create_labels(self.account, self.request)
			self.skipTest("adapter does not create labels")

		result = self.adapter.create_labels(self.account, self.request)
		self.assertIsInstance(result, LabelResult)
		self.assertEqual(
			[label.index for label in result.parcels], [parcel.index for parcel in self.request.parcels]
		)
		for label in result.parcels:
			with self.subTest(index=label.index):
				self.assertIsInstance(label, ParcelLabel)
				self.assertTrue(label.tracking_number and isinstance(label.tracking_number, str))
				self.assertIsInstance(label.label, bytes)
				self.assertTrue(label.label.startswith(b"%PDF"), "label must be non-empty PDF bytes")
				self.assertEqual(label.label_format, self.request.label_format)
		numbers = [label.tracking_number for label in result.parcels]
		self.assertEqual(len(numbers), len(set(numbers)), "tracking numbers must be unique")

	def test_contract_fetch_tracking_maps_statuses(self):
		if not self.adapter.capabilities.tracking_pull:
			self.skipTest("adapter has no tracking_pull")
		requested = list(self.tracking_numbers())
		self.assertTrue(requested, "tracking_numbers() must name the fixture parcels")

		events = self.adapter.fetch_tracking(self.account, requested)
		self.assertTrue(events, "the fixtures must produce tracking events")
		for event in events:
			with self.subTest(event=event.raw_code):
				self.assertIsInstance(event, TrackingEvent)
				self.assertIsInstance(event.status, ParcelStatus)
				self.assertTrue(event.raw_code, "the carrier's raw code is always kept")
				self.assertIsNotNone(event.occurred_at.utcoffset())
				self.assertIn(event.tracking_number, requested)

	def test_contract_no_credential_in_errors_or_repr(self):
		secrets = [value for value in self.account.credentials.values() if value]
		self.assertTrue(secrets, "make_account() must provide credentials")
		for secret in secrets:
			self.assertGreaterEqual(len(secret), _MIN_SECRET_LENGTH, "use real-looking credential values")

		texts = {"repr(account)": repr(self.account), "repr(adapter)": repr(self.adapter)}
		for i, call in enumerate(self._raising_calls()):
			with self.assertRaises(ShippingError) as caught:
				call()
			error = caught.exception
			texts[f"error {i} ({type(error).__name__})"] = f"{error}\n{error!r}\n{error.details!r}"

		for where, text in texts.items():
			for secret in secrets:
				self.assertNotIn(secret, text, f"a credential leaks into {where}")

	def _raising_calls(self) -> list[Callable[[], object]]:
		caps = self.adapter.capabilities
		calls = [
			(lambda call=call: call(self.adapter, self.account, self.request))
			for flag, methods in _GATED.items()
			if not getattr(caps, flag)
			for _method, call in methods
		]
		return calls + list(self.failing_calls(self.adapter, self.account))
