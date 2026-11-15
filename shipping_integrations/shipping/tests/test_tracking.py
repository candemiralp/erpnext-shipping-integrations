"""Tracking (story 09) on the test site: ingest, the poller and the manual refresh, with a scripted
adapter instead of a carrier."""

import dataclasses
from datetime import timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import frappe
from frappe.utils import add_days, get_datetime, get_system_timezone, now_datetime, today

from shipping_integrations.shipping.core.enums import ParcelStatus
from shipping_integrations.shipping.core.errors import CarrierAuthError, CarrierTransientError
from shipping_integrations.shipping.core.model import Notice, TrackingEvent
from shipping_integrations.shipping.services import events, labels, tracking
from shipping_integrations.shipping.tests.test_labels import (
	LABEL_CARRIERS,
	NO_SHIPPING_ROLE,
	SHIPPING_MANAGER,
	SHIPPING_USER,
	LabelAdapter,
	LabelTestCase,
	S,
)
from shipping_integrations.shipping.tests.utils import carrier_hooks, make_account, set_settings

MODULE = "shipping_integrations.shipping.tests.test_tracking"
P = ParcelStatus


class Track:
	"""What the tracking adapter answers (one outcome per call: events, a callable or an exception)
	and what it was asked."""

	def reset(self):
		self.outcomes = []
		self.calls = []
		self.notices = []


TRACK = Track()


class TrackingAdapter(LabelAdapter):
	code = "fake_tracking"
	capabilities = dataclasses.replace(LabelAdapter.capabilities, tracking_pull=True)

	def fetch_tracking(self, account, tracking_numbers):
		TRACK.calls.append((account.name, list(tracking_numbers)))
		self.notices.extend(TRACK.notices)
		outcome = TRACK.outcomes.pop(0) if TRACK.outcomes else []
		if isinstance(outcome, BaseException):
			raise outcome
		return outcome(tracking_numbers) if callable(outcome) else outcome


class PushOnlyAdapter(LabelAdapter):
	code = "fake_push_only"
	capabilities = dataclasses.replace(LabelAdapter.capabilities, tracking_pull=False)


TRACKING_CARRIERS = {
	**LABEL_CARRIERS,
	"fake_tracking": [f"{MODULE}.TrackingAdapter"],
	"fake_push_only": [f"{MODULE}.PushOnlyAdapter"],
}


def tz():
	return ZoneInfo(get_system_timezone())


def at(hours: float):
	"""A tz-aware time `hours` from now (negative: in the past)."""
	return (now_datetime() + timedelta(hours=hours)).replace(tzinfo=tz())


def event(number: str, status: ParcelStatus, hours: float, code: str | None = None, **fields):
	return TrackingEvent(
		tracking_number=number,
		occurred_at=at(hours),
		status=status,
		raw_code=code or status.value[:3],
		raw_description=fields.pop("description", f"{status.value.title()} at the carrier"),
		location=fields.pop("location", "Utrecht"),
		**fields,
	)


class TrackingTestCase(LabelTestCase):
	def setUp(self):
		super().setUp()
		for patcher in (
			carrier_hooks(TRACKING_CARRIERS),
			patch.object(tracking, "_commit"),
			patch.object(tracking, "emit"),
		):
			mock = patcher.start()
			self.addCleanup(patcher.stop)
		self.tracking_emit = mock
		set_settings(enabled=1, tracking_enabled=1, tracking_batch_size=50, tracking_max_days=30)
		for code in ("fake_tracking", "fake_push_only"):
			self.accounts[code] = make_account(f"_Test {code} Account", carrier=code).name
		self.accounts["fake_tracking_b"] = make_account(
			"_Test fake_tracking B Account", carrier="fake_tracking"
		).name
		frappe.cache.delete_keys("si_track_refresh::")
		frappe.cache.delete_keys("si_log_once::tracking")
		frappe.cache.delete_keys("si_log_once::test_notice")
		frappe.cache.delete_keys("si_alert::")
		TRACK.reset()

	def labelled(self, account="fake_tracking", *, count=1) -> str:
		"""A labelled Shipment; `account` is a key of `self.accounts`."""
		name = self.submitted(account, parcels=[{"weight": 1, "count": count}])
		labels.process_labels(name)
		self.assert_status(name, S.LABELLED)
		return name

	def parcel(self, shipment, index=1):
		return frappe.get_doc("Shipping Parcel", {"shipment": shipment, "parcel_index": index, "voided": 0})

	def make_due(self, *shipments):
		for shipment in shipments:
			for parcel in self.parcels(shipment):
				frappe.db.set_value(
					"Shipping Parcel", parcel.name, "next_poll_at", now_datetime() - timedelta(minutes=1)
				)

	def stored(self, parcel) -> list:
		return frappe.get_all(
			"Shipping Tracking Event",
			filters={"parcel": parcel},
			fields=["status", "raw_code", "source", "occurred_at", "location"],
			order_by="occurred_at asc",
		)

	def emitted(self) -> list[tuple]:
		return [call.args for call in self.tracking_emit.call_args_list]

	def logs(self, operation, **filters) -> list:
		return frappe.get_all(
			"Shipping Log",
			filters={"operation": operation, **filters},
			fields=["outcome", "error", "reference_name", "carrier_account"],
		)

	def assert_near(self, value, expected, seconds=120):
		self.assertIsNotNone(value)
		self.assertLess(abs((get_datetime(value) - expected).total_seconds()), seconds)


