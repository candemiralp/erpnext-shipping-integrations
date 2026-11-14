"""Shipping event payload (schema 1) and delivery retry schedule: pure, no database."""

import unittest
from datetime import datetime, timedelta, timezone

from shipping_integrations.shipping.core.events import (
	EVENT_TYPES,
	FIELDS,
	MAX_ATTEMPTS,
	build_payload,
	handlers_for,
	retry_delay,
)

AT = datetime(2026, 11, 14, 9, 12, tzinfo=timezone(timedelta(hours=1)))
SHIPMENT = {
	"name": "SHIP-0001",
	"is_return": 0,
	"return_against": None,
	"reference": "SHIP-0001",
	"carrier": "postnl",
	"tracking_number": "3SABCD0000001",
	"tracking_url": "https://track.example.com/3SABCD0000001",
	"status": "CREATED",
}
PARCEL = {
	"name": "SP-00042",
	"carrier": "postnl",
	"tracking_number": "3SABCD1234567",
	"tracking_url": "https://track.example.com/3SABCD1234567",
	"status": "PRE_ANNOUNCED",
	# Whatever else the caller passes is never copied into the payload.
	"address_line1": "Kerkstraat 12a",
	"contact": "Jan Jansen",
}


def payload(**overrides):
	values = {
		"id": "SE-2026-000123",
		"type": "label_created",
		"occurred_at": AT,
		"shipment": SHIPMENT,
		"parcel": PARCEL,
		"delivery_notes": ["DN-0007"],
	}
	return build_payload(**{**values, **overrides})


class TestPayload(unittest.TestCase):
	def test_schema_1(self):
		self.assertEqual(
			payload(),
			{
				"schema": 1,
				"id": "SE-2026-000123",
				"type": "label_created",
				"occurred_at": "2026-11-14T09:12:00+01:00",
				"shipment": "SHIP-0001",
				"is_return": False,
				"return_against": None,
				"parcel": "SP-00042",
				"carrier": "postnl",
				"tracking_number": "3SABCD1234567",
				"tracking_url": "https://track.example.com/3SABCD1234567",
				"status": "PRE_ANNOUNCED",
				"references": {"delivery_notes": ["DN-0007"], "si_reference": "SHIP-0001"},
			},
		)
		self.assertEqual(tuple(payload()), FIELDS)

	def test_no_personal_data(self):
		text = repr(payload())
		for value in ("Kerkstraat", "Jan Jansen", "address", "contact", "email", "phone"):
			with self.subTest(value=value):
				self.assertNotIn(value, text)

	def test_shipment_level_event(self):
		event = payload(type="label_failed", parcel=None, extra={"will_retry": True})
		self.assertEqual(
			(event["parcel"], event["tracking_number"], event["status"], event["will_retry"]),
			(None, "3SABCD0000001", "CREATED", True),
		)

	def test_return(self):
		event = payload(shipment={**SHIPMENT, "is_return": 1, "return_against": "SHIP-0000"})
		self.assertEqual((event["is_return"], event["return_against"]), (True, "SHIP-0000"))

	def test_empty_values_are_null(self):
		event = payload(shipment={"name": "SHIP-0002", "reference": ""}, parcel=None, delivery_notes=())
		self.assertEqual(
			[event[key] for key in ("carrier", "tracking_number", "tracking_url", "status")], [None] * 4
		)
		self.assertEqual(event["references"], {"delivery_notes": [], "si_reference": None})

	def test_extra_adds_fields(self):
		self.assertEqual(payload(extra={"reason": "Printed by mistake"})["reason"], "Printed by mistake")

	def test_building_errors_raise(self):
		cases = {
			"unknown type": {"type": "label_printed"},
			"naive time": {"occurred_at": AT.replace(tzinfo=None)},
			"replaces a field": {"extra": {"status": "DELIVERED"}},
			"no id": {"id": ""},
			"no shipment": {"shipment": {"name": None}},
		}
		for case, overrides in cases.items():
			with self.subTest(case), self.assertRaises(ValueError):
				payload(**overrides)

	def test_every_phase_1_type(self):
		self.assertEqual(len(EVENT_TYPES), 13)
		for type in EVENT_TYPES:
			self.assertEqual(payload(type=type)["type"], type)


class TestRetryDelay(unittest.TestCase):
	def test_schedule_then_dead(self):
		minutes = [retry_delay(attempts) for attempts in range(1, MAX_ATTEMPTS)]
		self.assertEqual([delay.total_seconds() / 60 for delay in minutes], [1, 5, 30, 120, 360, 360, 360])
		self.assertEqual(MAX_ATTEMPTS, 8)
		self.assertIsNone(retry_delay(8))
		self.assertIsNone(retry_delay(9))

	def test_needs_a_failed_attempt(self):
		with self.assertRaises(ValueError):
			retry_delay(0)


class TestHandlersFor(unittest.TestCase):
	def test_type_then_wildcard_each_once(self):
		hooks = {"label_created": ["a.one", "a.two"], "delivered": ["a.three"], "*": ["a.any", "a.one"]}
		self.assertEqual(handlers_for(hooks, "label_created"), ["a.one", "a.two", "a.any"])
		self.assertEqual(handlers_for(hooks, "in_transit"), ["a.any", "a.one"])

	def test_no_hooks(self):
		self.assertEqual(handlers_for(None, "delivered"), [])
		self.assertEqual(handlers_for({"delivered": []}, "delivered"), [])
