"""Label workflow (story 05) on the test site, with scripted adapters instead of a carrier."""

import dataclasses
from io import BytesIO
from unittest.mock import call, patch

import frappe
from frappe.utils import add_to_date, get_datetime, now_datetime
from pypdf import PdfWriter

from shipping_integrations.shipping.core.enums import LabelStatus
from shipping_integrations.shipping.core.errors import (
	CarrierAuthError,
	CarrierRateLimitError,
	CarrierServerError,
	CarrierTransientError,
	CarrierValidationError,
)
from shipping_integrations.shipping.core.model import LabelResult, ParcelLabel
from shipping_integrations.shipping.services import labels
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter
from shipping_integrations.shipping.tests.test_requests import CARRIERS, RequestTestCase
from shipping_integrations.shipping.tests.utils import (
	carrier_hooks,
	ensure_customer,
	ensure_outgoing_email_account,
	make_account,
	make_user,
	set_settings,
)

MODULE = "shipping_integrations.shipping.tests.test_labels"


def _blank_pdf() -> bytes:
	"""A real one-page A6 PDF: Frappe parses PDFs it stores (to reject JavaScript)."""
	writer = PdfWriter()
	writer.add_blank_page(width=298, height=420)
	buffer = BytesIO()
	writer.write(buffer)
	return buffer.getvalue()


PDF = _blank_pdf()

S = LabelStatus
SHIPPING_USER = "si-label-user@example.com"
SHIPPING_MANAGER = "si-label-manager@example.com"
NO_SHIPPING_ROLE = "si-label-stock@example.com"


class Script:
	"""What the scripted adapters answer, and what they were asked."""

	def reset(self):
		self.create = []  # one outcome per create_labels call: an exception or fn(request) → LabelResult
		self.found = None  # find_by_reference: None, an exception or fn(reference) → LabelResult
		self.requests = []
		self.lookups = 0
		self.reservations = 0


SCRIPT = Script()


def tracking_number(reference: str, index: int) -> str:
	return f"3S{reference.replace('-', '')}{index:02d}"


def full(request) -> LabelResult:
	numbers = request.reserved_tracking_numbers or tuple(
		tracking_number(request.reference, parcel.index) for parcel in request.parcels
	)
	return LabelResult(
		carrier_shipment_id=f"CS-{request.reference}",
		parcels=tuple(
			ParcelLabel(
				index=parcel.index,
				tracking_number=number,
				label=PDF,
				label_format=request.label_format,
				carrier_label_id=f"L{parcel.index}",
				tracking_url=None,
			)
			for parcel, number in zip(request.parcels, numbers, strict=True)
		),
		raw_reference=request.reference,
	)


def partial(request) -> LabelResult:
	result = full(request)
	return dataclasses.replace(result, parcels=result.parcels[:1])


class LabelAdapter(FakeAdapter):
	code = "fake_labels"
	title = "Fake Labels"

	def create_labels(self, account, request):
		SCRIPT.requests.append(request)
		outcome = SCRIPT.create.pop(0) if SCRIPT.create else full
		if isinstance(outcome, BaseException):
			raise outcome
		return outcome(request)

	def find_by_reference(self, account, reference):
		SCRIPT.lookups += 1
		if isinstance(SCRIPT.found, BaseException):
			raise SCRIPT.found
		return SCRIPT.found(reference) if SCRIPT.found else None

	def tracking_url(self, account, tracking_number, postal_code, country):
		return f"https://track.example.com/{tracking_number}/{postal_code}/{country}"


class ReservingAdapter(LabelAdapter):
	code = "fake_reserving"
	capabilities = dataclasses.replace(
		FakeAdapter.capabilities, reserve_tracking_numbers=True, find_by_reference=False
	)

	def reserve_tracking_numbers(self, account, request, count):
		SCRIPT.reservations += 1
		return tuple(
			f"3SRES{SCRIPT.reservations}{request.reference[-5:]}{i:02d}" for i in range(1, count + 1)
		)


class BlindAdapter(LabelAdapter):
	"""Neither looks shipments up nor reserves numbers: an UNKNOWN needs a person."""

	code = "fake_blind"
	capabilities = dataclasses.replace(FakeAdapter.capabilities, find_by_reference=False)


LABEL_CARRIERS = {
	**CARRIERS,
	"fake_labels": [f"{MODULE}.LabelAdapter"],
	"fake_reserving": [f"{MODULE}.ReservingAdapter"],
	"fake_blind": [f"{MODULE}.BlindAdapter"],
	"external": ["shipping_integrations.shipping.carriers.external.adapter.ExternalAdapter"],
}


