"""Shipping Log: every carrier call and failure, redacted (overview §3.1 rule 5, §3.2).

Rows are written in the caller's transaction. A caller that rolls back after a failure writes
its log row again after the rollback.
"""

import traceback as tb
from collections.abc import Iterable

import frappe
from frappe.utils import add_days, cint, now_datetime
from redis.exceptions import RedisError

from ..http.client import CallRecord
from ..http.redaction import REDACTED, redact, truncate

__all__ = ["delete_old_logs", "log_call", "log_once", "notify", "redact", "role_users", "write_log"]

LOG_ONCE_SECONDS = 6 * 60 * 60
DEFAULT_RETENTION_DAYS = 90

_TEXT_FIELDS = ("request", "response", "error", "traceback")


def log_call(
	record: CallRecord,
	*,
	account: str | None,
	reference: tuple[str, str] | None = None,
	secrets: Iterable[str] = (),
):
	"""Log a carrier call: always on failure; on success only for non-GET calls, or for every
	call when `debug_logging` is on. Returns the Shipping Log, or None when nothing was written."""
	if record.error is None and record.method == "GET" and not _debug_logging():
		return None
	return write_log(
		operation=record.operation,
		carrier_account=account,
		method=record.method,
		url_path=record.url_path,
		status_code=record.status_code,
		duration_ms=record.duration_ms,
		request=record.request,
		response=record.response,
		error=record.error,
		reference=reference,
		secrets=secrets,
	)


def write_log(
	*,
	operation: str,
	error: BaseException | str | None = None,
	reference: tuple[str, str] | None = None,
	secrets: Iterable[str] = (),
	outcome: str | None = None,
	**fields,
):
	"""Insert one Shipping Log. `error` (an exception or a message) makes it a Failure."""
	values = {key: value for key, value in fields.items() if value is not None}
	if isinstance(error, BaseException):
		values["error"] = f"{type(error).__name__}: {error}"
		values["traceback"] = "".join(tb.format_exception(error))
	elif error:
		values["error"] = str(error)
	if reference:
		values["reference_doctype"], values["reference_name"] = reference

	secrets = [secret for secret in secrets if secret]
	for key in _TEXT_FIELDS:
		if values.get(key):
			values[key] = truncate(_scrub(str(values[key]), secrets))

	log = frappe.get_doc(
		{
			"doctype": "Shipping Log",
			"operation": operation,
			"outcome": outcome or ("Failure" if error else "Success"),
			**values,
		}
	)
	return log.insert(ignore_permissions=True)


def log_once(kind: str, key: str, **kw) -> bool:
	"""Log at most once per 6h per (kind, key), so recurring failures don't flood the log.

	When Redis is unavailable it logs anyway: a duplicate row beats a lost one.
	Returns True when a row was written.
	"""
	redis_key = frappe.cache.make_key(f"si_log_once::{kind}::{key}")
	try:
		# The key is site-prefixed by make_key; set_value has no atomic NX, which "once" needs.
		# nosemgrep: frappe-cache-breaks-multitenancy
		first = frappe.cache.set(redis_key, 1, nx=True, ex=LOG_ONCE_SECONDS)
	except RedisError:
		first = True
	if not first:
		return False
	kw.setdefault("outcome", "Failure")
	write_log(operation=kind, **kw)
	return True


def notify(subject: str, *, role: str | None, doctype: str, name: str) -> None:
	"""A desk notification (type Alert) about `doctype` `name` for every enabled user with `role`."""
	for user in role_users(role):
		frappe.get_doc(
			{
				"doctype": "Notification Log",
				"subject": subject,
				"for_user": user,
				"type": "Alert",
				"document_type": doctype,
				"document_name": name,
			}
		).insert(ignore_permissions=True)


def role_users(role: str | None) -> list[str]:
	"""Enabled users with `role`."""
	if not role:
		return []
	users = frappe.get_all(
		"Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent", distinct=True
	)
	if not users:
		return []
	return frappe.get_all("User", filters={"name": ("in", users), "enabled": 1}, pluck="name")


def delete_old_logs() -> int:
	"""Retention (story 14): delete Shipping Log rows older than `log_retention_days`; returns how many."""
	if not cint(frappe.db.get_single_value("Shipping Settings", "enabled")):
		return 0
	days = cint(frappe.db.get_single_value("Shipping Settings", "log_retention_days"))
	filters = {"creation": ("<", add_days(now_datetime(), -(days or DEFAULT_RETENTION_DAYS)))}
	count = frappe.db.count("Shipping Log", filters)
	frappe.db.delete("Shipping Log", filters)
	return count


def _debug_logging() -> bool:
	return bool(cint(frappe.db.get_single_value("Shipping Settings", "debug_logging")))


def _scrub(text: str, secrets: list[str]) -> str:
	for secret in secrets:
		text = text.replace(secret, REDACTED)
	return text
