"""Void and reprint (story 08) on the test site, with a scripted adapter instead of a carrier."""

import dataclasses
from unittest.mock import call, patch

import frappe

from shipping_integrations.shipping.core.errors import CarrierNotFoundError, CarrierServerError
from shipping_integrations.shipping.services import labels, print_runs, voiding
from shipping_integrations.shipping.tests.test_labels import (
	LABEL_CARRIERS,
	NO_SHIPPING_ROLE,
	SCRIPT,
	SHIPPING_MANAGER,
	SHIPPING_USER,
	LabelAdapter,
	LabelTestCase,
	S,
	tracking_number,
)
from shipping_integrations.shipping.tests.utils import carrier_hooks, make_account

MODULE = "shipping_integrations.shipping.tests.test_voiding"


class Voids:
	"""What the voiding adapter answers (one outcome per call: None or an exception) and was asked."""

	def reset(self):
		self.outcomes = []
		self.calls = []


VOIDS = Voids()


class VoidingAdapter(LabelAdapter):
	code = "fake_voiding"
	capabilities = dataclasses.replace(LabelAdapter.capabilities, void=True)

	def void(self, account, tracking_number):
		VOIDS.calls.append(tracking_number)
		outcome = VOIDS.outcomes.pop(0) if VOIDS.outcomes else None
		if isinstance(outcome, BaseException):
			raise outcome


VOID_CARRIERS = {**LABEL_CARRIERS, "fake_voiding": [f"{MODULE}.VoidingAdapter"]}
TWO_PARCELS = [{"weight": 1, "count": 2}]


class VoidTestCase(LabelTestCase):
	def setUp(self):
		super().setUp()
		for patcher in (carrier_hooks(VOID_CARRIERS), patch.object(voiding, "emit")):
			mock = patcher.start()
			self.addCleanup(patcher.stop)
		self.void_emit = mock
		self.accounts["fake_voiding"] = make_account(
			"_Test fake_voiding Account", carrier="fake_voiding"
		).name
		VOIDS.reset()

	def labelled(self, carrier="fake_voiding", **overrides) -> str:
		name = self.submitted(carrier, **overrides)
		labels.process_labels(name)
		self.assert_status(name, S.LABELLED)
		return name

	def log_outcomes(self, parcel, operation="label_void") -> list[str]:
		return frappe.get_all(
			"Shipping Log",
			filters={"operation": operation, "reference_name": parcel},
			pluck="outcome",
			order_by="creation asc",
		)

	def parcel_comments(self, parcel) -> str:
		return "\n".join(
			frappe.get_all(
				"Comment",
				filters={"reference_doctype": "Shipping Parcel", "reference_name": parcel},
				pluck="content",
			)
		)


