"""Smoke test (story 14): the integration end to end against a carrier's **sandbox**.

	bench --site X execute shipping_integrations.shipping.smoke.run --kwargs "{'account': 'PostNL Sandbox'}"

It talks to the adapter directly, so it writes no Shipment, parcel or other ERPNext document (the
carrier calls are logged to Shipping Log as usual). Each step prints PASS, FAIL or SKIP; a failed step
never stops the others. The labels are saved to a temporary folder for a test print.

Carrier-neutral: what it asks for follows the adapter's capabilities and the account's product map.
"""

import dataclasses
import os
import re
import tempfile
from decimal import Decimal

import frappe
from frappe import _
from frappe.utils import now_datetime

from .core.enums import Direction, Environment, ServiceLevel
from .core.errors import ShippingError
from .core.model import Address, Parcel, ShipmentRequest
from .services import accounts
from .services.requests import _company_address, _Problems

PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
OUTBOUND_COUNTRIES = ("NL", "BE", "DE")

# Fictional consumers, one per country (sandbox only).
TEST_ADDRESSES = {
	"NL": ("Kerkstraat", "1", "1012AB", "Amsterdam", "+31612345678"),
	"BE": ("Grote Markt", "1", "2000", "Antwerpen", "+32470123456"),
	"DE": ("Hauptstrasse", "1", "10115", "Berlin", "+4915112345678"),
}


def run(account: str) -> dict:
	"""Run every step against Carrier Account `account` (Sandbox only); returns
	`{ok, folder, steps: [{step, result, detail}]}`."""
	if frappe.session.user != "Administrator" and "Shipping Manager" not in frappe.get_roles():
		frappe.throw(_("Only a Shipping Manager can do this."), frappe.PermissionError)
	row = frappe.db.get_value(
		"Carrier Account",
		account,
		["name", "company", "environment", "sender_address", "return_address"],
		as_dict=True,
	)
	if not row:
		frappe.throw(_("Carrier Account {0} not found").format(account), frappe.DoesNotExistError)
	if row.environment != Environment.SANDBOX.value:
		frappe.throw(
			_("The smoke test runs against a Sandbox Carrier Account only; {0} is {1}.").format(
				frappe.bold(account), row.environment
			)
		)
	return Smoke(row).run()


