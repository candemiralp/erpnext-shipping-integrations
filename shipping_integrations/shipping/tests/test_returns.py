"""Return shipments (story 12) on the test site, with scripted adapters instead of a carrier."""

import dataclasses
import json
from datetime import date
from io import BytesIO
from unittest.mock import patch

import frappe
from pypdf import PdfWriter

from shipping_integrations.shipping.core.enums import Direction, LabelStatus, ServiceLevel
from shipping_integrations.shipping.core.errors import CapabilityError, CarrierValidationError
from shipping_integrations.shipping.services import events, labels, returns
from shipping_integrations.shipping.tests.test_labels import (
	LABEL_CARRIERS,
	NO_SHIPPING_ROLE,
	SCRIPT,
	SHIPPING_USER,
	LabelAdapter,
	LabelTestCase,
	full,
)
from shipping_integrations.shipping.tests.utils import (
	COMPANY,
	carrier_hooks,
	company_address,
	customer_address,
	ensure_customer,
	make_account,
)

MODULE = "shipping_integrations.shipping.tests.test_returns"
S = LabelStatus


def _code_pdf() -> bytes:
	"""A 100 x 50 mm page, like PostNL's PrintcodeLabel (and unlike the label, which Frappe would dedupe)."""
	writer = PdfWriter()
	writer.add_blank_page(width=283, height=142)
	buffer = BytesIO()
	writer.write(buffer)
	return buffer.getvalue()


NO_PRODUCT = (
	"No return product for DE on this account. Ask the customer to ship it and register their tracking number"
)


class ReturnAdapter(LabelAdapter):
	"""Outbound to NL/BE/DE like the fake; returns only from NL and BE (like PostNL)."""

	code = "fake_return_labels"
	capabilities = dataclasses.replace(
		LabelAdapter.capabilities,
		directions=frozenset({Direction.OUTBOUND, Direction.RETURN}),
		return_in_box=True,
	)

	def available_services(self, account, *, origin, destination, direction):
		if direction == Direction.RETURN:
			return frozenset({ServiceLevel.STANDARD}) if origin in {"NL", "BE"} else frozenset()
		return super().available_services(
			account, origin=origin, destination=destination, direction=direction
		)


CARRIERS = {**LABEL_CARRIERS, "fake_return_labels": [f"{MODULE}.ReturnAdapter"]}


class ReturnTestCase(LabelTestCase):
	def setUp(self):
		super().setUp()
		hooks = carrier_hooks(CARRIERS)
		hooks.start()
		self.addCleanup(hooks.stop)
		for patcher in (patch.object(returns, "_commit"),):
			patcher.start()
			self.addCleanup(patcher.stop)
		self.accounts["fake_return_labels"] = make_account(
			"_Test fake_return_labels Account", carrier="fake_return_labels"
		).name
		self.de = customer_address("_Test DE", "Hauptstraße 5", "10115", "Berlin", "Germany")

	def labelled(self, carrier="fake_return_labels", **overrides) -> str:
		name = self.submitted(carrier, **overrides)
		labels.process_labels(name)
		self.assert_status(name, S.LABELLED)
		self.enqueue.reset_mock()
		self.emit.reset_mock()
		SCRIPT.requests.clear()
		return name

	def in_the_box(self, carrier="fake_return_labels"):
		frappe.db.set_value("Carrier Account", self.accounts[carrier], "return_mode_default", "In the box")


