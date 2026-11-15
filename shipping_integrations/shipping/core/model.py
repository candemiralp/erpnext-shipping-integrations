"""Carrier-neutral domain objects. A constructed object is valid: `__post_init__` raises
`ShippingValidationError` listing every violation of that object."""

import hashlib
import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
from types import MappingProxyType

from .enums import Direction, Environment, LabelFormat, ParcelStatus, ServiceLevel
from .errors import ShippingValidationError

_COUNTRY = re.compile(r"[A-Z]{2}")
_DIGITS = re.compile(r"[0-9]+")


def _raise_if(violations: list[str]) -> None:
	if violations:
		raise ShippingValidationError(violations)


def _blank(value: str | None) -> bool:
	return not (value and value.strip())


@dataclass(frozen=True)
class Address:
	name: str  # person
	company: str | None
	street: str
	house_number: str  # digits only, e.g. "12"
	house_number_addition: str | None  # "a", "bis", "-3"
	postal_code: str
	city: str
	country: str  # ISO 3166-1 alpha-2, upper case
	email: str | None
	phone: str | None

	def __post_init__(self):
		object.__setattr__(self, "country", (self.country or "").strip().upper())
		violations = [
			f"Address {label} is required"
			for label, value in (
				("name", self.name),
				("street", self.street),
				("postal code", self.postal_code),
				("city", self.city),
			)
			if _blank(value)
		]
		if not _DIGITS.fullmatch(self.house_number or ""):
			violations.append("Address house number must contain digits only")
		if not _COUNTRY.fullmatch(self.country):
			violations.append(f"Address country must be an ISO 3166-1 alpha-2 code (got {self.country!r})")
		_raise_if(violations)


@dataclass(frozen=True)
class Parcel:
	index: int  # 1..n inside the shipment
	weight_kg: Decimal
	length_cm: Decimal | None
	width_cm: Decimal | None
	height_cm: Decimal | None

	def __post_init__(self):
		violations = []
		if self.index < 1:
			violations.append(f"Parcel index must be 1 or more (got {self.index})")
		if self.weight_kg is None or self.weight_kg <= 0:
			violations.append(f"Parcel {self.index}: weight must be more than 0 kg")
		for label, value in (
			("length", self.length_cm),
			("width", self.width_cm),
			("height", self.height_cm),
		):
			if value is not None and value <= 0:
				violations.append(f"Parcel {self.index}: {label} must be more than 0 cm")
		_raise_if(violations)


@dataclass(frozen=True)
class ShipmentRequest:
	reference: str  # our stable reference, sent to the carrier (Shipment name)
	direction: Direction
	sender: Address
	receiver: Address
	parcels: tuple[Parcel, ...]
	service: ServiceLevel
	options: frozenset[ServiceLevel]  # extra options on top of service
	label_format: LabelFormat
	insured_value: Decimal | None
	reserved_tracking_numbers: tuple[str, ...] = ()  # see story 05/06

	def __post_init__(self):
		object.__setattr__(self, "parcels", tuple(self.parcels))
		object.__setattr__(self, "options", frozenset(self.options))
		object.__setattr__(self, "reserved_tracking_numbers", tuple(self.reserved_tracking_numbers))

		violations = []
		if _blank(self.reference):
			violations.append("Shipment reference is required")
		if not self.parcels:
			violations.append("A shipment needs at least one parcel")
		elif [p.index for p in self.parcels] != list(range(1, len(self.parcels) + 1)):
			violations.append("Parcel indexes must be 1..n in order")
		if self.insured_value is not None and self.insured_value < 0:
			violations.append("Insured value can't be negative")
		if ServiceLevel.INSURED in self.services and not (self.insured_value and self.insured_value > 0):
			violations.append("INSURED needs an insured value of more than 0")
		if self.reserved_tracking_numbers and len(self.reserved_tracking_numbers) != len(self.parcels):
			violations.append("Reserve exactly one tracking number per parcel")
		_raise_if(violations)

	@property
	def services(self) -> frozenset[ServiceLevel]:
		"""The service plus every option."""
		return self.options | {self.service}


@dataclass(frozen=True)
class ParcelLabel:
	index: int
	tracking_number: str
	label: bytes  # PDF bytes
	label_format: LabelFormat
	carrier_label_id: str | None
	tracking_url: str | None
	return_code: str | None = None  # returns: QR/ID the customer shows
	return_code_label: bytes | None = None  # returns: the carrier's printable code (PDF), if any
	expires_on: date | None = None
	partner_tracking_number: str | None = None  # cross-border: the last-mile partner's number


@dataclass(frozen=True)
class LabelResult:
	carrier_shipment_id: str | None
	parcels: tuple[ParcelLabel, ...]
	raw_reference: str | None


@dataclass(frozen=True)
class TrackingEvent:
	tracking_number: str
	occurred_at: datetime  # tz-aware
	status: ParcelStatus
	raw_code: str
	raw_description: str
	location: str | None
	partner_tracking_number: str | None = None
	# The status when the parcel is a return shipment coming to us, if it differs from `status`:
	# e.g. "return shipment delivered" is a delivery to us, not a return to the sender (ADR-018).
	return_status: ParcelStatus | None = None

	def __post_init__(self):
		if self.occurred_at.utcoffset() is None:
			raise ValueError(f"TrackingEvent for {self.tracking_number} needs a tz-aware occurred_at")

	def dedupe_key(self, carrier: str) -> str:
		"""The event's natural key. The time is taken in UTC, so the same event reported with
		another offset (poll vs. webhook) has the same key."""
		at = self.occurred_at.astimezone(timezone.utc).isoformat()
		raw = "\x1f".join((carrier, self.tracking_number, self.raw_code, at))
		return hashlib.sha256(raw.encode()).hexdigest()


@dataclass(frozen=True)
class Notice:
	"""A non-fatal problem an adapter met (unknown code, skipped entry). Services log it once per
	(kind, key), so the adapter itself stays pure."""

	kind: str
	key: str
	message: str


@dataclass(frozen=True, repr=False)
class AccountConfig:
	"""One Carrier Account as adapters see it. Built by services; never logged."""

	name: str  # Carrier Account name
	carrier: str  # adapter code
	environment: Environment
	credentials: Mapping[str, str]  # client_id, client_secret, api_key, webhook_secret, ...
	customer_codes: Mapping[str, str] = field(default_factory=dict)  # customer_code, customer_number, ...
	label_format: LabelFormat = LabelFormat.PDF_A6_PORTRAIT
	product_map: Mapping[tuple[Direction, str, ServiceLevel], str] = field(default_factory=dict)

	def __post_init__(self):
		for name in ("credentials", "customer_codes", "product_map"):
			object.__setattr__(self, name, MappingProxyType(dict(getattr(self, name))))

	def __repr__(self) -> str:
		masked = {key: "***" for key in self.credentials}
		return (
			f"AccountConfig(name={self.name!r}, carrier={self.carrier!r}, "
			f"environment={self.environment.value}, credentials={masked}, "
			f"customer_codes={dict(self.customer_codes)}, label_format={self.label_format.value}, "
			f"product_map={len(self.product_map)} entries)"
		)
