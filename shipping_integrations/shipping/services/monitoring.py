"""Monitoring (story 14): problems reach a person without anyone watching the logs.

- Five checks (`CHECKS`), shared by the number cards of the Shipping workspace and the daily digest.
- `send_digest` (daily, 08:15): the counts, links to the documents and the accounts with auth failures,
  to the users of `notify_role`; sent only when there is something to report. Document names,
  statuses and operations only: never addresses, customer names or carrier messages.
- `alert`: a desk notification plus an email at once, for a rejected credential, a Dead outbox
  delivery or a Shipment entering UNKNOWN. At most once per hour per kind; the cards and the next
  digest show everything that was held back.
- `get_health`: per Carrier Account, the last successful poll, webhook and label (Shipping Settings).
"""

import json
from dataclasses import dataclass
from urllib.parse import urlencode

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.query_builder.functions import Max
from frappe.utils import add_to_date, cint, escape_html, get_url_to_form, get_url_to_list, now_datetime
from redis.exceptions import RedisError

from ..core.enums import LabelStatus, ParcelStatus
from ..core.status import FINAL
from . import registry
from .log import notify, role_users, write_log

S = ParcelStatus
ALERT_SECONDS = 60 * 60
ALERT_KINDS = ("auth_error", "delivery_dead", "label_unknown")
DIGEST_ROWS = 20  # per section; the rest is behind the list link
UNPRINTED_HOURS = 24
LOG_HOURS = 24

LABELS, UNPRINTED, TRACKING, DELIVERIES, LOGS = (
	"label_problems",
	"unprinted",
	"tracking_problems",
	"delivery_problems",
	"log_failures",
)


@dataclass(frozen=True)
class Check:
	title: str
	doctype: str
	fields: tuple[str, ...]  # shown next to the name in the digest; never personal data


CHECKS = {
	LABELS: Check("Shipments with label FAILED or UNKNOWN", "Shipment", ("si_label_status",)),
	UNPRINTED: Check("Labelled parcels not printed for more than 24h", "Shipping Parcel", ("status",)),
	TRACKING: Check("Parcels stalled or in EXCEPTION", "Shipping Parcel", ("status", "stalled")),
	DELIVERIES: Check("Event deliveries Failed or Dead", "Shipping Event Delivery", ("status",)),
	LOGS: Check("Shipping Log failures in the last 24h", "Shipping Log", ("operation", "carrier_account")),
}


# --- Checks


def check_filters(key: str) -> list[list]:
	"""The filters of check `key`, as `[field, operator, value]` (list view filters too)."""
	now = now_datetime()
	if key == LABELS:
		return [
			["docstatus", "=", 1],
			["si_label_status", "in", [LabelStatus.FAILED.value, LabelStatus.UNKNOWN.value]],
		]
	if key == UNPRINTED:
		return [
			["is_return", "=", 0],
			["voided", "=", 0],
			["label_file", "is", "set"],
			["printed_at", "is", "not set"],
			["status", "in", [S.CREATED.value, S.PRE_ANNOUNCED.value]],
			["creation", "<", add_to_date(now, hours=-UNPRINTED_HOURS)],
		]
	if key == TRACKING:
		# "stalled or EXCEPTION" is an OR, which list filters can't express: name the parcels.
		names = frappe.get_all(
			"Shipping Parcel",
			filters=[["voided", "=", 0], ["status", "not in", [status.value for status in FINAL]]],
			or_filters=[["stalled", "=", 1], ["status", "=", S.EXCEPTION.value]],
			pluck="name",
		)
		return [["name", "in", names or [""]]]
	if key == DELIVERIES:
		return [["status", "in", ["Failed", "Dead"]]]
	if key == LOGS:
		return [["outcome", "=", "Failure"], ["creation", ">=", add_to_date(now, hours=-LOG_HOURS)]]
	raise ValueError(f"Unknown check {key!r}")


def count(key: str) -> int:
	return frappe.db.count(CHECKS[key].doctype, check_filters(key))