class TestCreateReturn(ReturnTestCase):
	def test_from_a_labelled_shipment(self):
		original = self.labelled(
			parcels=[{"weight": 2.5, "count": 1, "length": 30}, {"weight": 1, "count": 1}]
		)
		name = returns.create_return(original, reason="Wrong size")

		doc = self.get(name)
		self.assertEqual(doc.docstatus, 1)
		self.assertEqual(
			(doc.si_is_return, doc.si_return_against, doc.si_return_mode, doc.si_label_status),
			(1, original, "On request", "NOT_REQUESTED"),
		)
		self.assertEqual(
			(doc.pickup_from_type, doc.pickup_customer, doc.pickup_address_name, doc.pickup_contact_name),
			("Customer", ensure_customer(), self.nl, self.contact),
		)
		self.assertEqual(
			(doc.delivery_to_type, doc.delivery_company, doc.delivery_address_name),
			("Company", COMPANY, company_address()),
		)
		self.assertEqual(
			(doc.si_carrier_account, doc.si_service_level), (self.accounts["fake_return_labels"], "STANDARD")
		)
		# One parcel with the original's first parcel weight.
		self.assertEqual([(row.weight, row.count, row.length) for row in doc.shipment_parcel], [(2.5, 1, 30)])
		self.assertEqual(self.enqueued(), [(labels.process_labels, name)])
		self.assertIn("Wrong size", self.comments(original))
		self.assertIn(original, self.comments(name))

	def test_label_swaps_the_roles_and_emits_return_label_created(self):
		original = self.labelled()
		name = returns.create_return(original)
		labels.process_labels(name)

		self.assert_status(name, S.LABELLED)
		request = SCRIPT.requests[-1]
		self.assertEqual(request.direction, Direction.RETURN)
		self.assertEqual((request.sender.street, request.receiver.company), ("Kerkstraat", COMPANY))
		(parcel,) = self.parcels(name)
		self.assertEqual(parcel.is_return, 1)
		self.emit.assert_called_once_with("return_label_created", name, parcel.name)

	def test_return_code_label_and_expiry_are_stored(self):
		original = self.labelled()
		name = returns.create_return(original)

		def with_code(request):
			result = full(request)
			label = dataclasses.replace(
				result.parcels[0],
				return_code="3SCODE01",
				return_code_label=_code_pdf(),
				expires_on=date(2026, 12, 20),
			)
			return dataclasses.replace(result, parcels=(label,))

		SCRIPT.create = [with_code]
		labels.process_labels(name)

		(parcel,) = self.parcels(name)
		self.assertEqual((parcel.return_code, str(parcel.return_expires_on)), ("3SCODE01", "2026-12-20"))
		file = frappe.get_doc("File", {"file_url": parcel.return_code_file})
		self.assertEqual(
			(file.is_private, file.attached_to_name, file.attached_to_field),
			(1, parcel.name, "return_code_file"),
		)
		self.assertTrue(parcel.label_file and parcel.label_file != parcel.return_code_file)

	def test_return_events_carry_the_originals_delivery_notes(self):
		original = self.labelled()
		frappe.get_doc(
			{
				"doctype": "Shipment Delivery Note",
				"parent": original,
				"parenttype": "Shipment",
				"parentfield": "shipment_delivery_note",
				"idx": 1,
				"delivery_note": "_Test DN 0001",
			}
		).db_insert()
		name = returns.create_return(original)
		labels.process_labels(name)
		(parcel,) = self.parcels(name)

		with patch("frappe.enqueue"):
			event = events.emit("return_label_created", name, parcel.name)
		payload = json.loads(frappe.db.get_value("Shipping Event", event, "payload"))
		self.assertEqual((payload["is_return"], payload["return_against"]), (True, original))
		self.assertEqual(payload["references"]["delivery_notes"], ["_Test DN 0001"])

	def test_parcels_can_be_given(self):
		original = self.labelled()
		name = returns.create_return(original, parcels=[{"weight": 4, "count": 1}])
		self.assertEqual([(row.weight, row.count) for row in self.get(name).shipment_parcel], [(4, 1)])

	def test_idempotent_while_a_return_is_open(self):
		original = self.labelled()
		first = returns.create_return(original)
		self.enqueue.reset_mock()
		self.assertEqual(returns.create_return(original), first)
		# Not labelled yet: asking again re-requests its label (what Retry return label relies on).
		self.assertEqual(self.enqueued(), [(labels.process_labels, first)])

		labels.process_labels(first)
		self.enqueue.reset_mock()
		self.assertEqual(returns.create_return(original), first)
		self.assertEqual(self.enqueued(), [])

	def test_a_voided_return_allows_a_new_one(self):
		original = self.labelled()
		first = returns.create_return(original)
		frappe.db.set_value("Shipment", first, "si_label_status", S.VOIDED.value)
		second = returns.create_return(original)
		self.assertNotEqual(second, first)

	def test_refused_from_a_return_or_an_unlabelled_shipment(self):
		original = self.labelled()
		ret = returns.create_return(original)
		with self.assertRaisesRegex(frappe.ValidationError, "is a return itself"):
			returns.create_return(ret)

		unlabelled = self.submitted("fake_return_labels")
		with self.assertRaisesRegex(frappe.ValidationError, "a return needs a labelled Shipment"):
			returns.create_return(unlabelled)

		draft = self.shipment(si_carrier_account=self.accounts["fake_return_labels"])
		draft.name = None
		draft.insert(ignore_permissions=True)
		with self.assertRaisesRegex(frappe.ValidationError, "must be submitted"):
			returns.create_return(draft.name)

	def test_needs_write_permission_on_the_original(self):
		original = self.labelled()
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			returns.create_return(original)
		frappe.set_user(SHIPPING_USER)
		self.assertTrue(returns.create_return(original))

	def test_unsupported_origin_is_the_exact_capability_error(self):
		original = self.labelled(delivery_address_name=self.de)
		with self.assertRaises(CapabilityError) as caught:
			returns.create_return(original)
		self.assertEqual(caught.exception.message, NO_PRODUCT)
		self.assertFalse(frappe.db.exists("Shipment", {"si_return_against": original}))

		result = returns.create_return_from_desk(original)
		self.assertEqual(result, {"ok": False, "no_product": True, "message": NO_PRODUCT})

	def test_carrier_without_returns(self):
		original = self.labelled("fake_labels")
		with self.assertRaisesRegex(CapabilityError, "No return product for NL"):
			returns.create_return(original)