class TestIngest(TrackingTestCase):
	def test_status_moves_on_with_an_outbox_event_per_change(self):
		name = self.labelled()
		parcel = self.parcel(name)
		number = parcel.tracking_number

		changes = tracking.ingest(
			parcel.name,
			[
				event(number, P.IN_TRANSIT, -2, "J01"),  # out of order on purpose
				event(number, P.PRE_ANNOUNCED, -5, "A01"),
				event(number, P.HANDED_OVER, -4, "B01"),
			],
		)

		self.assertEqual(changes, [P.PRE_ANNOUNCED, P.HANDED_OVER, P.IN_TRANSIT])
		self.assertEqual(
			self.emitted(), [("handed_over", name, parcel.name), ("in_transit", name, parcel.name)]
		)
		parcel.reload()
		self.assertEqual((parcel.status, parcel.status_detail), ("IN_TRANSIT", "In_Transit at the carrier"))
		self.assert_near(parcel.last_event_at, now_datetime() - timedelta(hours=2))
		self.assert_near(parcel.next_poll_at, now_datetime() + timedelta(hours=2))
		self.assertEqual((parcel.poll_attempts, parcel.stalled), (0, 0))
		self.assertEqual(
			[(row.status, row.raw_code, row.source) for row in self.stored(parcel.name)],
			[("PRE_ANNOUNCED", "A01", "poll"), ("HANDED_OVER", "B01", "poll"), ("IN_TRANSIT", "J01", "poll")],
		)
		self.assertEqual(frappe.db.get_value("Shipment", name, "si_status"), "IN_TRANSIT")

	def test_known_events_are_skipped(self):
		parcel = self.parcel(self.labelled())
		events = [
			event(parcel.tracking_number, P.HANDED_OVER, -3),
			event(parcel.tracking_number, P.IN_TRANSIT, -1),
		]
		tracking.ingest(parcel.name, events)
		self.tracking_emit.reset_mock()

		self.assertEqual(tracking.ingest(parcel.name, events, "webhook"), [])

		self.assertEqual(len(self.stored(parcel.name)), 2)
		self.assertEqual({row.source for row in self.stored(parcel.name)}, {"poll"})
		self.tracking_emit.assert_not_called()

	def test_same_event_with_another_offset_is_a_duplicate(self):
		parcel = self.parcel(self.labelled())
		first = event(parcel.tracking_number, P.HANDED_OVER, -3)
		utc = dataclasses.replace(first, occurred_at=first.occurred_at.astimezone(ZoneInfo("UTC")))
		tracking.ingest(parcel.name, [first])
		tracking.ingest(parcel.name, [utc])
		self.assertEqual(len(self.stored(parcel.name)), 1)

	def test_older_event_in_a_later_call_is_stored_but_changes_nothing(self):
		parcel = self.parcel(self.labelled())
		number = parcel.tracking_number
		tracking.ingest(parcel.name, [event(number, P.OUT_FOR_DELIVERY, -1)])

		changes = tracking.ingest(parcel.name, [event(number, P.EXCEPTION, -3, "X99")])

		self.assertEqual(changes, [])
		self.assertEqual(len(self.stored(parcel.name)), 2)
		parcel.reload()
		self.assertEqual(parcel.status, "OUT_FOR_DELIVERY")
		self.assert_near(parcel.last_event_at, now_datetime() - timedelta(hours=1))

	def test_regression_is_ignored(self):
		parcel = self.parcel(self.labelled())
		number = parcel.tracking_number
		tracking.ingest(parcel.name, [event(number, P.OUT_FOR_DELIVERY, -2)])

		changes = tracking.ingest(parcel.name, [event(number, P.IN_TRANSIT, -1, "J02")])

		self.assertEqual(changes, [])
		parcel.reload()
		self.assertEqual(parcel.status, "OUT_FOR_DELIVERY")
		self.assert_near(parcel.last_event_at, now_datetime() - timedelta(hours=1))  # still the last event

	def test_delivered_sets_the_timestamp_and_stops_polling(self):
		name = self.labelled(count=2)
		first, second = self.parcel(name, 1), self.parcel(name, 2)
		tracking.ingest(second.name, [event(second.tracking_number, P.IN_TRANSIT, -3)])

		tracking.ingest(first.name, [event(first.tracking_number, P.DELIVERED, -0.5, "I01")])

		first.reload()
		self.assertEqual(first.status, "DELIVERED")
		self.assert_near(first.delivered_at, now_datetime() - timedelta(minutes=30))
		self.assertIsNone(first.next_poll_at)
		self.assertIn(("delivered", name, first.name), self.emitted())
		# The Shipment shows its least advanced parcel.
		self.assertEqual(frappe.db.get_value("Shipment", name, "si_status"), "IN_TRANSIT")

		tracking.ingest(second.name, [event(second.tracking_number, P.DELIVERED, -0.2, "I01")])
		self.assertEqual(frappe.db.get_value("Shipment", name, "si_status"), "DELIVERED")

	def test_shipment_aggregate_uses_db_set_not_save(self):
		name = self.labelled()
		parcel = self.parcel(name)
		with patch("frappe.model.document.Document.save", side_effect=AssertionError("Shipment re-saved")):
			tracking.ingest(parcel.name, [event(parcel.tracking_number, P.HANDED_OVER, -1)])
		doc = self.get(name)
		self.assertEqual((doc.docstatus, doc.si_status), (1, "HANDED_OVER"))

	def test_malformed_event_is_logged_and_skipped(self):
		parcel = self.parcel(self.labelled())
		number = parcel.tracking_number

		changes = tracking.ingest(
			parcel.name,
			[
				event("3SSOMEONEELSE", P.DELIVERED, -2),
				"not an event",
				dataclasses.replace(event(number, P.IN_TRANSIT, -2), raw_code=""),
				event(number, P.HANDED_OVER, -1),
			],
		)

		self.assertEqual(changes, [P.HANDED_OVER])
		self.assertEqual([row.status for row in self.stored(parcel.name)], ["HANDED_OVER"])
		errors = [row.error for row in self.logs("tracking_ingest", reference_name=parcel.name)]
		self.assertEqual(len(errors), 3)
		self.assertTrue(any("3SSOMEONEELSE" in error for error in errors))

	def test_future_event_is_stored_without_a_status_change(self):
		parcel = self.parcel(self.labelled())
		number = parcel.tracking_number

		changes = tracking.ingest(
			parcel.name, [event(number, P.HANDED_OVER, -1), event(number, P.DELIVERED, 30, "I01")]
		)

		self.assertEqual(changes, [P.HANDED_OVER])
		self.assertEqual([row.status for row in self.stored(parcel.name)], ["HANDED_OVER", "DELIVERED"])
		parcel.reload()
		self.assertEqual(parcel.status, "HANDED_OVER")
		self.assert_near(parcel.last_event_at, now_datetime() - timedelta(hours=1))
		self.assertEqual(len(self.logs("tracking_clock_skew", reference_name=parcel.name)), 1)

	def test_stalled_after_72_hours_in_transit(self):
		parcel = self.parcel(self.labelled())
		number = parcel.tracking_number
		tracking.ingest(parcel.name, [event(number, P.IN_TRANSIT, -73)])
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "stalled"), 1)
		self.assertIsNotNone(frappe.db.get_value("Shipping Parcel", parcel.name, "next_poll_at"))

		tracking.ingest(parcel.name, [event(number, P.OUT_FOR_DELIVERY, -1)])
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "stalled"), 0)

	def test_partner_tracking_number(self):
		parcel = self.parcel(self.labelled())
		tracking.ingest(
			parcel.name,
			[event(parcel.tracking_number, P.IN_TRANSIT, -1, partner_tracking_number="00340434161094042557")],
		)
		self.assertEqual(
			frappe.db.get_value("Shipping Parcel", parcel.name, "partner_tracking_number"),
			"00340434161094042557",
		)

	def test_failure_leaves_nothing_half_written(self):
		name = self.labelled()
		parcel = self.parcel(name)
		with (
			patch.object(tracking, "_update_shipment", side_effect=RuntimeError("boom")),
			self.assertRaises(RuntimeError),
		):
			tracking.ingest(parcel.name, [event(parcel.tracking_number, P.HANDED_OVER, -1)])
		self.assertEqual(self.stored(parcel.name), [])
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "status"), "CREATED")

	def test_no_events_only_reschedules(self):
		parcel = self.parcel(self.labelled())
		frappe.db.set_value("Shipping Parcel", parcel.name, "poll_attempts", 3)
		self.assertEqual(tracking.ingest(parcel.name, []), [])
		parcel.reload()
		self.assertEqual((parcel.status, parcel.poll_attempts), ("CREATED", 0))
		self.assertIsNotNone(parcel.next_poll_at)


