import unittest
from datetime import datetime, timedelta

from shipping_integrations.shipping.core.enums import ParcelStatus as S
from shipping_integrations.shipping.core.schedule import is_stalled, next_poll
from shipping_integrations.shipping.core.status import FINAL

NOW = datetime(2026, 11, 14, 12, 0)
LABELLED = NOW - timedelta(days=1)


def poll(status, now=NOW, attempts=0, *, labelled_at=LABELLED, max_days=30, voided=False, expires_on=None):
	return next_poll(
		status, labelled_at, now, attempts, max_days=max_days, voided=voided, expires_on=expires_on
	)


class TestNextPoll(unittest.TestCase):
	def test_table(self):
		table = {
			S.CREATED: timedelta(hours=4),
			S.PRE_ANNOUNCED: timedelta(hours=4),
			S.HANDED_OVER: timedelta(hours=2),
			S.IN_TRANSIT: timedelta(hours=2),
			S.EXCEPTION: timedelta(hours=2),
			S.OUT_FOR_DELIVERY: timedelta(hours=1),
			S.AVAILABLE_FOR_PICKUP: timedelta(hours=1),
		}
		self.assertEqual(set(table) | FINAL, set(S), "every status has a rule")
		for status, interval in table.items():
			with self.subTest(status=status):
				self.assertEqual(poll(status), NOW + interval)

	def test_final_statuses_stop_polling(self):
		for status in FINAL:
			with self.subTest(status=status):
				self.assertIsNone(poll(status))

	def test_voided_stops_polling(self):
		self.assertIsNone(poll(S.IN_TRANSIT, voided=True))

	def test_older_than_max_days_stops_polling(self):
		self.assertIsNone(poll(S.IN_TRANSIT, labelled_at=NOW - timedelta(days=31)))
		self.assertIsNotNone(poll(S.IN_TRANSIT, labelled_at=NOW - timedelta(days=30)))
		self.assertIsNone(poll(S.IN_TRANSIT, labelled_at=NOW - timedelta(days=3), max_days=2))

	def test_quiet_hours_for_parcels_not_yet_with_the_carrier(self):
		evening = datetime(2026, 11, 14, 19, 0)  # +4h = 23:00 → next day 08:00
		self.assertEqual(poll(S.CREATED, evening), datetime(2026, 11, 15, 8, 0))
		night = datetime(2026, 11, 14, 1, 30)  # +4h = 05:30 → 08:00 the same day
		self.assertEqual(poll(S.PRE_ANNOUNCED, night), datetime(2026, 11, 14, 8, 0))
		late_afternoon = datetime(2026, 11, 14, 17, 59)  # +4h = 21:59, still daytime
		self.assertEqual(poll(S.CREATED, late_afternoon), datetime(2026, 11, 14, 21, 59))
		self.assertEqual(poll(S.CREATED, datetime(2026, 11, 14, 18, 0)), datetime(2026, 11, 15, 8, 0))

	def test_quiet_hours_only_before_handover(self):
		evening = datetime(2026, 11, 14, 21, 0)
		self.assertEqual(poll(S.IN_TRANSIT, evening), evening + timedelta(hours=2))
		self.assertEqual(poll(S.OUT_FOR_DELIVERY, evening), evening + timedelta(hours=1))

	def test_failed_polls_back_off_up_to_four_hours(self):
		self.assertEqual(poll(S.IN_TRANSIT, attempts=1), NOW + timedelta(minutes=30))
		self.assertEqual(poll(S.IN_TRANSIT, attempts=3), NOW + timedelta(minutes=90))
		self.assertEqual(poll(S.OUT_FOR_DELIVERY, attempts=8), NOW + timedelta(hours=4))
		self.assertEqual(poll(S.IN_TRANSIT, attempts=20), NOW + timedelta(hours=4))

	def test_back_off_still_stops_for_final_and_old_parcels(self):
		self.assertIsNone(poll(S.DELIVERED, attempts=2))
		self.assertIsNone(poll(S.IN_TRANSIT, attempts=2, labelled_at=NOW - timedelta(days=40)))

	def test_unused_return_label_stops_after_its_expiry(self):
		today, yesterday = NOW.date(), NOW.date() - timedelta(days=1)
		for status in (S.CREATED, S.PRE_ANNOUNCED):
			with self.subTest(status=status):
				self.assertIsNone(poll(status, expires_on=yesterday))
				self.assertIsNotNone(poll(status, expires_on=today), "polled through its last day")
				self.assertIsNone(poll(status, attempts=2, expires_on=yesterday))
		# Once the carrier has it, the parcel is tracked until it arrives (or max_days).
		self.assertEqual(poll(S.IN_TRANSIT, expires_on=yesterday), NOW + timedelta(hours=2))

	def test_never_more_often_than_hourly(self):
		for status in set(S) - FINAL:
			with self.subTest(status=status):
				self.assertGreaterEqual(poll(status) - NOW, timedelta(hours=1))


class TestStalled(unittest.TestCase):
	def test_no_event_for_72h_in_transit(self):
		last = NOW - timedelta(hours=73)
		for status in (S.HANDED_OVER, S.IN_TRANSIT, S.OUT_FOR_DELIVERY):
			with self.subTest(status=status):
				self.assertTrue(is_stalled(status, last, LABELLED, NOW))

	def test_recent_event_is_not_stalled(self):
		self.assertFalse(is_stalled(S.IN_TRANSIT, NOW - timedelta(hours=71), LABELLED, NOW))

	def test_labelled_at_when_no_event_yet(self):
		self.assertTrue(is_stalled(S.HANDED_OVER, None, NOW - timedelta(days=4), NOW))
		self.assertFalse(is_stalled(S.HANDED_OVER, None, NOW - timedelta(days=2), NOW))

	def test_other_statuses_never_stall(self):
		old = NOW - timedelta(days=10)
		for status in set(S) - {S.HANDED_OVER, S.IN_TRANSIT, S.OUT_FOR_DELIVERY}:
			with self.subTest(status=status):
				self.assertFalse(is_stalled(status, old, old, NOW))