def auth_failures() -> list[str]:
	"""Carrier Accounts whose credentials the carrier rejected in the last 24 hours."""
	return frappe.get_all(
		"Shipping Log",
		filters=[
			["outcome", "=", "Failure"],
			["creation", ">=", add_to_date(now_datetime(), hours=-LOG_HOURS)],
			["carrier_account", "is", "set"],
			["error", "like", "CarrierAuthError%"],
		],
		pluck="carrier_account",
		distinct=True,
		order_by="carrier_account asc",
	)


# --- Number cards (type Custom, Shipping workspace)


@frappe.whitelist()
def card_label_problems(filters: str | dict | None = None) -> dict:
	return _card(LABELS)


@frappe.whitelist()
def card_unprinted(filters: str | dict | None = None) -> dict:
	return _card(UNPRINTED)


@frappe.whitelist()
def card_tracking_problems(filters: str | dict | None = None) -> dict:
	return _card(TRACKING)


@frappe.whitelist()
def card_delivery_problems(filters: str | dict | None = None) -> dict:
	return _card(DELIVERIES)


@frappe.whitelist()
def card_log_failures(filters: str | dict | None = None) -> dict:
	return _card(LOGS)


def _card(key: str) -> dict:
	"""The count, and a route to the list filtered the same way."""
	doctype = CHECKS[key].doctype
	frappe.has_permission(doctype, "read", throw=True)
	filters = check_filters(key)
	return {
		"value": frappe.db.count(doctype, filters),
		"fieldtype": "Int",
		"route": ["List", doctype],
		"route_options": {field: _route_value(op, value) for field, op, value in filters},
	}


def _route_value(op: str, value):
	if op == "=":
		return value
	return [op, str(value) if op in ("<", ">=") else value]


# --- Daily digest


def send_digest() -> None:
	"""Daily at 08:15: email the digest to the users of `notify_role`, when there is something to report."""
	if not cint(frappe.db.get_single_value("Shipping Settings", "enabled")):
		return
	digest = build_digest()
	if not digest:
		return
	recipients = _emails(role_users(_notify_role()))
	if not recipients:
		write_log(operation="digest", error="No enabled user with the notify role to send the digest to")
		return
	frappe.sendmail(
		recipients=recipients,
		subject=digest["subject"],
		message=digest["message"],
		reference_doctype="Shipping Settings",
		reference_name="Shipping Settings",
	)


def build_digest() -> dict | None:
	"""`{subject, message, counts}`, or None when every check is clear and no account failed auth."""
	counts, sections = {}, []
	for key, check in CHECKS.items():
		filters = check_filters(key)
		total = frappe.db.count(check.doctype, filters)
		counts[key] = total
		if not total:
			continue
		rows = frappe.get_all(
			check.doctype,
			filters=filters,
			fields=["name", *check.fields],
			order_by="creation asc",
			limit=DIGEST_ROWS,
		)
		sections.append(_section(check, filters, total, rows))
	accounts = auth_failures()
	if not (any(counts.values()) or accounts):
		return None
	if accounts:
		sections.insert(0, _auth_section(accounts))

	problems = sum(counts.values()) + len(accounts)
	summary = "".join(
		f"<li>{escape_html(_(check.title))}: <b>{counts[key]}</b></li>" for key, check in CHECKS.items()
	)
	message = (
		f"<p>{escape_html(_('Shipping problems that need attention:'))}</p><ul>{summary}</ul>"
		+ "".join(sections)
	)
	return {
		"subject": _("Shipping digest: {0} item(s) need attention").format(problems),
		"message": message,
		"counts": counts,
	}


def _section(check: Check, filters: list, total: int, rows: list) -> str:
	items = "".join(
		f"<li>{_link(get_url_to_form(check.doctype, row.name), row.name)}{_details(row, check.fields)}</li>"
		for row in rows
	)
	more = ""
	if total > len(rows):
		more = f"<p>{_link(_list_url(check.doctype, filters), _('All {0}').format(total))}</p>"
	return f"<h4>{escape_html(_(check.title))} ({total})</h4><ul>{items}</ul>{more}"


def _details(row, fields: tuple[str, ...]) -> str:
	values = []
	for field in fields:
		value = row.get(field)
		if field == "stalled":
			value = _("stalled") if cint(value) else None
		if value:
			values.append(escape_html(str(value)))
	return f" — {', '.join(values)}" if values else ""


