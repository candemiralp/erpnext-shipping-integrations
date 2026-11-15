"""An example consumer app's handlers (story 11). Tests register them only through patched
`shipping_event_handlers` hooks, as a real consumer app would in its own hooks.py."""

import frappe
from frappe.utils import now_datetime

from shipping_integrations.shipping.core.events import DeliverLater

PATH = "shipping_integrations.shipping.tests.fake_consumer"
ON_LABEL_CREATED = f"{PATH}.on_label_created"
ON_DELIVERED = f"{PATH}.on_delivered"
ON_ANY = f"{PATH}.on_any"
OTHER = f"{PATH}.other"
WRITE_THEN_FAIL = f"{PATH}.write_then_fail"

RECEIVED: list[tuple[str, dict]] = []  # (handler, event), in the order they arrived
FAILURES: dict[str, int] = {}  # handler → how many more calls fail
DEFER: dict[str, object] = {}  # handler → "deliver later at" (a datetime), while that is in the future


def reset():
	RECEIVED.clear()
	FAILURES.clear()
	DEFER.clear()


def received(handler: str | None = None) -> list[tuple[str, str]]:
	"""(handler, type) or, for one handler, (event id, type) of what arrived."""
	if handler:
		return [(event["id"], event["type"]) for name, event in RECEIVED if name == handler]
	return [(name, event["type"]) for name, event in RECEIVED]


def _handle(name: str, event: dict) -> None:
	if (at := DEFER.get(name)) and at > now_datetime():
		raise DeliverLater(at)
	if FAILURES.get(name):
		FAILURES[name] -= 1
		raise RuntimeError(f"{name}: the marketplace is down")
	RECEIVED.append((name, event))


def on_label_created(event):
	_handle(ON_LABEL_CREATED, event)


def on_delivered(event):
	_handle(ON_DELIVERED, event)


def on_any(event):
	_handle(ON_ANY, event)


def other(event):
	_handle(OTHER, event)


def write_then_fail(event):
	"""Writes, then fails: the write must be rolled back with the handler's savepoint."""
	frappe.db.set_value("Shipment", event["shipment"], "si_reference", "changed by a handler")
	raise RuntimeError("failed after writing")
