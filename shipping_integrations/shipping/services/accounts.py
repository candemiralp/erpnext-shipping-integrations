"""Carrier Accounts as adapters see them, and the HTTP client wired for one account.

Services read accounts with ignore_permissions (inside jobs); only Shipping Managers open
them in the desk.
"""

import json
import time
from collections.abc import Callable

import frappe
from frappe import _
from frappe.utils import cint
from redis.exceptions import RedisError

from ..core.adapter import BaseAdapter
from ..core.enums import Direction, Environment, LabelFormat, ServiceLevel
from ..core.errors import (
	CapabilityError,
	CarrierAuthError,
	CarrierNotFoundError,
	CarrierRateLimitError,
	CarrierTransientError,
	CarrierValidationError,
	ShippingError,
)
from ..core.model import AccountConfig
from ..http.auth import token_cache_key
from ..http.client import CarrierHttpClient, new_session
from . import registry
from .log import log_call, write_log

# Carrier Account fields that go into AccountConfig.credentials; the Password ones are secrets.
PASSWORD_FIELDS = ("client_secret", "api_key", "webhook_secret")
CREDENTIAL_FIELDS = ("client_id", *PASSWORD_FIELDS)
CUSTOMER_CODE_FIELDS = ("customer_code", "customer_number", "account_number")

DEFAULT_RATE_LIMIT = 60
WINDOW_SECONDS = 60


def get_account_config(name: str) -> AccountConfig:
	"""The account with its credentials decrypted. Never log the result's values."""
	doc = frappe.get_doc("Carrier Account", name)
	credentials = {}
	if doc.client_id:
		credentials["client_id"] = doc.client_id
	for fieldname in PASSWORD_FIELDS:
		if value := doc.get_password(fieldname, raise_exception=False):
			credentials[fieldname] = value

	return AccountConfig(
		name=doc.name,
		carrier=doc.carrier,
		environment=Environment(doc.environment),
		credentials=credentials,
		customer_codes={field: doc.get(field) for field in CUSTOMER_CODE_FIELDS if doc.get(field)},
		label_format=LabelFormat(doc.label_format),
		product_map=_product_map(doc.products),
	)


def get_client(
	account: AccountConfig, *, reference: tuple[str, str] | None = None, session=None
) -> CarrierHttpClient:
	"""The account's client: the adapter's auth strategy with a Redis token cache, the rate
	limiter, and every call logged to Shipping Log (linked to `reference`, if given)."""
	adapter_class = registry.get_adapter(account.carrier)
	session = session or new_session()
	cache = RedisTokenCache(token_cache_key(account.name, account.credentials.get("client_id", "")))
	secrets = [account.credentials[field] for field in PASSWORD_FIELDS if account.credentials.get(field)]
	limit = cint(frappe.db.get_value("Carrier Account", account.name, "rate_limit_per_minute"))

	def on_call(record):
		log_call(record, account=account.name, reference=reference, secrets=secrets)

	return CarrierHttpClient(
		session,
		auth=adapter_class.make_auth(account, cache=cache, session=session),
		parse_error=adapter_class.parse_error,
		on_call=on_call,
		throttle=RateLimiter(account.name, limit or DEFAULT_RATE_LIMIT),
		secrets=secrets,
	)


def get_adapter(
	account: AccountConfig, *, reference: tuple[str, str] | None = None, session=None
) -> BaseAdapter:
	"""The account's adapter, with its client."""
	adapter_class = registry.get_adapter(account.carrier)
	return adapter_class(get_client(account, reference=reference, session=session))