class TestVoid(VoidTestCase):
	def test_void_at_the_carrier(self):
		name = self.labelled(parcels=TWO_PARCELS)

		result = voiding.void_labels(name, "Printed by mistake")

		numbers = [tracking_number(name, 1), tracking_number(name, 2)]
		self.assertEqual(VOIDS.calls, numbers)
		self.assertEqual(
			(result["status"], result["voided"], result["local"], result["failed"]),
			("VOIDED", numbers, [], []),
		)
		doc = self.get(name)
		self.assertEqual(
			(doc.si_label_status, doc.si_status, doc.status), ("VOIDED", "CANCELLED", "Submitted")
		)
		self.assertEqual(doc.awb_number, numbers[0])  # kept for the audit
		for parcel in self.parcels(name):
			self.assertEqual(
				(parcel.voided, parcel.status, parcel.tracking_number in numbers), (1, "CANCELLED", True)
			)
			self.assertEqual(self.log_outcomes(parcel.name), ["Success"])
			self.assertIn("Printed by mistake", self.parcel_comments(parcel.name))
		self.assertIn("Printed by mistake", self.comments(name))
		self.assertIn(frappe.session.user, self.comments(name))
		self.assertEqual(
			self.void_emit.call_args_list,
			[
				call("label_voided", name, parcel.name, extra={"reason": "Printed by mistake"})
				for parcel in self.parcels(name)
			],
		)

	def test_not_found_at_the_carrier_counts_as_voided(self):
		name = self.labelled()
		VOIDS.outcomes = [CarrierNotFoundError("404")]

		voiding.void_labels(name, "Gone already")

		self.assert_status(name, S.VOIDED)
		self.assertEqual(self.parcels(name)[0].voided, 1)

	def test_carrier_error_never_voids(self):
		name = self.labelled()
		VOIDS.outcomes = [CarrierServerError("500 at the carrier")]

		result = voiding.void_labels(name, "Wrong address")

		self.assert_status(name, S.LABELLED)
		(parcel,) = self.parcels(name)
		self.assertEqual((parcel.voided, parcel.status), (0, "CREATED"))
		self.assertEqual(result["failed"][0]["error"], "500 at the carrier")
		self.assertEqual(self.log_outcomes(parcel.name), ["Failure"])
		self.assertIn("Voiding failed", self.comments(name))
		self.assertIn(parcel.tracking_number, self.comments(name))
		self.void_emit.assert_not_called()

	def test_partial_failure_then_retry_is_idempotent(self):
		name = self.labelled(parcels=TWO_PARCELS)
		first, second = tracking_number(name, 1), tracking_number(name, 2)
		VOIDS.outcomes = [None, CarrierServerError("timeout")]

		result = voiding.void_labels(name, "Cancelled order")

		self.assertEqual(
			(result["voided"], [row["tracking_number"] for row in result["failed"]]), ([first], [second])
		)
		self.assert_status(name, S.LABELLED)
		self.assertEqual([p.voided for p in self.parcels(name)], [1, 0])
		self.void_emit.assert_not_called()  # the Shipment isn't voided yet

		VOIDS.calls = []
		voiding.void_labels(name, "Cancelled order")

		self.assertEqual(VOIDS.calls, [second])  # the voided parcel is skipped
		self.assert_status(name, S.VOIDED)
		self.assertEqual([p.voided for p in self.parcels(name)], [1, 1])
		self.assertEqual(  # one event per parcel, also for the one voided by the first call
			[c.args for c in self.void_emit.call_args_list],
			[("label_voided", name, parcel.name) for parcel in self.parcels(name)],
		)

	def test_local_void_when_the_carrier_cannot_void(self):
		name = self.labelled("fake_labels")

		result = voiding.void_labels(name, "Duplicate order")

		self.assertEqual((result["local"], result["voided"]), ([tracking_number(name, 1)], []))
		self.assert_status(name, S.VOIDED)
		(parcel,) = self.parcels(name)
		self.assertEqual((parcel.voided, parcel.status), (1, "CANCELLED"))
		self.assertIn("Destroy the printed labels", self.comments(name))
		self.assertIn("destroy the printed label", self.parcel_comments(parcel.name))
		self.assertEqual(self.log_outcomes(parcel.name), ["Success"])

	def test_allowed_per_parcel_status(self):
		for status, allowed in (
			("CREATED", True),
			("PRE_ANNOUNCED", True),
			("HANDED_OVER", False),
			("IN_TRANSIT", False),
			("DELIVERED", False),
		):
			with self.subTest(status=status):
				name = self.labelled()
				(parcel,) = self.parcels(name)
				frappe.db.set_value("Shipping Parcel", parcel.name, "status", status)
				if allowed:
					voiding.void_labels(name, "Not needed")
					self.assert_status(name, S.VOIDED)
				else:
					with self.assertRaisesRegex(
						frappe.ValidationError, "already with the carrier; create a return instead"
					):
						voiding.void_labels(name, "Not needed")
					self.assert_status(name, S.LABELLED)
		self.assertEqual(len(VOIDS.calls), 2)

	def test_refused_outside_labelled_and_without_reason(self):
		not_requested = self.submitted("fake_voiding")
		with self.assertRaisesRegex(frappe.ValidationError, "LABELLED"):
			voiding.void_labels(not_requested, "Not needed")
		name = self.labelled()
		with self.assertRaisesRegex(frappe.ValidationError, "reason"):
			voiding.void_labels(name, "  ")
		voiding.void_labels(name, "Not needed")
		with self.assertRaisesRegex(frappe.ValidationError, "VOIDED"):
			voiding.void_labels(name, "Again")
		self.assertEqual(len(VOIDS.calls), 1)

	def test_request_labels_refused_on_voided(self):
		name = self.labelled()
		voiding.void_labels(name, "Not needed")

		labels.request_labels(name)

		self.assertIn("Duplicate for new label", frappe.get_message_log()[-1]["message"])
		self.assertEqual(self.enqueue.call_count, 0)

	def test_permissions(self):
		name = self.labelled()
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			voiding.void(name, "Not needed")
		frappe.set_user(SHIPPING_USER)
		voiding.void(name, "Not needed")
		self.assert_status(name, S.VOIDED)