class TestReturnTracking(TrackingTestCase):
	"""Story 13: a return parcel coming back to us."""

	def return_parcel(self, **values):
		name = self.labelled()
		parcel = self.parcel(name)
		frappe.db.set_value("Shipping Parcel", parcel.name, {"is_return": 1, **values})
		self.tracking_emit.side_effect = events.emit  # real Shipping Events: "once" is read from them
		return name, parcel

	def test_return_events_instead_of_outbound_ones(self):
		name, parcel = self.return_parcel()
		number = parcel.tracking_number
		tracking.ingest(
			parcel.name,
			[
				event(number, P.HANDED_OVER, -5),
				event(number, P.IN_TRANSIT, -4),
				event(number, P.EXCEPTION, -3),
				event(number, P.IN_TRANSIT, -2),
			],
		)
		self.assertEqual(self.emitted(), [("return_in_transit", name, parcel.name)])

		tracking.ingest(
			parcel.name, [event(number, P.OUT_FOR_DELIVERY, -1.5), event(number, P.DELIVERED, -1)]
		)
		self.assertEqual(
			self.emitted(),
			[("return_in_transit", name, parcel.name), ("return_delivered", name, parcel.name)],
		)
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "status"), "DELIVERED")

	def test_first_news_is_the_arrival(self):
		name, parcel = self.return_parcel()
		tracking.ingest(parcel.name, [event(parcel.tracking_number, P.DELIVERED, -1)])
		self.assertEqual(
			self.emitted(),
			[("return_in_transit", name, parcel.name), ("return_delivered", name, parcel.name)],
		)

	def test_return_status_applies_to_return_parcels_only(self):
		outbound = self.labelled()
		outbound_parcel = self.parcel(outbound)
		name, parcel = self.return_parcel()

		def arrived(number):
			return event(number, P.RETURNED_TO_SENDER, -1, code="J63", return_status=P.DELIVERED)

		tracking.ingest(outbound_parcel.name, [arrived(outbound_parcel.tracking_number)])
		tracking.ingest(parcel.name, [arrived(parcel.tracking_number)])

		self.assertEqual(
			frappe.db.get_value("Shipping Parcel", outbound_parcel.name, "status"), "RETURNED_TO_SENDER"
		)
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "status"), "DELIVERED")
		self.assertEqual([row.status for row in self.stored(parcel.name)], ["DELIVERED"])
		self.assertEqual(
			self.emitted(),
			[
				("returned_to_sender", outbound, outbound_parcel.name),
				("return_in_transit", name, parcel.name),
				("return_delivered", name, parcel.name),
			],
		)

	def test_unused_return_stops_polling_at_expiry_without_stalled(self):
		_name, parcel = self.return_parcel(return_expires_on=add_days(today(), -1))
		frappe.db.set_value("Shipping Parcel", parcel.name, "creation", now_datetime() - timedelta(days=5))

		tracking.ingest(parcel.name, [event(parcel.tracking_number, P.PRE_ANNOUNCED, -100)])

		row = frappe.db.get_value(
			"Shipping Parcel", parcel.name, ["status", "next_poll_at", "stalled"], as_dict=True
		)
		self.assertEqual((row.status, row.next_poll_at, row.stalled), ("PRE_ANNOUNCED", None, 0))
		self.assertEqual(self.emitted(), [])

		tracking.schedule_first_poll([parcel.name], "fake_tracking")
		self.assertIsNone(frappe.db.get_value("Shipping Parcel", parcel.name, "next_poll_at"))

		frappe.db.set_value("Shipping Parcel", parcel.name, "return_expires_on", today())
		tracking.ingest(parcel.name, [])
		self.assertIsNotNone(frappe.db.get_value("Shipping Parcel", parcel.name, "next_poll_at"))


