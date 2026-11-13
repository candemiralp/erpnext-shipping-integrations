"""Status machine: parcel progress, label transitions and the shipment aggregate (pure)."""

from collections.abc import Iterable
from datetime import datetime

from .enums import LabelStatus, ParcelStatus
from .errors import InvalidTransition
from .model import TrackingEvent

PROGRESS = (
	ParcelStatus.CREATED,
	ParcelStatus.PRE_ANNOUNCED,
	ParcelStatus.HANDED_OVER,
	ParcelStatus.IN_TRANSIT,
	ParcelStatus.OUT_FOR_DELIVERY,
	ParcelStatus.AVAILABLE_FOR_PICKUP,
	ParcelStatus.DELIVERED,
)
FINAL = frozenset({ParcelStatus.DELIVERED, ParcelStatus.RETURNED_TO_SENDER, ParcelStatus.CANCELLED})

# Ends a parcel's journey from any non-final status, whatever its progress.
_TERMINAL_EVENTS = frozenset(
	{ParcelStatus.EXCEPTION, ParcelStatus.RETURNED_TO_SENDER, ParcelStatus.CANCELLED}
)

# For the aggregate only: a returned parcel is further along than a delivered one.
_AGGREGATE_RANK = {status: rank for rank, status in enumerate((*PROGRESS, ParcelStatus.RETURNED_TO_SENDER))}

LABEL_TRANSITIONS: dict[LabelStatus, frozenset[LabelStatus]] = {
	LabelStatus.NOT_REQUESTED: frozenset({LabelStatus.REQUESTED}),
	LabelStatus.REQUESTED: frozenset({LabelStatus.LABELLED, LabelStatus.FAILED, LabelStatus.UNKNOWN}),
	# → NOT_REQUESTED: the carrier has no such shipment, or a manager says it wasn't created (story 05).
	LabelStatus.UNKNOWN: frozenset(
		{LabelStatus.LABELLED, LabelStatus.REQUESTED, LabelStatus.FAILED, LabelStatus.NOT_REQUESTED}
	),
	LabelStatus.FAILED: frozenset({LabelStatus.REQUESTED}),
	LabelStatus.LABELLED: frozenset({LabelStatus.VOIDED}),
	LabelStatus.VOIDED: frozenset(),
}


def apply_event(
	current: ParcelStatus, event: TrackingEvent, *, last_event_at: datetime | None = None
) -> ParcelStatus | None:
	"""The parcel's new status after `event`, or None when the event changes nothing.

	Events arrive out of order: one older than `last_event_at` (the newest event applied so
	far) is ignored, and so is a step back in progress. Final statuses never change, except
	DELIVERED → RETURNED_TO_SENDER. EXCEPTION can happen from any non-final status, and any
	newer event moves the parcel on from it.
	"""
	new = event.status
	if new == current or (last_event_at is not None and event.occurred_at < last_event_at):
		return None
	if current in FINAL:
		return new if (current, new) == (ParcelStatus.DELIVERED, ParcelStatus.RETURNED_TO_SENDER) else None
	if new in _TERMINAL_EVENTS or current == ParcelStatus.EXCEPTION:
		return new
	return new if PROGRESS.index(new) > PROGRESS.index(current) else None


def assert_transition(old: LabelStatus, new: LabelStatus) -> None:
	if new not in LABEL_TRANSITIONS[old]:
		raise InvalidTransition(old, new)


def aggregate(parcel_statuses: Iterable[ParcelStatus]) -> ParcelStatus:
	"""A shipment's status: its least advanced non-cancelled parcel; any EXCEPTION wins."""
	statuses = list(parcel_statuses)
	if not statuses:
		raise ValueError("aggregate needs at least one parcel status")
	active = [s for s in statuses if s != ParcelStatus.CANCELLED]
	if not active:
		return ParcelStatus.CANCELLED
	if ParcelStatus.EXCEPTION in active:
		return ParcelStatus.EXCEPTION
	return min(active, key=_AGGREGATE_RANK.__getitem__)