class TestPrintRuns(VoidTestCase):
	def test_voided_parcel_leaves_open_runs(self):
		name = self.labelled(parcels=TWO_PARCELS)
		first, second = (p.name for p in self.parcels(name))
		other = self.labelled()
		(kept,) = (p.name for p in self.parcels(other))
		ready = print_runs.create_run([first, kept])
		self.assertTrue(print_runs.build(ready.name)["ok"])
		draft = print_runs.create_run([second])

		voiding.void_labels(name, "Not needed")

		ready.reload()
		self.assertEqual(([item.parcel for item in ready.parcels], ready.status), ([kept], "Draft"))
		self.assertEqual(frappe.get_doc("Shipping Print Run", draft.name).parcels, [])
		self.assertEqual(print_runs.in_open_runs([first, second]), {})
		self.assertNotIn(first, print_runs.unprinted_parcels(ready.company))

	def test_build_refuses_a_voided_parcel(self):
		name = self.labelled()
		(parcel,) = self.parcels(name)
		run = print_runs.create_run([parcel.name])
		frappe.db.set_value("Shipping Parcel", parcel.name, "voided", 1)

		result = print_runs.build(run.name)

		self.assertFalse(result["ok"])
		self.assertIn("voided", result["message"])

	def test_reprint_needs_the_reprint_tick(self):
		name = self.labelled()
		(parcel,) = self.parcels(name)
		self.assertTrue(print_runs.print_parcels([parcel.name])["ok"])
		print_runs.mark_printed(print_runs.in_open_runs([parcel.name])[parcel.name])

		with self.assertRaisesRegex(frappe.ValidationError, "tick Reprint"):
			print_runs.create_run([parcel.name])
		result = print_runs.print_parcels([parcel.name], reprint=True)

		run = frappe.get_doc("Shipping Print Run", result["run"])
		self.assertEqual((run.reprint, run.parcels[0].reprint), (1, 1))
		print_runs.mark_printed(run.name)
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "print_count"), 2)
		self.assertIn(f"Reprinted in print run {run.name}", self.parcel_comments(parcel.name))

	def test_unprinted_parcel_is_not_a_reprint(self):
		name = self.labelled()
		(parcel,) = self.parcels(name)
		run = print_runs.create_run([parcel.name], reprint=True)
		self.assertEqual(run.parcels[0].reprint, 0)