class TestScheduling(TrackingTestCase):
	def test_labelled_parcels_get_a_first_poll(self):
		name = self.labelled(count=2)
		for parcel in self.parcels(name):
			self.assertIsNotNone(parcel.next_poll_at)
			self.assertGreater(get_datetime(parcel.next_poll_at), now_datetime() + timedelta(hours=3))

	def test_carriers_without_tracking_pull_are_not_scheduled(self):
		name = self.labelled("fake_push_only")
		self.assertEqual([parcel.next_poll_at for parcel in self.parcels(name)], [None])

	def test_patch_stores_the_batch_size_default_on_saved_settings(self):
		from shipping_integrations.patches import set_tracking_batch_size

		frappe.db.delete("Singles", {"doctype": "Shipping Settings", "field": "tracking_batch_size"})
		set_tracking_batch_size.execute()
		self.assertEqual(frappe.db.get_single_value("Shipping Settings", "tracking_batch_size"), 50)
		set_settings(tracking_enabled=1)  # the settings save again

	def test_patch_leaves_never_saved_settings_alone(self):
		from shipping_integrations.patches import set_tracking_batch_size

		frappe.db.delete("Singles", {"doctype": "Shipping Settings"})
		set_tracking_batch_size.execute()
		self.assertFalse(frappe.db.count("Singles", {"doctype": "Shipping Settings"}))
		self.assertEqual(frappe.get_single("Shipping Settings").label_retention_days, 90)  # defaults

	def test_patch_schedules_labelled_parcels(self):
		from shipping_integrations.patches import schedule_tracking_polls

		name = self.labelled()
		parcel = self.parcel(name)
		frappe.db.set_value("Shipping Parcel", parcel.name, "next_poll_at", None)
		schedule_tracking_polls.execute()
		self.assertIsNotNone(frappe.db.get_value("Shipping Parcel", parcel.name, "next_poll_at"))