class LabelTestCase(RequestTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(SHIPPING_USER, "Shipping User")
		make_user(SHIPPING_MANAGER, "Shipping Manager")
		make_user(NO_SHIPPING_ROLE, "Stock User")

	def setUp(self):
		# Each test starts from the same data: the sweep sees every Shipment on the site.
		frappe.db.savepoint("si_label_test")
		self.addCleanup(frappe.db.rollback, save_point="si_label_test")
		super().setUp()
		for patcher in (
			carrier_hooks(LABEL_CARRIERS),
			patch.object(labels, "_commit"),  # keep the test transaction; the code commits in jobs
			patch("frappe.enqueue"),
			patch.object(labels, "emit"),
		):
			mock = patcher.start()
			self.addCleanup(patcher.stop)
		self.emit = mock
		self.enqueue = frappe.enqueue
		self.addCleanup(frappe.set_user, "Administrator")
		SCRIPT.reset()
		set_settings(enabled=1, notify_role="Shipping Manager")
		self.accounts = {
			code: make_account(f"_Test {code} Account", carrier=code).name
			for code in ("fake_labels", "fake_reserving", "fake_blind", "external")
		}
		frappe.cache.delete(frappe.cache.make_key(f"si_log_once::label_auth::{self.accounts['fake_labels']}"))
		frappe.cache.delete_keys("si_alert::")
		frappe.clear_messages()

	def submitted(self, carrier="fake_labels", **overrides) -> str:
		doc = self.shipment(si_carrier_account=self.accounts[carrier], **overrides)
		doc.name = None
		doc.insert(ignore_permissions=True)
		doc.submit()
		return doc.name

	def get(self, name):
		return frappe.get_doc("Shipment", name)

	def parcels(self, name) -> list:
		return frappe.get_all(
			"Shipping Parcel", filters={"shipment": name}, fields=["*"], order_by="parcel_index asc"
		)

	def comments(self, name) -> str:
		return "\n".join(
			frappe.get_all(
				"Comment",
				filters={"reference_doctype": "Shipment", "reference_name": name, "comment_type": "Comment"},
				pluck="content",
			)
		)

	def notifications(self, name) -> int:
		return frappe.db.count("Notification Log", {"document_name": name, "for_user": SHIPPING_MANAGER})

	def assert_status(self, name, status: LabelStatus):
		self.assertEqual(frappe.db.get_value("Shipment", name, "si_label_status"), status.value)

	def enqueued(self) -> list[tuple]:
		return [(call.args[0], call.kwargs["shipment"]) for call in self.enqueue.call_args_list]


class TestHappyPath(LabelTestCase):
	def test_one_parcel(self):
		name = self.submitted()
		labels.process_labels(name)

		doc = self.get(name)
		number = tracking_number(name, 1)
		self.assertEqual(
			(doc.si_label_status, doc.si_label_attempt, doc.si_status), ("LABELLED", 1, "CREATED")
		)
		self.assertEqual(
			(doc.carrier, doc.carrier_service, doc.awb_number, doc.shipment_id, doc.status),
			("Fake Labels", "STANDARD", number, f"CS-{name}", "Booked"),
		)
		self.assertEqual(doc.tracking_url, f"https://track.example.com/{number}/1012LG/NL")
		self.assertFalse(doc.si_label_error)
		self.assertEqual(SCRIPT.requests[0].reference, name)

		(parcel,) = self.parcels(name)
		self.assertEqual(
			(
				parcel.tracking_number,
				parcel.tracking_key,
				parcel.carrier,
				parcel.status,
				parcel.carrier_label_id,
			),
			(number, f"fake_labels:{number}", "fake_labels", "CREATED", "L1"),
		)
		self.assertEqual(parcel.weight_kg, 1.5)
		self.emit.assert_called_once_with("label_created", name, parcel.name)
		self.assertIn(number, self.comments(name))

	def test_label_files_are_private(self):
		name = self.submitted()
		labels.process_labels(name)

		(parcel,) = self.parcels(name)
		self.assertTrue(parcel.label_file.startswith("/private/files/"), parcel.label_file)
		file = frappe.get_doc("File", {"file_url": parcel.label_file})
		self.assertEqual(
			(file.is_private, file.attached_to_doctype, file.attached_to_name, file.attached_to_field),
			(1, "Shipping Parcel", parcel.name, "label_file"),
		)
		self.assertEqual(file.get_content(), PDF)

	def test_multi_parcel_in_one_call(self):
		name = self.submitted(parcels=[{"weight": 1, "count": 2}, {"weight": 3, "count": 1}])
		labels.process_labels(name)

		self.assertEqual(len(SCRIPT.requests), 1)
		self.assertEqual(len(SCRIPT.requests[0].parcels), 3)
		parcels = self.parcels(name)
		self.assertEqual([p.parcel_index for p in parcels], [1, 2, 3])
		self.assertEqual([p.weight_kg for p in parcels], [1, 1, 3])
		self.assertTrue(all(p.label_file for p in parcels))
		self.assertEqual(self.get(name).awb_number, tracking_number(name, 1))
		self.assert_status(name, S.LABELLED)


class TestIdempotency(LabelTestCase):
	def test_request_labels_enqueues_a_deduplicated_job(self):
		name = self.submitted()
		labels.request_labels(name)
		labels.request_labels(name)

		self.assertEqual(self.enqueued(), [(labels.process_labels, name)] * 2)
		kwargs = self.enqueue.call_args.kwargs
		self.assertEqual(
			(kwargs["job_id"], kwargs["deduplicate"], kwargs["enqueue_after_commit"]),
			(f"si_label::{name}", True, True),
		)
		self.assert_status(name, S.NOT_REQUESTED)

	def test_two_jobs_make_one_carrier_call(self):
		name = self.submitted()
		labels.process_labels(name)
		labels.process_labels(name)

		self.assertEqual(len(SCRIPT.requests), 1)
		self.assertEqual(len(self.parcels(name)), 1)
		self.assertEqual(self.get(name).si_label_attempt, 1)

	def test_job_that_loses_the_race_does_nothing(self):
		name = self.submitted()
		# Another job holds the Shipment: it is REQUESTED by the time this one gets the lock.
		self.get(name).db_set("si_label_status", S.REQUESTED.value)
		labels.process_labels(name)

		self.assertEqual(SCRIPT.requests, [])
		self.assert_status(name, S.REQUESTED)

	def test_refusals_change_nothing(self):
		draft = self.shipment(si_carrier_account=self.accounts["fake_labels"])
		draft.name = None
		draft.insert(ignore_permissions=True)
		labelled = self.submitted()
		labels.process_labels(labelled)
		unknown = self.submitted()
		self.get(unknown).db_set("si_label_status", S.UNKNOWN.value)

		for name, expected in (
			(draft.name, "must be submitted"),
			(labelled, "has label status LABELLED"),
			(unknown, "Use Resolve"),
		):
			with self.subTest(name=name):
				frappe.clear_messages()
				labels.request_labels(name)
				self.assertIn(expected, frappe.get_message_log()[-1]["message"])
		self.assertEqual(self.enqueue.call_count, 0)

	def test_refused_while_shipping_is_disabled(self):
		name = self.submitted()
		set_settings(enabled=0)
		labels.request_labels(name)
		self.assertIn("disabled", frappe.get_message_log()[-1]["message"])
		self.assertEqual(self.enqueue.call_count, 0)


class TestFailures(LabelTestCase):
	def test_carrier_validation_error_fails_with_the_violations(self):
		SCRIPT.create = [CarrierValidationError(["Receiver house number is invalid"])]
		name = self.submitted()
		labels.process_labels(name)

		doc = self.get(name)
		self.assertEqual(doc.si_label_status, "FAILED")
		self.assertIn("Receiver house number is invalid", doc.si_label_error)
		self.assertIsNone(doc.si_label_next_attempt_at)
		self.assertIn("Receiver house number is invalid", self.comments(name))
		self.assertTrue(
			frappe.db.exists("Shipping Log", {"reference_name": name, "operation": "label_create"})
		)
		self.assertEqual(self.parcels(name), [])
		self.emit.assert_called_once_with("label_failed", name, extra={"will_retry": False})

		labels.sweep()  # a data problem is never retried automatically
		self.assertEqual(self.enqueued(), [])

	def test_own_validation_error_fails_before_the_carrier_is_called(self):
		name = self.submitted()
		frappe.db.set_value("Address", self.nl, "address_line1", "Kerkstraat")  # no house number
		labels.process_labels(name)

		self.assert_status(name, S.FAILED)
		self.assertEqual(SCRIPT.requests, [])
		self.assertIn("street and house number", self.get(name).si_label_error)

	def test_failed_label_can_be_requested_again(self):
		SCRIPT.create = [CarrierValidationError(["Bad data"])]
		name = self.submitted()
		labels.process_labels(name)
		labels.request_labels(name)
		self.assertEqual(self.enqueued(), [(labels.process_labels, name)])
		labels.process_labels(name)
		self.assert_status(name, S.LABELLED)
		self.assertEqual(self.get(name).si_label_attempt, 2)

	def test_auth_error_fails_and_notifies_once(self):
		SCRIPT.create = [CarrierAuthError("401"), CarrierAuthError("401")]
		first, second = self.submitted(), self.submitted()
		labels.process_labels(first)
		labels.process_labels(second)

		self.assert_status(first, S.FAILED)
		self.assertIn("rejected the credentials", self.get(first).si_label_error)
		self.assertIsNone(self.get(first).si_label_next_attempt_at)
		# One alert about the account (desk + email); the second is held back for an hour.
		self.assertEqual(self.notifications(self.accounts["fake_labels"]), 1)
		self.assertEqual(self.notifications(first) + self.notifications(second), 0)
		self.assertEqual(
			frappe.db.count("Shipping Log", {"operation": "label_auth", "reference_name": second}), 0
		)  # logged once per account per 6h

	def test_entering_unknown_alerts_by_email(self):
		ensure_outgoing_email_account()
		SCRIPT.create = [CarrierServerError("500")]
		name = self.submitted()
		labels.process_labels(name)

		self.assert_status(name, S.UNKNOWN)
		self.assertEqual(self.notifications(name), 1)
		self.assertEqual(
			frappe.db.count("Email Queue", {"reference_doctype": "Shipment", "reference_name": name}), 1
		)
		labels.resolve_unknown(name)  # staying UNKNOWN while resolving isn't a new alert
		self.assertEqual(
			frappe.db.count("Email Queue", {"reference_doctype": "Shipment", "reference_name": name}), 1
		)

	def test_capability_error_fails(self):
		name = self.submitted("external")  # the External carrier never creates labels
		labels.process_labels(name)
		self.assert_status(name, S.FAILED)
		self.assertIn("does not support create_labels", self.get(name).si_label_error)

	def test_transient_error_is_retried_by_the_sweep(self):
		SCRIPT.create = [CarrierTransientError("connect timeout")]
		name = self.submitted()
		labels.process_labels(name)

		doc = self.get(name)
		self.assertEqual(doc.si_label_status, "FAILED")
		self.assertIn("Temporary", doc.si_label_error)
		retry_at = get_datetime(doc.si_label_next_attempt_at)
		self.assertAlmostEqual((retry_at - now_datetime()).total_seconds(), 600, delta=60)
		self.emit.assert_called_once_with("label_failed", name, extra={"will_retry": True})

		labels.sweep()
		self.assertEqual(self.enqueued(), [])  # not due yet
		doc.db_set("si_label_next_attempt_at", add_to_date(now_datetime(), minutes=-1))
		labels.sweep()
		self.assertEqual(self.enqueued(), [(labels.process_labels, name)])

		labels.process_labels(name)
		self.assert_status(name, S.LABELLED)
		self.assertEqual(len(SCRIPT.requests), 2)

	def test_rate_limit_is_temporary_and_backs_off_per_attempt(self):
		SCRIPT.create = [CarrierRateLimitError("429")]
		name = self.submitted()
		self.get(name).db_set("si_label_attempt", 2)
		labels.process_labels(name)

		doc = self.get(name)
		self.assertEqual(doc.si_label_status, "FAILED")
		retry_at = get_datetime(doc.si_label_next_attempt_at)
		self.assertAlmostEqual((retry_at - now_datetime()).total_seconds(), 1800, delta=60)

	def test_sweep_gives_up_after_five_attempts(self):
		SCRIPT.create = [CarrierTransientError("503")]
		name = self.submitted()
		self.get(name).db_set("si_label_attempt", 4)
		labels.process_labels(name)

		doc = self.get(name)
		self.assertEqual(doc.si_label_attempt, 5)
		self.assertIsNone(doc.si_label_next_attempt_at)
		self.assertIn("Gave up after 5 attempts", doc.si_label_error)

	def test_sweep_does_nothing_while_disabled(self):
		SCRIPT.create = [CarrierTransientError("503")]
		name = self.submitted()
		labels.process_labels(name)
		self.get(name).db_set("si_label_next_attempt_at", add_to_date(now_datetime(), minutes=-1))
		set_settings(enabled=0)
		labels.sweep()
		self.assertEqual(self.enqueued(), [])


class TestUnknown(LabelTestCase):
	def ambiguous(self, carrier="fake_labels", **overrides) -> str:
		SCRIPT.create = [CarrierTransientError("read timeout", ambiguous=True)]
		name = self.submitted(carrier, **overrides)
		labels.process_labels(name)
		self.assert_status(name, S.UNKNOWN)
		return name

	def test_ambiguous_timeout_is_unknown_and_never_retried_blindly(self):
		name = self.ambiguous()
		doc = self.get(name)
		self.assertIn("not known whether the carrier created the label", doc.si_label_error)
		self.assertIsNotNone(doc.si_label_next_attempt_at)

		labels.request_labels(name)
		labels.process_labels(name)
		self.assertEqual(self.enqueued(), [])
		self.assertEqual(len(SCRIPT.requests), 1)

	def test_found_by_reference_is_labelled(self):
		name = self.ambiguous()
		SCRIPT.found = lambda reference: full(SCRIPT.requests[0])
		labels.resolve_unknown(name)

		self.assertEqual(SCRIPT.lookups, 1)
		self.assertEqual(len(SCRIPT.requests), 1)  # no second label call
		self.assert_status(name, S.LABELLED)
		(parcel,) = self.parcels(name)
		self.emit.assert_called_once_with("label_created", name, parcel.name)

	def test_not_found_goes_back_to_not_requested(self):
		name = self.ambiguous()
		labels.resolve_unknown(name)

		self.assert_status(name, S.NOT_REQUESTED)
		self.assertIn("no shipment with reference", self.comments(name))
		self.assertIsNone(self.get(name).si_label_next_attempt_at)

	def test_failed_lookup_stays_unknown_and_waits_an_hour(self):
		name = self.ambiguous()
		SCRIPT.found = CarrierTransientError("503")
		labels.resolve_unknown(name)

		self.assert_status(name, S.UNKNOWN)
		retry_at = get_datetime(self.get(name).si_label_next_attempt_at)
		self.assertAlmostEqual((retry_at - now_datetime()).total_seconds(), 3600, delta=60)

	def test_server_error_and_unexpected_errors_are_unknown(self):
		for error in (CarrierServerError("500"), KeyError("labels")):
			with self.subTest(error=error):
				SCRIPT.create = [error]
				name = self.submitted()
				labels.process_labels(name)
				self.assert_status(name, S.UNKNOWN)

	def test_failure_while_storing_is_unknown(self):
		name = self.submitted()
		with patch.object(labels, "_attach_label", side_effect=OSError("disk full")):
			labels.process_labels(name)

		self.assert_status(name, S.UNKNOWN)
		self.assertEqual(self.parcels(name), [])  # rolled back to the savepoint
		self.assertTrue(
			frappe.db.exists("Shipping Log", {"reference_name": name, "operation": "label_store"})
		)

	def test_sweep_resolves_unknown_when_due(self):
		name = self.ambiguous()
		labels.sweep()
		self.assertEqual(self.enqueued(), [])  # first check after 10 minutes
		self.get(name).db_set("si_label_next_attempt_at", add_to_date(now_datetime(), minutes=-1))
		labels.sweep()
		self.assertEqual(self.enqueued(), [(labels.resolve_unknown, name)])
		self.assertEqual(self.enqueue.call_args.kwargs["job_id"], f"si_label::{name}")

	def test_stale_request_becomes_unknown_and_is_resolved(self):
		stale, fresh = self.submitted(), self.submitted()
		for name, minutes in ((stale, -11), (fresh, -5)):
			self.get(name).db_set(
				{
					"si_label_status": S.REQUESTED.value,
					"si_label_requested_at": add_to_date(now_datetime(), minutes=minutes),
				}
			)
		labels.sweep()

		self.assert_status(stale, S.UNKNOWN)
		self.assert_status(fresh, S.REQUESTED)
		self.assertEqual(self.enqueued(), [(labels.resolve_unknown, stale)])

		SCRIPT.found = lambda reference: full(self.request_for(reference))
		labels.resolve_unknown(stale)
		self.assert_status(stale, S.LABELLED)

	def request_for(self, reference):
		from shipping_integrations.shipping.services.requests import build_request

		return build_request(self.get(reference))

	def test_partial_result_stores_parcels_and_is_unknown(self):
		SCRIPT.create = [partial]
		name = self.submitted(parcels=[{"weight": 1, "count": 2}])
		labels.process_labels(name)

		self.assert_status(name, S.UNKNOWN)
		(parcel,) = self.parcels(name)
		self.assertTrue(parcel.label_file)
		self.assertIn("1 of 2 parcels", self.get(name).si_label_error)
		self.emit.assert_not_called()

		SCRIPT.found = lambda reference: full(SCRIPT.requests[0])
		labels.resolve_unknown(name)
		self.assert_status(name, S.LABELLED)
		self.assertEqual(len(self.parcels(name)), 2)

	def test_partial_result_not_found_needs_a_person(self):
		SCRIPT.create = [partial]
		name = self.submitted(parcels=[{"weight": 1, "count": 2}])
		labels.process_labels(name)
		labels.resolve_unknown(name)  # the carrier doesn't find it, but a label exists

		self.assert_status(name, S.UNKNOWN)
		self.assertIn("Check the carrier portal", self.get(name).si_label_error)

	def test_reserved_numbers_are_reused_on_retry(self):
		name = self.ambiguous("fake_reserving", parcels=[{"weight": 1, "count": 2}])
		reserved = SCRIPT.requests[0].reserved_tracking_numbers
		self.assertEqual(len(reserved), 2)
		self.assertEqual([p.tracking_number for p in self.parcels(name)], list(reserved))
		self.assertTrue(all(not p.label_file for p in self.parcels(name)))

		labels.resolve_unknown(name)

		self.assertEqual(SCRIPT.reservations, 1)
		self.assertEqual(SCRIPT.requests[1].reserved_tracking_numbers, reserved)
		self.assert_status(name, S.LABELLED)
		parcels = self.parcels(name)
		self.assertEqual([p.tracking_number for p in parcels], list(reserved))
		self.assertTrue(all(p.label_file for p in parcels))
		self.assertEqual(self.get(name).si_label_attempt, 2)

	def test_reserve_failure_is_temporary(self):
		name = self.submitted("fake_reserving")
		with patch.object(
			ReservingAdapter, "reserve_tracking_numbers", side_effect=CarrierServerError("500")
		):
			labels.process_labels(name)
		self.assert_status(name, S.FAILED)
		self.assertIsNotNone(self.get(name).si_label_next_attempt_at)
		self.assertEqual(SCRIPT.requests, [])

	def test_without_lookup_or_reserved_numbers_a_manager_decides(self):
		name = self.ambiguous("fake_blind")
		labels.resolve_unknown(name)

		doc = self.get(name)
		self.assertEqual(doc.si_label_status, "UNKNOWN")
		self.assertIn(f"Check the carrier portal for reference {name}", doc.si_label_error)
		self.assertIsNone(doc.si_label_next_attempt_at)
		# The alert on entering UNKNOWN (story 14), then "check the carrier portal".
		self.assertEqual(self.notifications(name), 2)
		self.assertEqual(len(SCRIPT.requests), 1)

		self.enqueue.reset_mock()
		labels.sweep()
		self.assertEqual(self.enqueued(), [])  # nothing automatic is left to try

	def test_manager_enters_tracking_manually(self):
		name = self.ambiguous("fake_blind", parcels=[{"weight": 1, "count": 2}])
		labels.resolve_unknown(name)
		frappe.set_user(SHIPPING_MANAGER)
		labels.enter_tracking_manually(name, "3SMANUAL01\n3SMANUAL02\n")

		self.assert_status(name, S.LABELLED)
		parcels = self.parcels(name)
		self.assertEqual(
			[(p.tracking_number, p.carrier) for p in parcels],
			[("3SMANUAL01", "fake_blind")] + [("3SMANUAL02", "fake_blind")],
		)
		self.assertEqual(self.get(name).awb_number, "3SMANUAL01")

	def test_manager_marks_as_not_created(self):
		name = self.ambiguous("fake_blind")
		labels.resolve_unknown(name)
		frappe.set_user(SHIPPING_MANAGER)
		labels.mark_not_created(name)

		self.assert_status(name, S.NOT_REQUESTED)
		self.assertIn("Marked as not created", self.comments(name))

	def test_manual_actions_need_a_shipping_manager(self):
		name = self.ambiguous("fake_blind")
		frappe.set_user(SHIPPING_USER)
		with self.assertRaises(frappe.PermissionError):
			labels.mark_not_created(name)
		with self.assertRaises(frappe.PermissionError):
			labels.enter_tracking_manually(name, "3SX")
		self.assert_status(name, S.UNKNOWN)


class TestDeskActions(LabelTestCase):
	def test_shipping_user_creates_and_resolves(self):
		name = self.submitted()
		frappe.set_user(SHIPPING_USER)
		labels.create_label(name)
		self.assertEqual(self.enqueued(), [(labels.process_labels, name)])

		frappe.set_user("Administrator")
		self.get(name).db_set("si_label_status", S.UNKNOWN.value)
		frappe.set_user(SHIPPING_USER)
		labels.resolve(name)
		self.assertEqual(self.enqueued()[-1], (labels.resolve_unknown, name))

	def test_resolve_only_from_unknown(self):
		name = self.submitted()
		with self.assertRaises(frappe.ValidationError):
			labels.resolve(name)

	def test_buttons_need_write_permission(self):
		name = self.submitted()
		frappe.set_user(NO_SHIPPING_ROLE)
		for action in (labels.create_label, labels.resolve):
			with self.subTest(action=action.__name__), self.assertRaises(frappe.PermissionError):
				action(name)
		self.assertEqual(self.enqueued(), [])

	def test_bulk_action_reports_what_was_skipped(self):
		ok, labelled = self.submitted(), self.submitted()
		labels.process_labels(labelled)
		result = labels.create_labels_bulk(frappe.as_json([ok, labelled]))

		self.assertEqual(result["queued"], [ok])
		self.assertEqual([row["shipment"] for row in result["skipped"]], [labelled])
		self.assertEqual(self.enqueued(), [(labels.process_labels, ok)])


class TestExternalLabels(LabelTestCase):
	def test_register_is_idempotent_and_files_are_private(self):
		name = self.submitted(parcels=[{"weight": 1, "count": 2}])
		register = dict(
			carrier_code="external",
			tracking_numbers=["EXT-1", "EXT-2"],
			label_pdfs=[PDF, PDF],
			tracking_url="https://track.example.com/ext",
		)
		labels.register_external_label(name, **register)
		labels.register_external_label(name, **register)

		doc = self.get(name)
		self.assertEqual(
			(doc.si_label_status, doc.carrier, doc.awb_number), ("LABELLED", "External", "EXT-1")
		)
		parcels = self.parcels(name)
		self.assertEqual(
			[(p.tracking_number, p.carrier) for p in parcels], [("EXT-1", "external"), ("EXT-2", "external")]
		)
		self.assertEqual({p.tracking_url for p in parcels}, {"https://track.example.com/ext"})
		for parcel in parcels:
			self.assertEqual(frappe.db.get_value("File", {"file_url": parcel.label_file}, "is_private"), 1)
		self.assertEqual(
			self.emit.call_args_list, [call("label_created", name, parcel.name) for parcel in parcels]
		)
		self.assertEqual(SCRIPT.requests, [])

	def test_carrier_code_kept_for_tracking(self):
		name = self.submitted()
		labels.register_external_label(name, carrier_code="fake_labels", tracking_numbers=["3SVVB01"])

		(parcel,) = self.parcels(name)
		self.assertEqual((parcel.carrier, parcel.tracking_key), ("fake_labels", "fake_labels:3SVVB01"))
		self.assertFalse(parcel.label_file)
		self.assertEqual(self.get(name).carrier, "Fake Labels")

	def test_from_failed(self):
		SCRIPT.create = [CarrierValidationError(["Bad"])]
		name = self.submitted()
		labels.process_labels(name)
		labels.register_external_label(name, carrier_code="external", tracking_numbers=["EXT-F1"])
		self.assert_status(name, S.LABELLED)

	def test_refusals(self):
		name = self.submitted(parcels=[{"weight": 1, "count": 2}])
		other = self.submitted()
		labels.register_external_label(other, carrier_code="external", tracking_numbers=["EXT-TAKEN"])
		draft = self.shipment()
		draft.name = None
		draft.insert(ignore_permissions=True)

		for shipment, numbers, expected in (
			(name, ["EXT-A"], "has 2 parcels"),
			(name, ["EXT-A", "EXT-TAKEN"], other),
			(name, ["EXT-A", "EXT-A"], "once"),
			(draft.name, ["EXT-D"], "submitted"),
			(other, ["EXT-OTHER"], "LABELLED"),
		):
			with self.subTest(numbers=numbers), self.assertRaisesRegex(frappe.ValidationError, expected):
				labels.register_external_label(shipment, carrier_code="external", tracking_numbers=numbers)
		self.assertEqual(self.parcels(name), [])
		with self.assertRaisesRegex(frappe.ValidationError, "one label PDF per tracking number"):
			labels.register_external_label(
				name, carrier_code="external", tracking_numbers=["EXT-A", "EXT-B"], label_pdfs=[PDF]
			)


def ensure_shipping_item() -> str:
	# The test site skips the setup wizard, which normally makes the root Item Group and UOMs.
	if not frappe.db.exists("Item Group", "All Item Groups"):
		frappe.get_doc({"doctype": "Item Group", "item_group_name": "All Item Groups", "is_group": 1}).insert(
			ignore_permissions=True
		)
	for uom in ("Nos", "Kg"):
		if not frappe.db.exists("UOM", uom):
			frappe.get_doc({"doctype": "UOM", "uom_name": uom}).insert(ignore_permissions=True)
	if not frappe.db.exists("Item", "_Test Shipping Item"):
		frappe.get_doc(
			{
				"doctype": "Item",
				"item_code": "_Test Shipping Item",
				"item_name": "Shipping Test Book",
				"item_group": "All Item Groups",
				"stock_uom": "Nos",
				"is_stock_item": 0,
			}
		).insert(ignore_permissions=True)
	return "_Test Shipping Item"


def shipping_price_list() -> str:
	if not frappe.db.exists("Price List", "_Test Shipping Selling"):
		frappe.get_doc(
			{
				"doctype": "Price List",
				"price_list_name": "_Test Shipping Selling",
				"currency": "EUR",
				"selling": 1,
			}
		).insert(ignore_permissions=True)
	return "_Test Shipping Selling"


def make_delivery_note(address: str, contact: str, *, weight_kg: float = 0) -> str:
	"""A submitted Delivery Note to the test customer; `weight_kg`: the items' net weight in kg."""
	from shipping_integrations.shipping.tests.utils import COMPANY, company_address

	doc = frappe.get_doc(
		{
			"doctype": "Delivery Note",
			"company": COMPANY,
			"customer": ensure_customer(),
			"currency": "EUR",
			"conversion_rate": 1,
			"selling_price_list": shipping_price_list(),
			"price_list_currency": "EUR",
			"plc_conversion_rate": 1,
			"company_address": company_address(),
			"shipping_address_name": address,
			"customer_address": address,
			"contact_person": contact,
			"items": [{"item_code": ensure_shipping_item(), "qty": 2, "rate": 25}],
		}
	)
	doc.insert(ignore_permissions=True)
	doc.submit()
	if weight_kg:
		frappe.db.set_value(
			"Delivery Note Item", doc.items[0].name, {"total_weight": weight_kg, "weight_uom": "Kg"}
		)
	return doc.name


class TestShipmentFromDeliveryNote(LabelTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_shipping_item()

	def delivery_note(self) -> str:
		return make_delivery_note(self.nl, self.contact)

	def test_creates_one_submitted_shipment_per_delivery_note(self):
		dn = self.delivery_note()
		account = self.accounts["fake_labels"]
		name = labels.create_shipment_from_delivery_note(
			dn, account=account, service="SIGNATURE", parcels=[{"weight": 2, "count": 2}]
		)

		doc = self.get(name)
		self.assertEqual(
			(doc.docstatus, doc.si_carrier_account, doc.si_service_level), (1, account, "SIGNATURE")
		)
		self.assertEqual([row.delivery_note for row in doc.shipment_delivery_note], [dn])
		self.assertEqual([(row.weight, row.count) for row in doc.shipment_parcel], [(2, 2)])
		self.assertEqual(doc.description_of_content, "Shipping Test Book")
		self.assertEqual(doc.si_reference, name)

		self.assertEqual(labels.create_shipment_from_delivery_note(dn, account=account), name)
		self.assertEqual(frappe.db.count("Shipment Delivery Note", {"delivery_note": dn}), 1)

	def test_draft_with_settings_defaults(self):
		set_settings(default_account=self.accounts["fake_labels"], default_service_level="STANDARD")
		dn = self.delivery_note()
		name = labels.create_shipment_from_delivery_note(dn, parcels=[{"weight": 1}], submit=False)

		doc = self.get(name)
		self.assertEqual((doc.docstatus, doc.si_carrier_account), (0, self.accounts["fake_labels"]))

	def test_needs_parcels_without_a_net_weight(self):
		dn = self.delivery_note()
		with self.assertRaisesRegex(frappe.ValidationError, "no net weight"):
			labels.create_shipment_from_delivery_note(dn, account=self.accounts["fake_labels"])
