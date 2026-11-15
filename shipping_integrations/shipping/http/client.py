"""`CarrierHttpClient`: the one way adapters talk HTTP (pure; the session is injected).

It maps status codes to the error taxonomy (overview §3.1), retries only what is safe,
refreshes auth once on 401, waits for the account's rate limit (`throttle`), and reports every
call, redacted, to `on_call`.
"""

import email.utils
import random
import time
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlsplit

import requests
import urllib3.exceptions

from ..core.errors import (
	CarrierAuthError,
	CarrierNotFoundError,
	CarrierRateLimitError,
	CarrierServerError,
	CarrierTransientError,
	CarrierValidationError,
	ShippingError,
)
from .auth import AuthStrategy
from .redaction import REDACTED, body_for_log, to_log_text

CONNECT_TIMEOUT = 5
READ_TIMEOUT = 30
MAX_RETRIES = 3
BACKOFF = (1, 2, 4)
MAX_RETRY_AFTER = 60
_MIN_SECRET_LENGTH = 8

# Exceptions after which the request may have reached the carrier (a body was sent or read).
_TRANSPORT_ERRORS = (
	requests.Timeout,
	requests.ConnectionError,
	requests.exceptions.ChunkedEncodingError,
	requests.exceptions.ContentDecodingError,
)


def new_session() -> requests.Session:
	"""The only place a session is built: TLS verification is always on."""
	session = requests.Session()
	session.verify = True
	return session


@dataclass
class CallRecord:
	"""One `request()` as `on_call` sees it. `request` and `response` are redacted log text."""

	operation: str
	method: str
	url_path: str
	request: str
	status_code: int | None
	response: str | None
	duration_ms: int
	error: BaseException | None
	attempts: int


class CarrierHttpClient:
	def __init__(
		self,
		session: Any,
		*,
		auth: AuthStrategy | None = None,
		parse_error: Callable[[requests.Response], list[str]] | None = None,
		on_call: Callable[[CallRecord], None] | None = None,
		throttle: Callable[[], None] | None = None,
		secrets: Iterable[str] = (),
		sleep: Callable[[float], None] = time.sleep,
		clock: Callable[[], float] = time.monotonic,
		rng: Callable[[], float] = random.random,
	):
		self.session = session
		self.auth = auth
		self.parse_error = parse_error
		self.on_call = on_call
		self.throttle = throttle
		self.sleep = sleep
		self.clock = clock
		self.rng = rng
		self.secrets = tuple(secret for secret in secrets if secret)

	def __repr__(self) -> str:
		return f"<CarrierHttpClient auth={type(self.auth).__name__}>"

	def request(
		self,
		method: str,
		url: str,
		*,
		json: Any = None,
		params: Mapping[str, Any] | None = None,
		headers: Mapping[str, str] | None = None,
		accept: str | None = None,
		timeout: float | tuple[float, float] | None = None,
		operation: str,
		idempotent: bool,
	) -> requests.Response:
		"""Send one logical request; returns the 2xx response or raises a `ShippingError`.

		`idempotent=False` (e.g. creating a label) is never retried once the request may have
		reached the carrier: a read timeout, 502/504 or a dropped connection raise
		`CarrierTransientError(ambiguous=True)`.
		"""
		call = _Call(operation=operation, method=method.upper(), url=url, params=params, json=json)
		started = self.clock()
		try:
			return self._run(call, headers, accept, _timeout(timeout), idempotent)
		except BaseException as exc:
			call.error = exc
			raise
		finally:
			self._report(call, started)

	def _run(self, call, headers, accept, timeout, idempotent) -> requests.Response:
		refreshed = False
		retries = 0
		while True:
			call.attempts += 1
			if self.throttle:
				try:
					self.throttle()
				except CarrierRateLimitError as exc:
					# Our own limit refused before anything was sent: even a label call can wait.
					if retries >= MAX_RETRIES:
						raise
					wait = exc.retry_after if exc.retry_after is not None else self._backoff(retries)
					self.sleep(min(wait, MAX_RETRY_AFTER))
					retries += 1
					continue
			call.headers = {"Accept": accept or "application/json", **(headers or {})}
			if self.auth:
				auth_headers = self.auth.headers()
				call.headers.update(auth_headers)
				call.secrets.update(_secret_parts(auth_headers.values()))
			try:
				response = self.session.request(
					call.method,
					call.url,
					json=call.json,
					params=call.params,
					headers=call.headers,
					timeout=timeout,
					verify=True,
					allow_redirects=False,
				)
			except _TRANSPORT_ERRORS as exc:
				ambiguous = not idempotent and not _never_sent(exc)
				error = CarrierTransientError(
					f"{call.operation}: {type(exc).__name__}", ambiguous=ambiguous, details=call.details()
				)
				if ambiguous or retries >= MAX_RETRIES:
					raise error from None
				self.sleep(self._backoff(retries))
				retries += 1
				continue

			call.response = response
			status = response.status_code
			if 200 <= status < 300:
				return response
			if status == 401 and self.auth and not refreshed:
				self.auth.invalidate()
				refreshed = True
				continue

			error = self._error(call, response, idempotent, refreshed)
			retryable = status in (429, 503) or (status in (502, 504) and idempotent)
			if not retryable or retries >= MAX_RETRIES:
				raise error
			self.sleep(self._delay(response, retries))
			retries += 1

	def _error(self, call, response, idempotent, refreshed) -> ShippingError:
		status = response.status_code
		details = call.details(status_code=status)
		name = call.operation
		if status == 401:
			after = " after a token refresh" if refreshed else ""
			return CarrierAuthError(
				f"{name}: the carrier rejected the credentials (HTTP 401{after})", details=details
			)
		if status == 403:
			return CarrierAuthError(f"{name}: access denied (HTTP 403)", details=details)
		if status == 404:
			return CarrierNotFoundError(f"{name}: not found (HTTP 404)", details=details)
		if status == 429:
			retry_after = _retry_after(response)
			return CarrierRateLimitError(
				f"{name}: rate limited by the carrier (HTTP 429)", retry_after=retry_after, details=details
			)
		if 400 <= status < 500:
			return CarrierValidationError(self._violations(response), details=details)
		if status in (502, 503, 504):
			return CarrierTransientError(
				f"{name}: carrier unavailable (HTTP {status})",
				ambiguous=status != 503 and not idempotent,
				details=details,
			)
		if status >= 500:
			return CarrierServerError(f"{name}: carrier server error (HTTP {status})", details=details)
		return CarrierServerError(f"{name}: unexpected HTTP {status}", details=details)

	def _violations(self, response) -> list[str]:
		violations = []
		if self.parse_error:
			try:
				violations = [str(v) for v in self.parse_error(response) or [] if v]
			except Exception:
				# A body the adapter can't parse still becomes a validation error below.
				violations = []
		violations = violations or [f"The carrier rejected the request (HTTP {response.status_code})"]
		return [self._scrub(violation) for violation in violations]

	def _delay(self, response, retries: int) -> float:
		if response.status_code == 429 and (retry_after := _retry_after(response)) is not None:
			return min(retry_after, MAX_RETRY_AFTER)
		return self._backoff(retries)

	def _backoff(self, retries: int) -> float:
		base = BACKOFF[min(retries, len(BACKOFF) - 1)]
		return base + self.rng() * base / 2

	def _report(self, call, started: float) -> None:
		if not self.on_call:
			return
		response = call.response
		record = CallRecord(
			operation=call.operation,
			method=call.method,
			url_path=urlsplit(call.url).path,
			request=self._scrub(
				to_log_text({"params": call.params, "headers": call.headers, "json": call.json}), call.secrets
			),
			status_code=response.status_code if response is not None else None,
			response=self._scrub(
				body_for_log(response.content, response.headers.get("Content-Type")), call.secrets
			)
			if response is not None
			else None,
			duration_ms=int((self.clock() - started) * 1000),
			error=call.error,
			attempts=call.attempts,
		)
		self.on_call(record)

	def _scrub(self, text: str | None, extra: Iterable[str] = ()) -> str | None:
		"""Replace known secret values that survived key-based redaction (e.g. echoed in a body)."""
		if text is None:
			return None
		for secret in (*self.secrets, *extra):
			text = text.replace(secret, REDACTED)
		return text