class TestPoller(TrackingTestCase):
	def test_poll_queues_one_deduplicated_job(self):
		tracking.poll()
		self.enqueue.assert_called_once()
		self.assertEqual(self.enqueue.call_args.args[0], tracking.poll_due)
		kwargs = self.enqueue.call_args.kwargs
		self.assertEqual((kwargs["job_id"], kwargs["deduplicate"]), ("si_tracking_poll", True))

	def test_off_unless_tracking_is_enabled(self):
		set_settings(tracking_enabled=0)
		self.make_due(self.labelled())
		self.enqueue.reset_mock()
		tracking.poll()
		tracking.poll_due()
		self.enqueue.assert_not_called()
		self.assertEqual(TRACK.calls, [])

	def test_grouped_by_account_in_batches(self):
		set_settings(tracking_batch_size=2)
		a = self.labelled(count=3)
		b = self.labelled("fake_tracking_b")
		self.make_due(a, b)

		tracking.poll_due()

		calls = sorted((account, len(numbers)) for account, numbers in TRACK.calls)
		self.assertEqual(
			calls,
			sorted(
				[
					(self.accounts["fake_tracking"], 2),
					(self.accounts["fake_tracking"], 1),
					(self.accounts["fake_tracking_b"], 1),
				]
			),
		)
		polled = {number for _account, numbers in TRACK.calls for number in numbers}
		self.assertEqual(polled, {p.tracking_number for p in self.parcels(a) + self.parcels(b)})

	def test_events_are_ingested_per_parcel(self):
		name = self.labelled(count=2)
		self.make_due(name)
		first, second = self.parcel(name, 1), self.parcel(name, 2)
		TRACK.outcomes = [[event(first.tracking_number, P.IN_TRANSIT, -1)]]

		tracking.poll_due()

		self.assertEqual(frappe.db.get_value("Shipping Parcel", first.name, "status"), "IN_TRANSIT")
		second.reload()
		self.assertEqual(second.status, "CREATED")  # no events: only rescheduled
		self.assertGreater(get_datetime(second.next_poll_at), now_datetime())

	def test_batch_failure_is_isolated_and_backs_off(self):
		set_settings(tracking_batch_size=1)
		name = self.labelled(count=2)
		self.make_due(name)
		first, second = self.parcel(name, 1), self.parcel(name, 2)
		TRACK.outcomes = [
			CarrierTransientError("timeout"),
			lambda numbers: [event(numbers[0], P.HANDED_OVER, -1)],
		]

		tracking.poll_due()

		failed, polled = (first, second) if TRACK.calls[0][1] == [first.tracking_number] else (second, first)
		failed.reload()
		self.assertEqual((failed.status, failed.poll_attempts), ("CREATED", 1))
		self.assert_near(failed.next_poll_at, now_datetime() + timedelta(minutes=30))
		self.assertEqual(frappe.db.get_value("Shipping Parcel", polled.name, "status"), "HANDED_OVER")
		self.assertEqual([row.outcome for row in self.logs("tracking_poll")], ["Failure"])

	def test_back_off_grows_with_attempts(self):
		parcel = self.parcel(self.labelled())
		frappe.db.set_value("Shipping Parcel", parcel.name, "poll_attempts", 2)
		self.make_due(parcel.shipment)
		TRACK.outcomes = [CarrierTransientError("timeout")]
		tracking.poll_due()
		parcel.reload()
		self.assertEqual(parcel.poll_attempts, 3)
		self.assert_near(parcel.next_poll_at, now_datetime() + timedelta(minutes=90))

	def test_auth_failure_stops_the_account(self):
		set_settings(tracking_batch_size=1)
		a = self.labelled(count=2)
		b = self.labelled("fake_tracking_b")
		self.make_due(a, b)
		account_a = self.accounts["fake_tracking"]
		TRACK.outcomes = [CarrierAuthError("401")]  # the first call, whichever account it is

		tracking.poll_due()

		first_account = TRACK.calls[0][0]
		self.assertEqual([account for account, _numbers in TRACK.calls].count(first_account), 1)
		other = self.accounts["fake_tracking_b"] if first_account == account_a else account_a
		self.assertIn(other, [account for account, _numbers in TRACK.calls])
		self.assertEqual(len(self.logs("tracking_auth", carrier_account=first_account)), 1)
		self.assertEqual(
			frappe.db.count(
				"Notification Log", {"document_name": first_account, "for_user": SHIPPING_MANAGER}
			),
			1,
		)

		# The next run is logged no more than once per 6h.
		self.make_due(a, b)
		TRACK.outcomes = [CarrierAuthError("401")]
		tracking.poll_due()
		self.assertEqual(len(self.logs("tracking_auth", carrier_account=first_account)), 1)

	def test_only_due_trackable_parcels_are_polled(self):
		due = self.labelled()
		later = self.labelled()
		delivered = self.labelled()
		voided = self.labelled()
		opted_out = self.labelled("fake_tracking_b")
		push_only = self.labelled("fake_push_only")
		self.make_due(due, delivered, voided, opted_out, push_only)
		frappe.db.set_value(
			"Shipping Parcel", self.parcel(later).name, "next_poll_at", now_datetime() + timedelta(hours=1)
		)
		frappe.db.set_value("Shipping Parcel", self.parcel(delivered).name, "status", "DELIVERED")
		frappe.db.set_value("Shipping Parcel", self.parcel(voided).name, "voided", 1)
		frappe.db.set_value("Carrier Account", self.accounts["fake_tracking_b"], "tracking_enabled", 0)

		tracking.poll_due()

		self.assertEqual([numbers for _account, numbers in TRACK.calls], [[self.parcel(due).tracking_number]])

	def test_unknown_codes_are_logged_once(self):
		name = self.labelled()
		self.make_due(name)
		TRACK.notices = [Notice("test_notice", "27", "Unknown status code 27")]
		tracking.poll_due()
		self.make_due(name)
		tracking.poll_due()
		self.assertEqual(len(TRACK.calls), 2)
		logs = self.logs("test_notice")
		self.assertEqual(len(logs), 1)
		self.assertEqual(logs[0].carrier_account, self.accounts["fake_tracking"])

	def test_one_failing_parcel_does_not_stop_the_batch(self):
		name = self.labelled(count=2)
		self.make_due(name)
		first, second = self.parcel(name, 1), self.parcel(name, 2)
		TRACK.outcomes = [
			[
				event(first.tracking_number, P.HANDED_OVER, -1),
				event(second.tracking_number, P.HANDED_OVER, -1),
			]
		]
		real = tracking._ingest

		def flaky(parcel, events, source):
			if parcel == first.name:
				raise RuntimeError("boom")
			return real(parcel, events, source)

		with patch.object(tracking, "_ingest", side_effect=flaky):
			tracking.poll_due()

		self.assertEqual(frappe.db.get_value("Shipping Parcel", first.name, "poll_attempts"), 1)
		self.assertEqual(frappe.db.get_value("Shipping Parcel", second.name, "status"), "HANDED_OVER")
		self.assertEqual(len(self.logs("tracking_ingest", reference_name=first.name)), 1)


