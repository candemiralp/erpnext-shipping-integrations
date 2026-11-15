"""Tracking poll schedule (pure): when to ask the carrier again, and when to stop.

Times are naive, in the system timezone, as Frappe stores them.
"""

from datetime import date, datetime, time, timedelta

from .enums import ParcelStatus
from .status import FINAL

S = ParcelStatus

INTERVALS = {
	S.CREATED: timedelta(hours=4),
	S.PRE_ANNOUNCED: timedelta(hours=4),
	S.HANDED_OVER: timedelta(hours=2),
	S.IN_TRANSIT: timedelta(hours=2),
	S.EXCEPTION: timedelta(hours=2),
	S.OUT_FOR_DELIVERY: timedelta(hours=1),
	S.AVAILABLE_FOR_PICKUP: timedelta(hours=1),
}
# Not yet with the carrier: only polled in the daytime.
QUIET = frozenset({S.CREATED, S.PRE_ANNOUNCED})
DAY_START, DAY_END = time(8), time(22)

RETRY_STEP = timedelta(minutes=30)  # after a failed poll: attempts × 30 min ...
RETRY_MAX = timedelta(hours=4)  # ... at most 4h

STALLED_AFTER = timedelta(hours=72)
MOVING = frozenset({S.HANDED_OVER, S.IN_TRANSIT, S.OUT_FOR_DELIVERY})


def next_poll(
	status: ParcelStatus,
	labelled_at: datetime,
	now: datetime,
	attempts: int = 0,
	*,
	max_days: int,
	voided: bool = False,
	expires_on: date | None = None,
) -> datetime | None:
	"""When to poll the parcel next; None stops polling (final, voided, or older than `max_days`).
	`attempts` counts failed polls in a row: they back off instead of following the table.
	`expires_on`: a return label's last day. Unused after it (not yet with the carrier), it is no
	longer polled."""
	if voided or status in FINAL or now - labelled_at > timedelta(days=max_days):
		return None
	if expires_on and status in QUIET and now.date() > expires_on:
		return None
	if attempts > 0:
		return now + min(RETRY_STEP * attempts, RETRY_MAX)
	at = now + INTERVALS[status]
	if status in QUIET:
		at = _daytime(at)
	return at


def is_stalled(
	status: ParcelStatus, last_event_at: datetime | None, labelled_at: datetime, now: datetime
) -> bool:
	"""In transit, but no new event for 72h. Reported only; polling continues."""
	return status in MOVING and now - (last_event_at or labelled_at) > STALLED_AFTER


def _daytime(at: datetime) -> datetime:
	"""`at`, or the next 08:00 when `at` falls outside 08:00–22:00."""
	if at.time() < DAY_START:
		return datetime.combine(at.date(), DAY_START)
	if at.time() >= DAY_END:
		return datetime.combine(at.date() + timedelta(days=1), DAY_START)
	return at
