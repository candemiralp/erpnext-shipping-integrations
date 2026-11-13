import unittest

from shipping_integrations.shipping.core import errors
from shipping_integrations.shipping.core.enums import LabelStatus


class TestErrors(unittest.TestCase):
	def test_all_subclass_shipping_error(self):
		for cls in (
			errors.CarrierTransientError,
			errors.CarrierRateLimitError,
			errors.CarrierAuthError,
			errors.CarrierValidationError,
			errors.CarrierNotFoundError,
			errors.CarrierServerError,
			errors.ShippingValidationError,
			errors.CapabilityError,
			errors.InvalidTransition,
		):
			with self.subTest(cls=cls.__name__):
				self.assertTrue(issubclass(cls, errors.ShippingError))

	def test_short_str_and_details(self):
		error = errors.CarrierNotFoundError("Shipment not found", details={"status_code": 404})
		self.assertEqual(str(error), "Shipment not found")
		self.assertEqual(error.details, {"status_code": 404})
		self.assertEqual(str(errors.CarrierServerError()), "CarrierServerError")

	def test_transient_ambiguous(self):
		self.assertFalse(errors.CarrierTransientError("timeout").ambiguous)
		error = errors.CarrierTransientError("read timeout", ambiguous=True)
		self.assertTrue(error.ambiguous)
		self.assertEqual(error.details["ambiguous"], True)

	def test_rate_limit_retry_after(self):
		self.assertEqual(errors.CarrierRateLimitError("429", retry_after=30).retry_after, 30)

	def test_violations(self):
		for cls in (errors.ShippingValidationError, errors.CarrierValidationError):
			with self.subTest(cls=cls.__name__):
				error = cls(["Weight is required", "Postcode is invalid"], details={"doc": "SHIPMENT-1"})
				self.assertEqual(error.violations, ("Weight is required", "Postcode is invalid"))
				self.assertEqual(str(error), "Weight is required; Postcode is invalid")
				self.assertEqual(error.details["violations"], list(error.violations))
				self.assertEqual(error.details["doc"], "SHIPMENT-1")
				with self.assertRaises(ValueError):
					cls([])

	def test_invalid_transition(self):
		error = errors.InvalidTransition(LabelStatus.LABELLED, LabelStatus.REQUESTED)
		self.assertEqual(str(error), "LabelStatus LABELLED → REQUESTED is not allowed")
		self.assertEqual(error.details, {"kind": "LabelStatus", "from": "LABELLED", "to": "REQUESTED"})
