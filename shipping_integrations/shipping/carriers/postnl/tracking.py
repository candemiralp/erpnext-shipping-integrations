"""PostNL tracking through Shippingstatus v2 (ADR-014). There is no v4 status API yet and no batch call:
one GET per barcode, with `detail=true` so the history comes along.

The status codes (`Status`, `OldStatus[]`) carry the progress. Events (`Event[]`) are read only to
tell a return to the sender from a delivery: both end in status code 11. Each event also says what it
means for a return shipment coming to us (`return_status`, ADR-018): there, "return shipment delivered"
is the arrival.
"""

from collections.abc import Sequence
from datetime import datetime
from typing import Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

from ...core.enums import ParcelStatus
from ...core.errors import CarrierNotFoundError, CarrierServerError
from ...core.model import AccountConfig, Notice, TrackingEvent
from . import mapping

TIMEZONE = ZoneInfo("Europe/Amsterdam")  # PostNL's timestamps carry no offset
# The sandbox adds fractions of a second ("14-11-2026 15:13:58.47"), which the docs don't show.
_TIMESTAMP_FORMATS = (
	"%d-%m-%Y %H:%M:%S.%f",
	"%d-%m-%Y %H:%M:%S",
	"%Y-%m-%dT%H:%M:%S.%f",
	"%Y-%m-%dT%H:%M:%S",
)
QUERY = {"detail": "true", "language": "EN"}


def fetch_tracking(adapter, account: AccountConfig, tracking_numbers: Sequence[str]) -> list[TrackingEvent]:
	events = []
	for number in dict.fromkeys(tracking_numbers):
		url = mapping.BASE_URLS[account.environment] + mapping.STATUS_PATH.format(
			barcode=quote(number, safe="")
		)
		try:
			response = adapter.http.request(
				"GET", url, params=QUERY, operation="fetch_tracking", idempotent=True
			)
		except CarrierNotFoundError:
			continue  # not at PostNL (yet): no events; the parcel is polled again later
		try:
			payload = response.json()
		except ValueError:
			raise CarrierServerError(
				"fetch_tracking: PostNL returned a response that is not JSON",
				details={"operation": "fetch_tracking", "barcode": number},
			) from None
		events += events_from_status(number, payload, adapter.notices)
	return events


def events_from_status(barcode: str, payload: Any, notices: list[Notice]) -> list[TrackingEvent]:
	"""The tracking events in one Shippingstatus response. Malformed entries and unknown codes are
	reported in `notices`; nothing here raises on a single bad entry."""
	shipment = _shipment(payload, barcode)
	if shipment is None:
		# "Not found" (yet) comes back as a 200 with warnings and no status.
		return []

	# The status API has no partner barcode; the label response carries it (Parcel EU, ADR-014).
	statuses = [s for s in [*_list(shipment.get("OldStatus")), shipment.get("Status")] if isinstance(s, dict)]
	raw_events = [e for e in _list(shipment.get("Event")) if isinstance(e, dict)]

	returned_since = _first(raw_events, mapping.RETURN_EVENTS)
	going_back_since = _first(raw_events, mapping.GOING_BACK_EVENTS)  # for return shipments

	events = []
	for entry in statuses:
		code, at = _text(entry.get("StatusCode")), _time(entry)
		if not code or at is None:
			notices.append(_malformed(barcode, entry, "status"))
			continue
		status, known = mapping.parcel_status(code, _text(entry.get("PhaseCode")))
		if not known:
			notices.append(
				Notice(
					"postnl_status",
					code,
					f"Unknown PostNL status code {code} ({entry.get('StatusDescription')!r}, phase "
					f"{entry.get('PhaseCode')!r}) on {barcode}, mapped to {status.value}",
				)
			)
		if status is None:
			continue
		return_status = status
		if status == ParcelStatus.DELIVERED:
			status = _delivered(at, returned_since)  # or delivered back to the sender
			return_status = _delivered(at, going_back_since)
		events.append(_event(barcode, at, status, code, entry.get("StatusDescription"), None, return_status))

	for entry in raw_events:
		code = _text(entry.get("Code"))
		if code not in mapping.RETURNED_EVENTS:
			continue
		at = _time(entry)
		if at is None:
			notices.append(_malformed(barcode, entry, "event"))
			continue
		events.append(
			_event(
				barcode,
				at,
				ParcelStatus.RETURNED_TO_SENDER,
				code,
				entry.get("Description"),
				entry.get("LocationCode"),
				_delivered(at, going_back_since),  # a return shipment: arrived with us
			)
		)
	# The sandbox repeats the current status in OldStatus: keep each (code, time) once.
	unique = list({(event.raw_code, event.occurred_at): event for event in events}.values())
	return sorted(unique, key=lambda event: event.occurred_at)  # stable: on a tie, events follow statuses


def _shipment(payload: Any, barcode: str) -> dict | None:
	"""The entry of `barcode`. For a multicollo shipment PostNL lists every parcel of it, in no
	particular order, whichever barcode was asked (seen in the sandbox): match on `Barcode`."""
	if not isinstance(payload, dict):
		return None
	for key in ("CompleteStatus", "CurrentStatus"):
		block = payload.get(key)
		shipment = block.get("Shipment") if isinstance(block, dict) else None
		entries = [entry for entry in _list(shipment) if isinstance(entry, dict)]
		if not entries:
			continue
		for entry in entries:
			if _text(entry.get("Barcode")) == barcode:
				return entry
		if len(entries) == 1 and not _text(entries[0].get("Barcode")):
			return entries[0]
		return None  # another parcel's status is never taken for this one
	return None


def _list(value: Any) -> list:
	if isinstance(value, list):
		return value
	return [value] if value else []


def _text(value: Any) -> str:
	"""A field as text. PostNL sends an empty value as `{}`, not null."""
	return str(value).strip() if isinstance(value, str | int | float) else ""


def _time(entry: dict) -> datetime | None:
	raw = _text(entry.get("TimeStamp")) or _text(entry.get("Timestamp"))
	for fmt in _TIMESTAMP_FORMATS:
		try:
			return datetime.strptime(raw, fmt).replace(tzinfo=TIMEZONE)
		except ValueError:
			continue
	return None


def _first(raw_events: list[dict], codes: frozenset[str]) -> datetime | None:
	"""The time of the earliest event with one of `codes`."""
	times = (at for e in raw_events if _text(e.get("Code")) in codes and (at := _time(e)) is not None)
	return min(times, default=None)


def _delivered(at: datetime, back_since: datetime | None) -> ParcelStatus:
	"""A delivery at `at`: back at the sender once the parcel was on its way back, else DELIVERED."""
	if back_since is not None and at >= back_since:
		return ParcelStatus.RETURNED_TO_SENDER
	return ParcelStatus.DELIVERED


def _event(barcode, at, status, code, description, location, return_status=None) -> TrackingEvent:
	return TrackingEvent(
		tracking_number=barcode,
		occurred_at=at,
		status=status,
		raw_code=code,
		raw_description=_text(description),
		location=_text(location) or None,
		return_status=return_status if return_status != status else None,
	)


def _malformed(barcode: str, entry: dict, what: str) -> Notice:
	return Notice(
		"postnl_tracking_malformed",
		barcode,
		f"Skipped a PostNL {what} entry for {barcode} without a code or a readable time: {_brief(entry)}",
	)


def _brief(entry: dict) -> str:
	keys = ("StatusCode", "Code", "TimeStamp", "Timestamp")
	return ", ".join(f"{key}={entry.get(key)!r}" for key in keys if key in entry) or "{}"
