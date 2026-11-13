"""Authentication strategies for carrier APIs (pure). Each adapter declares the one it needs in
`make_auth`; services build it from the Carrier Account with a Redis token cache.

Tokens never appear in messages, error details or logs.
"""

import hashlib
import time
from collections.abc import Callable
from typing import Any, Protocol

import requests

from ..core.errors import CarrierAuthError, CarrierRateLimitError, CarrierServerError, CarrierTransientError

# A token is treated as expired this many seconds before the carrier says it is.
EXPIRY_MARGIN = 30
TOKEN_TIMEOUT = (5, 30)


class AuthStrategy(Protocol):
	def headers(self) -> dict[str, str]: ...

	def invalidate(self) -> None: ...


class TokenCache(Protocol):
	"""One cache slot, already scoped to an account (see `token_cache_key`)."""

	def get(self) -> dict[str, Any] | None: ...

	def set(self, value: dict[str, Any], ttl: int) -> None: ...

	def delete(self) -> None: ...


def token_cache_key(account: str, client_id: str) -> str:
	"""Account name plus a hash of the client ID: a changed client ID never reuses an old token."""
	digest = hashlib.sha256(client_id.encode()).hexdigest()[:16]
	return f"si_token::{account}::{digest}"


class MemoryTokenCache:
	"""In-process slot for tests and scripts. Services use the Redis slot."""

	def __init__(self, clock: Callable[[], float] = time.time):
		self.clock = clock
		self._value: dict[str, Any] | None = None
		self._expires_at = 0.0

	def get(self) -> dict[str, Any] | None:
		if self._value is not None and self.clock() < self._expires_at:
			return dict(self._value)
		return None

	def set(self, value: dict[str, Any], ttl: int) -> None:
		self._value, self._expires_at = dict(value), self.clock() + ttl

	def delete(self) -> None:
		self._value = None


class ApiKeyHeader:
	"""A static key in a header. Nothing to refresh."""

	def __init__(self, header_name: str, key: str):
		self.header_name = header_name
		self._key = key

	def __repr__(self) -> str:
		return f"ApiKeyHeader(header_name={self.header_name!r}, key='***')"

	def headers(self) -> dict[str, str]:
		return {self.header_name: self._key}

	def invalidate(self) -> None:
		pass


class OAuth2ClientCredentials:
	"""OAuth 2.0 client credentials grant, client authenticated with HTTP Basic (RFC 6749 §2.3.1)."""

	def __init__(
		self,
		token_url: str,
		client_id: str,
		client_secret: str,
		scope: str | None,
		cache: TokenCache,
		*,
		session: Any,
	):
		self.token_url = token_url
		self.scope = scope
		self.cache = cache
		self.session = session
		self._client_id = client_id
		self._client_secret = client_secret

	def __repr__(self) -> str:
		return f"OAuth2ClientCredentials(token_url={self.token_url!r})"

	def headers(self) -> dict[str, str]:
		cached = self.cache.get()
		token = cached["access_token"] if cached else self._fetch()
		return {"Authorization": f"Bearer {token}"}

	def invalidate(self) -> None:
		self.cache.delete()

	def _fetch(self) -> str:
		data = {"grant_type": "client_credentials"}
		if self.scope:
			data["scope"] = self.scope
		payload = _post_token(
			self.session, self.token_url, data=data, auth=(self._client_id, self._client_secret)
		)
		token = _required(payload, "access_token", self.token_url)
		ttl = _int(payload.get("expires_in")) - EXPIRY_MARGIN
		if ttl > 0:
			self.cache.set({"access_token": token}, ttl)
		return token