class TestCustomerReturn(ReturnTestCase):
	def test_external_tracking_fallback(self):
		original = self.labelled(delivery_address_name=self.de)
		name = returns.register_customer_return(
			original, carrier_code="dhl", tracking_numbers=["JJD000123"], reason="Broken"
		)

		doc = self.get(name)
		self.assertEqual(
			(doc.docstatus, doc.si_is_return, doc.si_return_against, doc.si_carrier_account),
			(1, 1, original, None),
		)
		self.assertEqual((doc.pickup_address_name, doc.delivery_address_name), (self.de, company_address()))
		self.assert_status(name, S.LABELLED)
		(parcel,) = self.parcels(name)
		self.assertEqual((parcel.tracking_number, parcel.carrier, parcel.is_return), ("JJD000123", "dhl", 1))
		self.emit.assert_called_once_with("return_label_created", name, parcel.name)
		self.assertEqual(SCRIPT.requests, [])  # no carrier label

		# Idempotent; and the open return counts for create_return too.
		again = returns.register_customer_return(original, carrier_code="dhl", tracking_numbers=["JJD000123"])
		self.assertEqual(again, name)
		self.assertEqual(returns.create_return(original), name)

	def test_refused_when_a_carrier_return_is_open(self):
		original = self.labelled()
		ret = returns.create_return(original)
		with self.assertRaisesRegex(frappe.ValidationError, f"already has return {ret}"):
			returns.register_customer_return(original, carrier_code="dhl", tracking_numbers=["JJD1"])