def _auth_section(accounts: list[str]) -> str:
	items = "".join(
		f"<li>{_link(get_url_to_form('Carrier Account', account), account)}</li>" for account in accounts
	)
	title = _("Carrier Accounts whose credentials were rejected in the last 24h")
	return f"<h4>{escape_html(title)} ({len(accounts)})</h4><ul>{items}</ul>"


def _link(url: str, text: str) -> str:
	return f'<a href="{escape_html(url)}">{escape_html(text)}</a>'


def _list_url(doctype: str, filters: list) -> str:
	params = {field: json.dumps(_route_value(op, value)) for field, op, value in filters}
	return f"{get_url_to_list(doctype)}?{urlencode(params)}"


# --- Immediate alerts


def alert(kind: str, subject: str, *, doctype: str, name: str) -> bool:
	"""Notify the users of `notify_role` now, in the desk and by email; at most once per hour per
	`kind`. Returns True when sent. `subject` must name documents only, never personal data."""
	if kind not in ALERT_KINDS:
		raise ValueError(f"Unknown alert kind {kind!r}")
	if not _first_this_hour(kind):
		return False
	role = _notify_role()
	notify(subject, role=role, doctype=doctype, name=name)
	recipients = _emails(role_users(role))
	if recipients:
		held_back = _(
			"Further alerts of this kind are held back for an hour; the Shipping workspace and the daily "
			"digest show them all."
		)
		message = f"<p>{_link(get_url_to_form(doctype, name), subject)}</p><p>{escape_html(held_back)}</p>"
		try:
			frappe.sendmail(
				recipients=recipients,
				subject=subject,
				message=message,
				reference_doctype=doctype,
				reference_name=name,
			)
		except Exception as exc:  # no outgoing email account: the desk notification still went out
			write_log(operation="alert_email", error=exc, reference=(doctype, name))
	return True


def alert_key(kind: str) -> str:
	return frappe.cache.make_key(f"si_alert::{kind}")


def _first_this_hour(kind: str) -> bool:
	try:
		# Site-prefixed by make_key; set_value has no atomic NX. Redis down: alert anyway.
		# nosemgrep: frappe-cache-breaks-multitenancy
		return bool(frappe.cache.set(alert_key(kind), 1, nx=True, ex=ALERT_SECONDS))
	except RedisError:
		return True


# --- Health (Shipping Settings)


@frappe.whitelist()
def get_health() -> list[dict]:
	"""Per Carrier Account: last successful poll, last webhook (None when the carrier has none) and
	last label created."""
	if "Shipping Manager" not in frappe.get_roles():
		frappe.throw(_("Only a Shipping Manager can do this."), frappe.PermissionError)
	parcel, shipment = DocType("Shipping Parcel"), DocType("Shipment")
	last_labels = dict(
		frappe.qb.from_(parcel)
		.join(shipment)
		.on(shipment.name == parcel.shipment)
		.select(shipment.si_carrier_account, Max(parcel.creation))
		.where(parcel.tracking_number.isnotnull() & (parcel.tracking_number != ""))
		.groupby(shipment.si_carrier_account)
		.run()
	)
	try:
		adapters = registry.get_adapters()
	except ImportError:
		adapters = {}
	rows = frappe.get_all(
		"Carrier Account",
		fields=["name", "carrier", "environment", "enabled", "last_poll_at"],
		order_by="name asc",
	)
	return [
		{
			"account": row.name,
			"carrier": row.carrier,
			"environment": row.environment,
			"enabled": cint(row.enabled),
			"last_poll_at": row.last_poll_at,
			"webhooks": bool(row.carrier in adapters and adapters[row.carrier].capabilities.tracking_push),
			"last_webhook_at": None,  # webhooks arrive with story 10 (ADR-015)
			"last_label_at": last_labels.get(row.name),
		}
		for row in rows
	]


# --- Plumbing


def _notify_role() -> str | None:
	return frappe.db.get_single_value("Shipping Settings", "notify_role")


def _emails(users: list[str]) -> list[str]:
	if not users:
		return []
	return [
		email
		for email in frappe.get_all(
			"User", filters={"name": ("in", users), "enabled": 1}, pluck="email", order_by="name asc"
		)
		if email
	]