def test_connection(name: str, *, session=None) -> dict:
	"""Authenticate afresh and make one cheap read (`adapter.ping`). Returns `{ok, message}`;
	a failure is logged and described in a translated message, never a traceback."""
	reference = ("Carrier Account", name)
	try:
		account = get_account_config(name)
		adapter = get_adapter(account, reference=reference, session=session)
		client = adapter.http
		if client.auth:
			try:
				client.auth.invalidate()
				client.auth.headers()
			except ShippingError as exc:
				# Token calls don't go through client.request, so they aren't logged there.
				write_log(
					operation="test_connection",
					carrier_account=name,
					error=exc,
					reference=reference,
					secrets=client.secrets,
				)
				raise
		adapter.ping(account)
	except ShippingError as exc:
		return {"ok": False, "message": connection_error_message(exc)}
	return {"ok": True, "message": _("Connection OK")}


def connection_error_message(error: ShippingError) -> str:
	if isinstance(error, CarrierAuthError):
		return _("The carrier rejected the credentials. Check the client ID, secret and API key.")
	if isinstance(error, CarrierRateLimitError):
		return _("Too many calls to the carrier right now. Try again in a minute.")
	if isinstance(error, CarrierTransientError):
		return _("The carrier could not be reached. Try again later.")
	if isinstance(error, CarrierNotFoundError):
		return _("The carrier endpoint was not found. Check the environment.")
	if isinstance(error, CarrierValidationError):
		return _("The carrier rejected the request: {0}").format("; ".join(error.violations))
	if isinstance(error, CapabilityError):
		return _("This carrier can't be used: {0}").format(error.message)
	return _("The carrier returned an unexpected response. See the Shipping Log for details.")


class RateLimiter:
	"""A fixed one-minute window per account in Redis (INCR + EXPIRE).

	Over the limit → `CarrierRateLimitError`; the job is retried later. Redis unavailable →
	`CarrierTransientError`: the limit is never bypassed silently.
	"""

	def __init__(self, account: str, limit: int, *, redis=None, clock: Callable[[], float] = time.time):
		self.account = account
		self.limit = limit
		self.redis = redis
		self.clock = clock

	def __call__(self) -> None:
		redis = self.redis or frappe.cache
		now = self.clock()
		key = redis.make_key(f"si_rate::{self.account}::{int(now // WINDOW_SECONDS)}")
		details = {"account": self.account, "limit": self.limit}
		try:
			pipe = redis.pipeline()
			pipe.incr(key)
			pipe.expire(key, 2 * WINDOW_SECONDS)
			count, _expired = pipe.execute()
		except RedisError:
			raise CarrierTransientError("Rate limiter unavailable (Redis)", details=details) from None
		if count > self.limit:
			raise CarrierRateLimitError(
				f"Rate limit of {self.limit} calls per minute reached for {self.account}",
				retry_after=WINDOW_SECONDS - now % WINDOW_SECONDS,
				details=details,
			)


class RedisTokenCache:
	"""The token cache slot of one account (key from `token_cache_key`)."""

	def __init__(self, key: str, *, redis=None):
		self.key = key
		self.redis = redis

	def get(self) -> dict | None:
		raw = self._call("get")
		return json.loads(raw) if raw else None

	def set(self, value: dict, ttl: int) -> None:
		self._call("setex", int(ttl), json.dumps(value))

	def delete(self) -> None:
		self._call("delete")

	def _call(self, command: str, *args):
		redis = self.redis or frappe.cache
		try:
			return getattr(redis, command)(redis.make_key(self.key), *args)
		except RedisError:
			raise CarrierTransientError("Token cache unavailable (Redis)") from None


def _product_map(rows) -> dict[tuple[Direction, str, ServiceLevel], str]:
	enabled = [row for row in rows if row.enabled]
	countries = {row.country for row in enabled}
	codes = (
		dict(
			frappe.get_all(
				"Country", filters={"name": ("in", list(countries))}, fields=["name", "code"], as_list=True
			)
		)
		if countries
		else {}
	)
	return {
		(Direction(row.direction), (codes.get(row.country) or "").upper(), ServiceLevel(row.service_level)): (
			row.carrier_product
		)
		for row in enabled
	}