class TestInTheBox(ReturnTestCase):
	def test_follow_up_job_after_the_outbound_label(self):
		self.in_the_box()
		original = self.submitted("fake_return_labels")
		labels.process_labels(original)

		self.assert_status(original, S.LABELLED)
		self.assertIn((returns.create_in_the_box_return, original), self.enqueued())
		job = next(c for c in self.enqueue.call_args_list if c.args[0] == returns.create_in_the_box_return)
		self.assertEqual(
			(job.kwargs["job_id"], job.kwargs["deduplicate"], job.kwargs["enqueue_after_commit"]),
			(f"si_return::{original}", True, True),
		)

		returns.create_in_the_box_return(original)
		ret = frappe.db.get_value("Shipment", {"si_return_against": original})
		self.assertEqual(self.get(ret).si_return_mode, "In the box")
		self.assertIn("in the box", self.comments(original))

	def test_only_with_the_account_setting(self):
		original = self.submitted("fake_return_labels")
		labels.process_labels(original)
		self.assertNotIn(returns.create_in_the_box_return, [c.args[0] for c in self.enqueue.call_args_list])

	def test_not_for_returns_or_unsupported_destinations(self):
		self.in_the_box()
		original = self.labelled(delivery_address_name=self.de)
		self.assertIn("No in-the-box return label", self.comments(original))
		self.assertIn(NO_PRODUCT, self.comments(original))

		self.in_the_box("fake_labels")  # a carrier without return_in_box
		other = self.submitted("fake_labels")
		labels.process_labels(other)
		self.assertIn("has no in-the-box returns", self.comments(other))
		self.assertNotIn(returns.create_in_the_box_return, [c.args[0] for c in self.enqueue.call_args_list])

		nl = self.labelled()
		ret = returns.create_return(nl, mode="In the box")
		self.enqueue.reset_mock()
		labels.process_labels(ret)  # a return's own label queues nothing
		self.assertNotIn(returns.create_in_the_box_return, [c.args[0] for c in self.enqueue.call_args_list])

	def test_failure_is_isolated_from_the_outbound_label(self):
		self.in_the_box()
		original = self.labelled()
		with patch.object(returns, "_new_return", side_effect=ValueError("address gone")):
			returns.create_in_the_box_return(original)

		self.assert_status(original, S.LABELLED)
		self.assertFalse(frappe.db.exists("Shipment", {"si_return_against": original}))
		self.assertIn("could not be created: address gone", self.comments(original))
		self.assertTrue(
			frappe.db.exists(
				"Shipping Log",
				{"operation": "return_in_the_box", "reference_name": original, "outcome": "Failure"},
			)
		)
		self.assertTrue(returns.get_return_state(original)["retry"])

	def test_retry_return_label(self):
		self.in_the_box()
		original = self.labelled()
		frappe.set_user(SHIPPING_USER)
		name = returns.retry_return_label(original)
		self.assertEqual(self.get(name).si_return_mode, "In the box")
		self.assertIn((labels.process_labels, name), self.enqueued())

		frappe.set_user("Administrator")
		labels.process_labels(name)
		self.assertFalse(returns.get_return_state(original)["retry"])

	def test_return_label_failure_is_commented_on_the_original(self):
		self.in_the_box()
		original = self.labelled()
		returns.create_in_the_box_return(original)
		ret = frappe.db.get_value("Shipment", {"si_return_against": original})
		SCRIPT.create = [CarrierValidationError(["Sender mobile number is missing"])]
		labels.process_labels(ret)

		self.assert_status(ret, S.FAILED)
		self.assert_status(original, S.LABELLED)
		self.assertIn(f"In-the-box return {ret}", self.comments(original))
		self.assertTrue(returns.get_return_state(original)["retry"])

		# Retry asks for the failed return's label again instead of making a second return.
		self.enqueue.reset_mock()
		self.assertEqual(returns.retry_return_label(original), ret)
		self.assertEqual(self.enqueued(), [(labels.process_labels, ret)])


class TestReturnState(ReturnTestCase):
	def test_state_for_the_form(self):
		original = self.labelled()
		self.assertEqual(returns.get_return_state(original), {"mode": "None", "returns": [], "retry": False})
		ret = returns.create_return(original)
		state = returns.get_return_state(original)
		self.assertEqual(
			[(row.name, row.si_label_status, row.si_return_mode) for row in state["returns"]],
			[(ret, "NOT_REQUESTED", "On request")],
		)

	def test_desk_action_needs_a_shipping_role(self):
		original = self.labelled()
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			returns.create_return_from_desk(original)
		frappe.set_user(SHIPPING_USER)
		result = returns.create_return_from_desk(original, parcels='[{"weight": 2, "count": 1}]', reason="x")
		self.assertTrue(result["ok"])
		self.assertEqual(self.get(result["shipment"]).shipment_parcel[0].weight, 2)