class TestManualRefresh(TrackingTestCase):
	def test_refresh_at_most_every_five_minutes(self):
		name = self.labelled()
		parcel = self.parcel(name)
		TRACK.outcomes = [[event(parcel.tracking_number, P.HANDED_OVER, -1)]]
		frappe.set_user(SHIPPING_USER)

		result = tracking.refresh_tracking(parcel=parcel.name)
		self.assertEqual((result["refreshed"], result["skipped"]), (1, 0))
		self.assertEqual(frappe.db.get_value("Shipping Parcel", parcel.name, "status"), "HANDED_OVER")

		again = tracking.refresh_tracking(shipment=name)
		self.assertEqual((again["refreshed"], again["skipped"]), (0, 1))
		self.assertEqual(len(TRACK.calls), 1)
		self.assertIn("5 minutes", again["message"])

	def test_refresh_a_shipment(self):
		name = self.labelled(count=2)
		frappe.set_user(SHIPPING_USER)
		result = tracking.refresh_tracking(shipment=name)
		self.assertEqual(result["refreshed"], 2)
		self.assertEqual(len(TRACK.calls[0][1]), 2)

	def test_needs_a_shipping_role(self):
		name = self.labelled()
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			tracking.refresh_tracking(shipment=name)
		self.assertEqual(TRACK.calls, [])

	def test_off_when_tracking_is_disabled(self):
		name = self.labelled()
		set_settings(tracking_enabled=0)
		with self.assertRaises(frappe.ValidationError):
			tracking.refresh_tracking(shipment=name)

	def test_carrier_error_is_a_message(self):
		name = self.labelled()
		TRACK.outcomes = [CarrierTransientError("timeout")]
		with self.assertRaisesRegex(frappe.ValidationError, "could not be reached"):
			tracking.refresh_tracking(shipment=name)
		self.assertEqual([row.outcome for row in self.logs("tracking_refresh")], ["Failure"])

	def test_timeline_events(self):
		name = self.labelled()
		parcel = self.parcel(name)
		tracking.ingest(
			parcel.name,
			[
				event(parcel.tracking_number, P.HANDED_OVER, -2),
				event(parcel.tracking_number, P.IN_TRANSIT, -1),
			],
		)
		frappe.set_user(SHIPPING_USER)
		rows = tracking.get_tracking_events(shipment=name)
		self.assertEqual([row.status for row in rows], ["IN_TRANSIT", "HANDED_OVER"])
		self.assertEqual(rows[0].tracking_number, parcel.tracking_number)
		self.assertEqual(len(tracking.get_tracking_events(parcel=parcel.name)), 2)