class ApiKeyForJwt:
	"""Exchanges a long-lived API key for a short-lived JWT plus a refresh token (DHL style).

	Expirations are epoch seconds. When the access token expires (or is invalidated after a
	401), the refresh token is tried first; if that is rejected, the key is exchanged again.
	"""

	def __init__(
		self,
		token_url: str,
		user_id: str,
		key: str,
		cache: TokenCache,
		*,
		session: Any,
		refresh_url: str | None = None,
		clock: Callable[[], float] = time.time,
	):
		self.token_url = token_url
		self.refresh_url = refresh_url
		self.cache = cache
		self.session = session
		self.clock = clock
		self._user_id = user_id
		self._key = key

	def __repr__(self) -> str:
		return f"ApiKeyForJwt(token_url={self.token_url!r})"

	def headers(self) -> dict[str, str]:
		state = self.cache.get() or {}
		now = self.clock()
		if state.get("access_token") and now < state["access_expires_at"] - EXPIRY_MARGIN:
			token = state["access_token"]
		elif self._can_refresh(state, now):
			try:
				token = self._refresh(state["refresh_token"])
			except CarrierAuthError:
				token = self._exchange()
		else:
			token = self._exchange()
		return {"Authorization": f"Bearer {token}"}

	def invalidate(self) -> None:
		"""Drop the access token; keep the refresh token so the next call can try it."""
		state = self.cache.get()
		if not state:
			return
		state.update(access_token=None, access_expires_at=0)
		self._store(state)

	def _can_refresh(self, state: dict[str, Any], now: float) -> bool:
		return bool(
			self.refresh_url
			and state.get("refresh_token")
			and now < state["refresh_expires_at"] - EXPIRY_MARGIN
		)

	def _exchange(self) -> str:
		payload = _post_token(self.session, self.token_url, json={"userId": self._user_id, "key": self._key})
		return self._accept(payload, self.token_url)

	def _refresh(self, refresh_token: str) -> str:
		payload = _post_token(self.session, self.refresh_url, json={"refreshToken": refresh_token})
		return self._accept(payload, self.refresh_url)

	def _accept(self, payload: dict[str, Any], url: str) -> str:
		state = {
			"access_token": _required(payload, "accessToken", url),
			"access_expires_at": _int(payload.get("accessTokenExpiration")),
			"refresh_token": payload.get("refreshToken"),
			"refresh_expires_at": _int(payload.get("refreshTokenExpiration")),
		}
		self._store(state)
		return state["access_token"]

	def _store(self, state: dict[str, Any]) -> None:
		expires_at = max(
			state["access_expires_at"], state["refresh_expires_at"] if state["refresh_token"] else 0
		)
		ttl = int(expires_at - self.clock()) - EXPIRY_MARGIN
		if ttl > 0:
			self.cache.set(state, ttl)
		else:
			self.cache.delete()


def _post_token(session: Any, url: str, **kwargs) -> dict[str, Any]:
	"""POST to a token endpoint. Error messages carry the URL and status, never the body."""
	details = {"operation": "token", "url": url}
	try:
		response = session.post(url, timeout=TOKEN_TIMEOUT, verify=True, allow_redirects=False, **kwargs)
	except (requests.Timeout, requests.ConnectionError) as exc:
		raise CarrierTransientError(f"Token request failed: {type(exc).__name__}", details=details) from None

	status = response.status_code
	details["status_code"] = status
	if status in (400, 401, 403):
		raise CarrierAuthError(f"The carrier rejected the credentials (HTTP {status})", details=details)
	if status == 429:
		raise CarrierRateLimitError("Token request rate limited (HTTP 429)", details=details)
	if status >= 500:
		raise CarrierTransientError(f"Token endpoint unavailable (HTTP {status})", details=details)
	if status != 200:
		raise CarrierServerError(f"Unexpected token response (HTTP {status})", details=details)
	try:
		payload = response.json()
	except ValueError:
		payload = None
	if not isinstance(payload, dict):
		raise CarrierServerError("Token response is not a JSON object", details=details)
	return payload


def _required(payload: dict[str, Any], field: str, url: str) -> str:
	value = payload.get(field)
	if not value or not isinstance(value, str):
		raise CarrierServerError(f"Token response has no {field}", details={"operation": "token", "url": url})
	return value


def _int(value: Any) -> int:
	try:
		return int(value)
	except (TypeError, ValueError):
		return 0