@dataclass
class _Call:
	operation: str
	method: str
	url: str
	params: Any
	json: Any
	headers: dict[str, str] | None = None
	secrets: set[str] = field(default_factory=set)  # auth header values of this call
	response: requests.Response | None = None
	error: BaseException | None = None
	attempts: int = 0

	def details(self, **extra) -> dict[str, Any]:
		return {
			"operation": self.operation,
			"method": self.method,
			"url_path": urlsplit(self.url).path,
			**extra,
		}


def _timeout(timeout: float | tuple[float, float] | None) -> tuple[float, float]:
	if timeout is None:
		return (CONNECT_TIMEOUT, READ_TIMEOUT)
	if isinstance(timeout, tuple):
		return timeout
	return (CONNECT_TIMEOUT, timeout)


def _secret_parts(values: Iterable[str]) -> set[str]:
	"""Header values and their token part ("Bearer <token>" → "<token>"). Short values are skipped:
	scrubbing them would mangle unrelated text."""
	parts = {part for value in values if value for part in (value, value.split(" ", 1)[-1])}
	return {part for part in parts if len(part) >= _MIN_SECRET_LENGTH}


def _never_sent(exc: BaseException) -> bool:
	"""True when the connection was never established, so the carrier can't have acted."""
	if isinstance(exc, requests.ConnectTimeout):
		return True
	if isinstance(exc, requests.ConnectionError) and not isinstance(exc, requests.exceptions.SSLError):
		reason = exc.args[0] if exc.args else None
		reason = getattr(reason, "reason", reason)
		return isinstance(reason, urllib3.exceptions.NewConnectionError)
	return False


def _retry_after(response) -> float | None:
	"""`Retry-After` in seconds (delta-seconds or an HTTP date), or None."""
	value = (response.headers.get("Retry-After") or "").strip()
	if not value:
		return None
	try:
		return max(float(value), 0.0)
	except ValueError:
		pass
	try:
		when = email.utils.parsedate_to_datetime(value)
	except (TypeError, ValueError):
		return None
	if when.tzinfo is None:
		when = when.replace(tzinfo=timezone.utc)
	return max((when - datetime.now(timezone.utc)).total_seconds(), 0.0)
