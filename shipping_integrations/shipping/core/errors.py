"""Error taxonomy (overview §3.1). Every error carries `.details` (a dict for logs)."""

from collections.abc import Mapping, Sequence
from typing import Any


class ShippingError(Exception):
	def __init__(self, message: str = "", *, details: Mapping[str, Any] | None = None):
		super().__init__(message)
		self.message = message or type(self).__name__
		self.details: dict[str, Any] = dict(details or {})

	def __str__(self) -> str:
		return self.message


class _ViolationsError(ShippingError):
	"""An error that lists every violation found, not just the first."""

	def __init__(self, violations: Sequence[str], *, details: Mapping[str, Any] | None = None):
		self.violations = tuple(violations)
		if not self.violations:
			raise ValueError(f"{type(self).__name__} needs at least one violation")
		super().__init__(
			"; ".join(self.violations), details={**(details or {}), "violations": list(self.violations)}
		)


class CarrierTransientError(ShippingError):
	"""Connect error, 502/503/504, timeout. Retry, unless `ambiguous` (the carrier may have acted)."""

	def __init__(
		self, message: str = "", *, ambiguous: bool = False, details: Mapping[str, Any] | None = None
	):
		super().__init__(message, details={**(details or {}), "ambiguous": ambiguous})
		self.ambiguous = ambiguous


class CarrierRateLimitError(ShippingError):
	"""429 or our own rate limit. Retry after `retry_after` seconds when known."""

	def __init__(
		self,
		message: str = "",
		*,
		retry_after: float | None = None,
		details: Mapping[str, Any] | None = None,
	):
		super().__init__(message, details={**(details or {}), "retry_after": retry_after})
		self.retry_after = retry_after


class CarrierAuthError(ShippingError):
	"""Invalid credentials, 401 after one refresh, 403. Not retried."""


class CarrierValidationError(_ViolationsError):
	"""400/422 from the carrier. A data fix is needed."""


class CarrierNotFoundError(ShippingError):
	"""404. The caller decides what it means."""


class CarrierServerError(ShippingError):
	"""Other 5xx, or an unparseable 2xx. Retried a limited number of times."""


class ShippingValidationError(_ViolationsError):
	"""Our own pre-flight check failed (address, weight, service)."""


class CapabilityError(ShippingError):
	"""The carrier, account or destination doesn't support the request."""


class InvalidTransition(ShippingError):
	"""A status change the status machine doesn't allow. Always a bug."""

	def __init__(self, old: Any, new: Any):
		kind = type(new).__name__
		super().__init__(
			f"{kind} {_value(old)} → {_value(new)} is not allowed",
			details={"kind": kind, "from": _value(old), "to": _value(new)},
		)
		self.old = old
		self.new = new


def _value(status: Any) -> Any:
	return getattr(status, "value", status)
