"""PostNL tracking through Shippingstatus v2 (ADR-014). There is no v4 status API yet and no batch call:
one GET per barcode, with `detail=true` so the history comes along.

The status codes (`Status`, `OldStatus[]`) carry the progress. Events (`Event[]`) are read only to
tell a return to the sender from a delivery: both end in status code 11.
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
_TIMESTAMP_FORMATS = ("%d-%m-%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S")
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
	shipment = _shipment(payload)
	if shipment is None:
		# "Not found" (yet) comes back as a 200 with warnings and no status.
		return []

	# The status API has no partner barcode; the label response carries it (Parcel EU, ADR-014).
	statuses = [s for s in [*_list(shipment.get("OldStatus")), shipment.get("Status")] if isinstance(s, dict)]
	raw_events = [e for e in _list(shipment.get("Event")) if isinstance(e, dict)]

	returned_since = min(
		(at for e in raw_events if e.get("Code") in mapping.RETURN_EVENTS and (at := _time(e)) is not None),
		default=None,
	)

	events = []
	for entry in statuses:
		code, at = str(entry.get("StatusCode") or "").strip(), _time(entry)
		if not code or at is None:
			notices.append(_malformed(barcode, entry, "status"))
			continue
		status, known = mapping.parcel_status(code, str(entry.get("PhaseCode") or "").strip())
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
		if status == ParcelStatus.DELIVERED and returned_since is not None and at >= returned_since:
			status = ParcelStatus.RETURNED_TO_SENDER  # delivered back to the sender
		events.append(_event(barcode, at, status, code, entry.get("StatusDescription"), None))

	for entry in raw_events:
		code = str(entry.get("Code") or "").strip()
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
			)
		)
	return sorted(events, key=lambda event: event.occurred_at)  # stable: on a tie, events follow statuses


def _shipment(payload: Any) -> dict | None:
	if not isinstance(payload, dict):
		return None
	for key in ("CompleteStatus", "CurrentStatus"):
		block = payload.get(key)
		shipment = block.get("Shipment") if isinstance(block, dict) else None
		if isinstance(shipment, list):  # one barcode, but PostNL may wrap it in a list
			shipment = next((s for s in shipment if isinstance(s, dict)), None)
		if isinstance(shipment, dict):
			return shipment
	return None


def _list(value: Any) -> list:
	if isinstance(value, list):
		return value
	return [value] if value else []


def _time(entry: dict) -> datetime | None:
	raw = str(entry.get("TimeStamp") or entry.get("Timestamp") or "").strip()
	for fmt in _TIMESTAMP_FORMATS:
		try:
			return datetime.strptime(raw, fmt).replace(tzinfo=TIMEZONE)
		except ValueError:
			continue
	return None


def _event(barcode, at, status, code, description, location) -> TrackingEvent:
	return TrackingEvent(
		tracking_number=barcode,
		occurred_at=at,
		status=status,
		raw_code=code,
		raw_description=str(description or "").strip(),
		location=str(location).strip() if location else None,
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
