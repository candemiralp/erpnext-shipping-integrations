import unittest
from datetime import datetime, timedelta, timezone

from shipping_integrations.shipping.core.enums import LabelStatus
from shipping_integrations.shipping.core.enums import ParcelStatus as S
from shipping_integrations.shipping.core.errors import InvalidTransition
from shipping_integrations.shipping.core.model import TrackingEvent
from shipping_integrations.shipping.core.status import (
	FINAL,
	LABEL_TRANSITIONS,
	PROGRESS,
	aggregate,
	apply_event,
	assert_transition,
)

T0 = datetime(2026, 11, 13, 9, 0, tzinfo=timezone.utc)


def event(status, minutes=0):
	return TrackingEvent("3S1", T0 + timedelta(minutes=minutes), status, "X", "raw", None)


class TestApplyEvent(unittest.TestCase):
	def test_normal_progression(self):
		current = S.CREATED
		for minute, status in enumerate(PROGRESS[1:]):
			current = apply_event(current, event(status, minute))
			self.assertEqual(current, status)

	def test_regression_ignored(self):
		self.assertIsNone(apply_event(S.OUT_FOR_DELIVERY, event(S.IN_TRANSIT)))
		self.assertIsNone(apply_event(S.AVAILABLE_FOR_PICKUP, event(S.OUT_FOR_DELIVERY)))

	def test_same_status_is_no_change(self):
		self.assertIsNone(apply_event(S.IN_TRANSIT, event(S.IN_TRANSIT)))

	def test_event_older_than_last_event_ignored(self):
		late = event(S.OUT_FOR_DELIVERY, minutes=10)
		self.assertIsNone(apply_event(S.EXCEPTION, late, last_event_at=T0 + timedelta(minutes=20)))
		self.assertEqual(
			apply_event(S.IN_TRANSIT, late, last_event_at=T0 + timedelta(minutes=10)), late.status
		)

	def test_late_in_transit_does_not_overwrite_delivered(self):
		self.assertIsNone(apply_event(S.DELIVERED, event(S.IN_TRANSIT)))

	def test_final_statuses_locked(self):
		for final in FINAL:
			for status in S:
				if (final, status) == (S.DELIVERED, S.RETURNED_TO_SENDER):
					continue
				with self.subTest(final=final, status=status):
					self.assertIsNone(apply_event(final, event(status)))

	def test_delivered_to_returned_to_sender_allowed(self):
		self.assertEqual(apply_event(S.DELIVERED, event(S.RETURNED_TO_SENDER)), S.RETURNED_TO_SENDER)

	def test_exception_from_any_non_final_status(self):
		for status in set(S) - FINAL - {S.EXCEPTION}:
			with self.subTest(status=status):
				self.assertEqual(apply_event(status, event(S.EXCEPTION)), S.EXCEPTION)

	def test_recovery_after_exception(self):
		self.assertEqual(apply_event(S.EXCEPTION, event(S.IN_TRANSIT)), S.IN_TRANSIT)
		self.assertEqual(apply_event(S.EXCEPTION, event(S.DELIVERED)), S.DELIVERED)

	def test_returned_or_cancelled_from_non_final(self):
		self.assertEqual(apply_event(S.IN_TRANSIT, event(S.RETURNED_TO_SENDER)), S.RETURNED_TO_SENDER)
		self.assertEqual(apply_event(S.PRE_ANNOUNCED, event(S.CANCELLED)), S.CANCELLED)


class TestLabelTransitions(unittest.TestCase):
	ALLOWED = {
		(LabelStatus.NOT_REQUESTED, LabelStatus.REQUESTED),
		(LabelStatus.REQUESTED, LabelStatus.LABELLED),
		(LabelStatus.REQUESTED, LabelStatus.FAILED),
		(LabelStatus.REQUESTED, LabelStatus.UNKNOWN),
		(LabelStatus.UNKNOWN, LabelStatus.LABELLED),
		(LabelStatus.UNKNOWN, LabelStatus.REQUESTED),
		(LabelStatus.UNKNOWN, LabelStatus.FAILED),
		(LabelStatus.UNKNOWN, LabelStatus.NOT_REQUESTED),
		(LabelStatus.FAILED, LabelStatus.REQUESTED),
		(LabelStatus.LABELLED, LabelStatus.VOIDED),
	}

	def test_table_matches_the_story(self):
		pairs = {(old, new) for old, targets in LABEL_TRANSITIONS.items() for new in targets}
		self.assertEqual(pairs, self.ALLOWED)
		self.assertEqual(set(LABEL_TRANSITIONS), set(LabelStatus))

	def test_every_allowed_pair_passes(self):
		for old, new in self.ALLOWED:
			with self.subTest(old=old, new=new):
				assert_transition(old, new)

	def test_forbidden_pairs_raise(self):
		for old, new in (
			(LabelStatus.NOT_REQUESTED, LabelStatus.LABELLED),
			(LabelStatus.LABELLED, LabelStatus.REQUESTED),
			(LabelStatus.LABELLED, LabelStatus.LABELLED),
			(LabelStatus.VOIDED, LabelStatus.REQUESTED),
			(LabelStatus.FAILED, LabelStatus.LABELLED),
			(LabelStatus.REQUESTED, LabelStatus.VOIDED),
		):
			with self.subTest(old=old, new=new), self.assertRaises(InvalidTransition):
				assert_transition(old, new)


class TestAggregate(unittest.TestCase):
	def test_least_advanced_parcel(self):
		self.assertEqual(aggregate([S.DELIVERED, S.IN_TRANSIT, S.OUT_FOR_DELIVERY]), S.IN_TRANSIT)

	def test_cancelled_parcels_ignored(self):
		self.assertEqual(aggregate([S.CANCELLED, S.DELIVERED]), S.DELIVERED)

	def test_exception_wins(self):
		self.assertEqual(aggregate([S.CREATED, S.EXCEPTION, S.DELIVERED]), S.EXCEPTION)

	def test_all_cancelled(self):
		self.assertEqual(aggregate([S.CANCELLED, S.CANCELLED]), S.CANCELLED)

	def test_returned_ranks_after_delivered(self):
		self.assertEqual(aggregate([S.RETURNED_TO_SENDER, S.DELIVERED]), S.DELIVERED)
		self.assertEqual(aggregate([S.RETURNED_TO_SENDER]), S.RETURNED_TO_SENDER)

	def test_empty_raises(self):
		with self.assertRaises(ValueError):
			aggregate([])