class TestDuplicate(VoidTestCase):
	def test_duplicate_for_new_label(self):
		name = self.labelled(parcels=[{"weight": 2, "count": 1, "length": 30, "width": 20, "height": 10}])
		voiding.void_labels(name, "Wrong box")
		frappe.set_user(SHIPPING_USER)

		new = voiding.duplicate(name)

		old, copy = self.get(name), self.get(new)
		self.assertEqual(old.docstatus, 2)
		self.assertEqual(old.si_label_status, "VOIDED")
		self.assertEqual(copy.docstatus, 0)
		self.assertEqual(copy.si_label_status, "NOT_REQUESTED")
		for fieldname in (
			"si_status",
			"si_reference",
			"awb_number",
			"tracking_url",
			"shipment_id",
			"carrier",
		):
			self.assertFalse(copy.get(fieldname), fieldname)
		self.assertEqual(
			(copy.si_carrier_account, copy.delivery_address_name, copy.delivery_contact_name),
			(old.si_carrier_account, old.delivery_address_name, old.delivery_contact_name),
		)
		self.assertEqual(
			[(row.weight, row.count, row.length) for row in copy.shipment_parcel],
			[(row.weight, row.count, row.length) for row in old.shipment_parcel],
		)
		self.assertIn(new, self.comments(name))
		self.assertIn(name, self.comments(new))

		frappe.set_user("Administrator")
		copy.submit()
		labels.process_labels(new)
		(parcel,) = self.parcels(new)
		self.assertEqual(parcel.tracking_number, tracking_number(new, 1))
		self.assertNotEqual(parcel.tracking_number, tracking_number(name, 1))

	def test_refused_unless_voided(self):
		name = self.labelled()
		with self.assertRaisesRegex(frappe.ValidationError, "voided"):
			voiding.duplicate_for_new_label(name)
		self.assertEqual(self.get(name).docstatus, 1)


class TestCancelGuard(VoidTestCase):
	def test_labelled_shipment_cannot_be_cancelled(self):
		name = self.labelled()
		with self.assertRaisesRegex(frappe.ValidationError, "Void the labels first"):
			self.get(name).cancel()

		voiding.void_labels(name, "Not needed")
		self.get(name).cancel()
		self.assertEqual(self.get(name).docstatus, 2)

	def test_unknown_label_cannot_be_cancelled(self):
		name = self.submitted("fake_voiding")
		self.get(name).db_set("si_label_status", S.UNKNOWN.value)
		with self.assertRaisesRegex(frappe.ValidationError, "Void the labels first"):
			self.get(name).cancel()

	def test_shipment_without_label_can_be_cancelled(self):
		name = self.submitted("fake_voiding")
		self.get(name).cancel()
		self.assertEqual(self.get(name).docstatus, 2)


class TestReprint(VoidTestCase):
	def test_reprint_counts_and_comments(self):
		name = self.labelled()
		(parcel,) = self.parcels(name)
		frappe.db.set_value(
			"Shipping Parcel", parcel.name, {"printed_at": frappe.utils.now_datetime(), "print_count": 1}
		)
		frappe.set_user(SHIPPING_USER)

		result = voiding.reprint(parcel.name)

		self.assertEqual(result, {"ok": True, "file_url": parcel.label_file})
		row = frappe.db.get_value(
			"Shipping Parcel", parcel.name, ["print_count", "printed_by", "tracking_number"], as_dict=True
		)
		self.assertEqual((row.print_count, row.printed_by), (2, SHIPPING_USER))
		self.assertEqual(row.tracking_number, parcel.tracking_number)  # never a new barcode
		self.assertEqual(len(SCRIPT.requests), 1)  # the carrier was asked once, for the original label
		self.assertIn(f"Reprinted by {SHIPPING_USER}", self.parcel_comments(parcel.name))

	def test_voided_parcel_is_refused(self):
		name = self.labelled()
		voiding.void_labels(name, "Not needed")
		(parcel,) = self.parcels(name)
		with self.assertRaisesRegex(frappe.ValidationError, "voided"):
			voiding.reprint_label(parcel.name)
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "print_count"), 0)

	def test_missing_file_is_an_error_and_notifies_the_manager(self):
		name = self.labelled()
		(parcel,) = self.parcels(name)
		frappe.db.set_value("Shipping Parcel", parcel.name, "label_file", "/private/files/label-gone.pdf")

		result = voiding.reprint_label(parcel.name)

		self.assertFalse(result["ok"])
		self.assertIn("is missing", result["message"])
		self.assertEqual(self.log_outcomes(parcel.name, "label_reprint"), ["Failure"])
		self.assertEqual(self.notifications(parcel.name), 1)
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "print_count"), 0)

	def test_needs_read_permission(self):
		name = self.labelled()
		(parcel,) = self.parcels(name)
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			voiding.reprint(parcel.name)
		frappe.set_user(SHIPPING_MANAGER)
		self.assertTrue(voiding.reprint(parcel.name)["ok"])
