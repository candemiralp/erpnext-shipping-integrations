"""The carrier adapter contract. Adapters are pure: an `AccountConfig` and an HTTP client in,
domain objects out. DHL (phase 2) must fit this contract without core changes."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import timedelta
from typing import TYPE_CHECKING, Any, ClassVar, Protocol

from .enums import Direction, LabelFormat, ServiceLevel
from .errors import CapabilityError
from .model import AccountConfig, LabelResult, Notice, ShipmentRequest, TrackingEvent

if TYPE_CHECKING:
	from ..http.auth import AuthStrategy, TokenCache


@dataclass(frozen=True)
class Capabilities:
	directions: frozenset[Direction]
	multi_parcel: bool
	void: bool  # carrier-side cancel exists
	reserve_tracking_numbers: bool  # can we get barcodes before the label?
	find_by_reference: bool  # can we look up a shipment by our reference?
	tracking_pull: bool
	tracking_push: bool
	return_in_box: bool
	label_formats: frozenset[LabelFormat]
	required_credentials: frozenset[str]  # Carrier Account fields that must be filled
	# Returns: share a return code with the customer only this long after it was created (ADR-018).
	return_code_delay: timedelta = timedelta(0)


class CarrierAdapter(Protocol):
	code: str  # "postnl", "external", later "dhl"
	title: str | None  # display name (Shipment.carrier); None → code
	capabilities: Capabilities
	notices: list[Notice]  # non-fatal problems of the calls so far (unknown codes, skipped entries)

	@classmethod
	def make_auth(
		cls, account: AccountConfig, *, cache: "TokenCache", session: Any
	) -> "AuthStrategy | None": ...

	@classmethod
	def parse_error(cls, response: Any) -> list[str]: ...

	def ping(self, account: AccountConfig) -> None: ...

	def available_services(
		self, account: AccountConfig, *, origin: str, destination: str, direction: Direction
	) -> frozenset[ServiceLevel]: ...

	def validate(self, account: AccountConfig, request: ShipmentRequest) -> list[str]: ...

	def reserve_tracking_numbers(
		self, account: AccountConfig, request: ShipmentRequest, count: int
	) -> tuple[str, ...]: ...

	def create_labels(self, account: AccountConfig, request: ShipmentRequest) -> LabelResult: ...

	def find_by_reference(self, account: AccountConfig, reference: str) -> LabelResult | None: ...

	def void(self, account: AccountConfig, tracking_number: str) -> None: ...

	def fetch_tracking(
		self, account: AccountConfig, tracking_numbers: Sequence[str]
	) -> list[TrackingEvent]: ...

	def verify_webhook(self, account: AccountConfig, headers: Mapping[str, str], body: bytes) -> bool: ...

	def parse_webhook(self, account: AccountConfig, body: bytes) -> list[TrackingEvent]: ...

	def tracking_url(
		self, account: AccountConfig, tracking_number: str, postal_code: str, country: str
	) -> str | None: ...


class BaseAdapter:
	"""Defaults for every adapter: capability-gated methods raise `CapabilityError`, so an
	adapter implements only what it supports. `validate` holds the generic capability checks;
	adapters extend it with `super().validate(...)`."""

	code: ClassVar[str]
	title: ClassVar[str | None] = None  # display name; `display_name()` falls back to the code
	capabilities: ClassVar[Capabilities]

	def __init__(self, http: Any):
		self.http = http
		# Non-fatal problems of this adapter's calls; services log each once and clear the list.
		self.notices: list[Notice] = []

	@classmethod
	def display_name(cls) -> str:
		return cls.title or cls.code

	def __repr__(self) -> str:
		return f"<{type(self).__name__} code={self.code!r}>"

	@classmethod
	def make_auth(cls, account: AccountConfig, *, cache: "TokenCache", session: Any) -> "AuthStrategy | None":
		"""The auth strategy for this carrier (`shipping/http/auth.py`); None when it needs none.

		`cache` is the account's token cache slot, `session` the HTTP session for token calls.
		"""
		return None

	@classmethod
	def parse_error(cls, response: Any) -> list[str]:
		"""Human-readable violations from a 400/422 response. Empty: the client uses a generic one."""
		return []

	def ping(self, account: AccountConfig) -> None:
		"""One cheap authenticated read for **Test connection**. Optional: the default does
		nothing, so the check is the authentication alone."""

	def available_services(
		self, account: AccountConfig, *, origin: str, destination: str, direction: Direction
	) -> frozenset[ServiceLevel]:
		"""Services on this route; an empty set when the carrier doesn't serve it."""
		raise NotImplementedError(f"{type(self).__name__} must implement available_services")

	def validate(self, account: AccountConfig, request: ShipmentRequest) -> list[str]:
		caps = self.capabilities
		if request.direction not in caps.directions:
			return [f"Carrier {self.code} does not support {request.direction.value} shipments"]

		violations = []
		if len(request.parcels) > 1 and not caps.multi_parcel:
			violations.append(f"Carrier {self.code} takes one parcel per shipment")
		if request.label_format not in caps.label_formats:
			violations.append(
				f"Carrier {self.code} does not support label format {request.label_format.value}"
			)
		if request.reserved_tracking_numbers and not caps.reserve_tracking_numbers:
			violations.append(f"Carrier {self.code} does not accept reserved tracking numbers")

		origin, destination = request.sender.country, request.receiver.country
		available = self.available_services(
			account, origin=origin, destination=destination, direction=request.direction
		)
		if not available:
			violations.append(
				f"Carrier {self.code} does not ship {request.direction.value} from {origin} to {destination}"
			)
		elif unsupported := request.services - available:
			names = ", ".join(sorted(s.value for s in unsupported))
			violations.append(f"Not available with {self.code} from {origin} to {destination}: {names}")
		return violations

	def reserve_tracking_numbers(
		self, account: AccountConfig, request: ShipmentRequest, count: int
	) -> tuple[str, ...]:
		raise self._unsupported("reserve_tracking_numbers")

	def create_labels(self, account: AccountConfig, request: ShipmentRequest) -> LabelResult:
		raise self._unsupported("create_labels")

	def find_by_reference(self, account: AccountConfig, reference: str) -> LabelResult | None:
		raise self._unsupported("find_by_reference")

	def void(self, account: AccountConfig, tracking_number: str) -> None:
		raise self._unsupported("void")

	def fetch_tracking(self, account: AccountConfig, tracking_numbers: Sequence[str]) -> list[TrackingEvent]:
		raise self._unsupported("fetch_tracking")

	def verify_webhook(self, account: AccountConfig, headers: Mapping[str, str], body: bytes) -> bool:
		raise self._unsupported("verify_webhook")

	def parse_webhook(self, account: AccountConfig, body: bytes) -> list[TrackingEvent]:
		raise self._unsupported("parse_webhook")

	def tracking_url(
		self, account: AccountConfig, tracking_number: str, postal_code: str, country: str
	) -> str | None:
		"""The public track & trace page, or None when the carrier has none."""
		return None

	def _unsupported(self, operation: str) -> CapabilityError:
		return CapabilityError(
			f"Carrier {self.code} does not support {operation}",
			details={"carrier": self.code, "operation": operation},
		)
