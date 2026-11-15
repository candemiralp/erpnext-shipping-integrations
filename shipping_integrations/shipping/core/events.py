"""Shipping events (pure): the schema-1 payload consumers receive, and the delivery retry schedule.

The payload is a public contract (README, story 11). Adding a field is allowed within schema 1;
removing or renaming one needs schema 2. It holds references, tracking data and status only: never
addresses or names.
"""

from collections.abc import Iterable, Mapping
from datetime import datetime, timedelta

SCHEMA = 1

EVENT_TYPES = (
	"label_created",
	"label_failed",
	"label_voided",
	"handed_over",
	"in_transit",
	"out_for_delivery",
	"available_for_pickup",
	"delivered",
	"exception",
	"returned_to_sender",
	"return_label_created",
	"return_in_transit",
	"return_delivered",
)
WILDCARD = "*"

FIELDS = (
	"schema",
	"id",
	"type",
	"occurred_at",
	"shipment",
	"is_return",
	"return_against",
	"parcel",
	"carrier",
	"tracking_number",
	"tracking_url",
	"status",
	"references",
)

# A failed delivery is tried again after these delays (the last one repeats) ...
BACKOFF = (
	timedelta(minutes=1),
	timedelta(minutes=5),
	timedelta(minutes=30),
	timedelta(hours=2),
	timedelta(hours=6),
)
MAX_ATTEMPTS = 8  # ... and is Dead after this many failed attempts.


class DeliverLater(Exception):
	"""Raised by a handler that can't act on the event yet: the outbox calls it again at `at` (naive,
	system time) without counting a failed attempt or logging anything."""

	def __init__(self, at: datetime):
		super().__init__(f"deliver again at {at.isoformat()}")
		self.at = at


def retry_delay(attempts: int) -> timedelta | None:
	"""The wait before the next attempt after `attempts` failed ones; None when the delivery is Dead."""
	if attempts < 1:
		raise ValueError(f"attempts must be 1 or more, not {attempts}")
	if attempts >= MAX_ATTEMPTS:
		return None
	return BACKOFF[min(attempts, len(BACKOFF)) - 1]


def handlers_for(hooks: Mapping[str, Iterable[str]] | None, type: str) -> list[str]:
	"""The handler paths for `type` and the wildcard, in hook order, each once."""
	hooks = hooks or {}
	paths = [*(hooks.get(type) or []), *(hooks.get(WILDCARD) or [])]
	return list(dict.fromkeys(path for path in paths if path))


def build_payload(
	*,
	id: str,
	type: str,
	occurred_at: datetime,
	shipment: Mapping,
	parcel: Mapping | None = None,
	delivery_notes: Iterable[str] = (),
	extra: Mapping | None = None,
) -> dict:
	"""The schema-1 payload of an event.

	`shipment`: name, is_return, return_against, reference, carrier, tracking_number, tracking_url,
	status. `parcel` (optional): name, carrier, tracking_number, tracking_url, status; its values win
	over the Shipment's. `extra` adds fields; it may not replace one of the schema."""
	if type not in EVENT_TYPES:
		raise ValueError(f"Unknown shipping event type {type!r}")
	if not id or not shipment.get("name"):
		raise ValueError("A shipping event needs an id and a Shipment")
	if occurred_at.tzinfo is None:
		raise ValueError("occurred_at must be timezone-aware")
	if clash := sorted(set(extra or {}) & set(FIELDS)):
		raise ValueError(f"extra may not replace schema fields: {', '.join(clash)}")

	parcel = parcel or {}

	def pick(key):
		return parcel.get(key) or shipment.get(key) or None

	return {
		"schema": SCHEMA,
		"id": id,
		"type": type,
		"occurred_at": occurred_at.isoformat(),
		"shipment": shipment["name"],
		"is_return": bool(shipment.get("is_return")),
		"return_against": shipment.get("return_against") or None,
		"parcel": parcel.get("name") or None,
		"carrier": pick("carrier"),
		"tracking_number": pick("tracking_number"),
		"tracking_url": pick("tracking_url"),
		"status": pick("status"),
		"references": {
			"delivery_notes": list(delivery_notes),
			"si_reference": shipment.get("reference") or None,
		},
		**(extra or {}),
	}