class Smoke:
	def __init__(self, row):
		self.row = row
		self.steps: list[dict] = []
		self.tracking_numbers: list[str] = []
		self.folder = tempfile.mkdtemp(prefix="si-smoke-")
		self.stamp = now_datetime().strftime("%H%M%S")

	def run(self) -> dict:
		self.step("token", self.token)
		try:
			self.config = accounts.get_account_config(self.row.name)
			self.adapter = accounts.get_adapter(self.config, reference=("Carrier Account", self.row.name))
		except Exception as exc:  # e.g. the carrier's adapter isn't installed: nothing else can run
			self.record("adapter", FAIL, _describe(exc))
			return self.result()

		sender = self.company_address(self.row.sender_address, "Sender")
		for country in OUTBOUND_COUNTRIES:
			self.step(
				f"outbound {country}", lambda country=country: self.label(Direction.OUTBOUND, sender, country)
			)
		self.step("2 parcels NL", lambda: self.label(Direction.OUTBOUND, sender, "NL", parcels=2))

		origins = sorted(
			{
				country
				for direction, country, _service in self.config.product_map
				if direction == Direction.RETURN
			}
		)
		if not origins:
			self.record("return", SKIP, _("the account has no return products"))
		returns_to = self.company_address(self.row.return_address or self.row.sender_address, "Receiver")
		for origin in origins:
			self.step(
				f"return {origin}", lambda origin=origin: self.label(Direction.RETURN, returns_to, origin)
			)

		self.step("tracking", self.tracking)
		if self.adapter.capabilities.tracking_push:
			self.record("webhook signature", SKIP, _("no webhook self-test yet (story 10)"))
		else:
			self.record("webhook signature", SKIP, _("the carrier has no webhooks"))
		return self.result()

	# --- Steps

	def token(self) -> str:
		outcome = accounts.test_connection(self.row.name)
		if not outcome["ok"]:
			raise SmokeFailure(outcome["message"])
		return outcome["message"]

	def label(self, direction: Direction, company, country: str, parcels: int = 1) -> str:
		if company is None:
			raise SmokeFailure(_("the Carrier Account's address is missing or invalid"))
		consumer = consumer_address(country)
		sender, receiver = (company, consumer) if direction == Direction.OUTBOUND else (consumer, company)
		service = self.service(direction, sender.country, receiver.country)
		request = ShipmentRequest(
			reference=f"SMK{self.stamp}{direction.value[0]}{country}{parcels}",
			direction=direction,
			sender=sender,
			receiver=receiver,
			parcels=tuple(Parcel(i, Decimal("1.0"), None, None, None) for i in range(1, parcels + 1)),
			service=service,
			options=frozenset(),
			label_format=self.config.label_format,
			insured_value=None,
		)
		if violations := self.adapter.validate(self.config, request):
			raise SmokeFailure("; ".join(violations))
		if self.adapter.capabilities.reserve_tracking_numbers:
			numbers = self.adapter.reserve_tracking_numbers(self.config, request, parcels)
			request = dataclasses.replace(request, reserved_tracking_numbers=numbers)
		result = self.adapter.create_labels(self.config, request)
		if len(result.parcels) != parcels:
			raise SmokeFailure(_("asked for {0} label(s), got {1}").format(parcels, len(result.parcels)))
		names = []
		for label in result.parcels:
			self.tracking_numbers.append(label.tracking_number)
			names.append(self.save(f"{request.reference}-{label.index}-{label.tracking_number}", label.label))
			if label.return_code_label:
				self.save(f"{request.reference}-{label.index}-code", label.return_code_label)
		return ", ".join(names)

	def tracking(self) -> str:
		if not self.adapter.capabilities.tracking_pull:
			raise SmokeSkip(_("the carrier has no tracking to fetch"))
		if not self.tracking_numbers:
			raise SmokeSkip(_("no label was created"))
		events = self.adapter.fetch_tracking(self.config, self.tracking_numbers)
		return _("{0} event(s) for {1} parcel(s)").format(len(events), len(self.tracking_numbers))

	# --- Helpers

	def service(self, direction: Direction, origin: str, destination: str) -> ServiceLevel:
		available = self.adapter.available_services(
			self.config, origin=origin, destination=destination, direction=direction
		)
		if not available:
			raise SmokeFailure(
				_("no product for {0} from {1} to {2}").format(direction.value, origin, destination)
			)
		return (
			ServiceLevel.STANDARD
			if ServiceLevel.STANDARD in available
			else sorted(available, key=lambda level: level.value)[0]
		)

	def company_address(self, address: str | None, role: str) -> Address | None:
		problems = _Problems()
		domain, _country = _company_address(address, self.row, role, problems)
		if problems.messages:
			self.record(f"{role.lower()} address", FAIL, "; ".join(problems.messages))
		return domain

	def save(self, name: str, content: bytes) -> str:
		filename = re.sub(r"[^A-Za-z0-9_-]", "_", name) + ".pdf"
		# The name is reduced to [A-Za-z0-9_-] above and the folder is our own mkdtemp: no traversal.
		with open(os.path.join(self.folder, filename), "wb") as file:  # nosemgrep
			file.write(content)
		return filename

	def step(self, name: str, function) -> None:
		try:
			detail = function()
		except SmokeSkip as exc:
			self.record(name, SKIP, str(exc))
		except Exception as exc:  # reported as a FAIL; the next step runs
			self.record(name, FAIL, _describe(exc))
		else:
			self.record(name, PASS, detail)

	def record(self, step: str, result: str, detail: str | None) -> None:
		self.steps.append({"step": step, "result": result, "detail": detail or ""})
		print(f"{result} {step}: {detail or ''}")

	def result(self) -> dict:
		ok = all(step["result"] != FAIL for step in self.steps)
		print(f"{'PASS' if ok else 'FAIL'}: labels saved to {self.folder}")
		return {"ok": ok, "folder": self.folder, "steps": self.steps}


class SmokeFailure(Exception):
	pass


class SmokeSkip(Exception):
	pass


def consumer_address(country: str) -> Address:
	street, number, postal_code, city, phone = TEST_ADDRESSES[country]
	return Address(
		name="Smoke Test",
		company=None,
		street=street,
		house_number=number,
		house_number_addition=None,
		postal_code=postal_code,
		city=city,
		country=country,
		email="smoke-test@example.com",
		phone=phone,
	)


def _describe(exc: BaseException) -> str:
	if isinstance(exc, ShippingError):
		violations = exc.details.get("violations")
		return "; ".join(violations) if violations else exc.message
	return f"{type(exc).__name__}: {exc}"
