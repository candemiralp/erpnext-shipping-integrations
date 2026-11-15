"""A Shipment as a carrier-neutral `ShipmentRequest`.

Validation only: the adapter is built without an HTTP client, so nothing here can call the
carrier. Every problem is collected, so the user sees all of them in one message.
"""

import json
from decimal import Decimal

import frappe
from frappe.utils import cint, flt

from ..core.address import SUPPORTED_COUNTRIES, to_domain_address
from ..core.enums import Direction, ServiceLevel
from ..core.errors import CapabilityError, ShippingValidationError
from ..core.model import Address, Parcel, ShipmentRequest
from . import registry
from .accounts import get_account_config

ADDRESS_FIELDS = (
	"name",
	"address_line1",
	"address_line2",
	"city",
	"pincode",
	"country",
	"email_id",
	"phone",
	"si_street",
	"si_house_number",
	"si_house_number_addition",
)


class _Problems:
	def __init__(self):
		self.messages: list[str] = []
		self.unsupported = False  # at least one is a capability problem

	def add(self, message: str, *, unsupported: bool = False):
		self.messages.append(message)
		self.unsupported = self.unsupported or unsupported

	def raise_if_any(self, shipment: str):
		if not self.messages:
			return
		details = {"shipment": shipment, "violations": list(self.messages)}
		if self.unsupported:
			raise CapabilityError("; ".join(self.messages), details=details)
		raise ShippingValidationError(self.messages, details={"shipment": shipment})


def build_request(shipment) -> ShipmentRequest:
	"""The request for `shipment` (a Shipment doc). Raises `CapabilityError` when anything is
	unsupported, else `ShippingValidationError`; either way `details["violations"]` lists every problem."""
	problems = _Problems()
	where = f"Shipment {shipment.name}"
	account_name = shipment.si_carrier_account
	account = account_name and frappe.db.get_value(
		"Carrier Account",
		account_name,
		["name", "enabled", "company", "sender_address", "return_address"],
		as_dict=True,
	)
	if not account:
		problems.add(f"{where}: Carrier Account {account_name or ''!r} not found")
		problems.raise_if_any(shipment.name)
	if not account.enabled:
		problems.add(f"Carrier Account {account_name} is disabled")
	config = get_account_config(account_name)
	adapter = registry.get_adapter(config.carrier)(None)

	# Returns (story 12) swap the sides: the customer is the pickup side and the company side is the
	# account's return address.
	direction = Direction.RETURN if cint(shipment.si_is_return) else Direction.OUTBOUND
	outbound = direction == Direction.OUTBOUND
	company_role, customer_role = ("Sender", "Delivery") if outbound else ("Delivery", "Sender")
	company = _company_address(
		account.sender_address if outbound else (account.return_address or account.sender_address),
		account,
		company_role,
		problems,
	)
	customer = _customer_address(shipment, "delivery" if outbound else "pickup", customer_role, problems)
	(sender, origin), (receiver, destination) = (company, customer) if outbound else (customer, company)

	parcels = _parcels(shipment, where, problems)
	if len(parcels) > 1 and not adapter.capabilities.multi_parcel:
		problems.add(
			f"{where}: carrier {config.carrier} takes one parcel per shipment, this one has {len(parcels)}",
			unsupported=True,
		)

	service, options = _services(shipment, where, problems)
	if service and origin in SUPPORTED_COUNTRIES and destination in SUPPORTED_COUNTRIES:
		available = adapter.available_services(
			config, origin=origin, destination=destination, direction=direction
		)
		route = f"from {origin} to {destination}"
		if not available:
			problems.add(
				f"{where}: carrier {config.carrier} does not ship {direction.value} {route}", unsupported=True
			)
		elif missing := (options | {service}) - available:
			names = ", ".join(sorted(s.value for s in missing))
			problems.add(f"{where}: not available with {config.carrier} {route}: {names}", unsupported=True)
	problems.raise_if_any(shipment.name)

	services = options | {service}
	try:
		request = ShipmentRequest(
			reference=shipment.si_reference or shipment.name,
			direction=direction,
			sender=sender,
			receiver=receiver,
			parcels=tuple(parcels),
			service=service,
			options=options,
			label_format=config.label_format,
			insured_value=_decimal(shipment.value_of_goods, 2) if ServiceLevel.INSURED in services else None,
		)
	except ShippingValidationError as exc:
		for violation in exc.violations:
			problems.add(f"{where}: {violation}")
		problems.raise_if_any(shipment.name)

	for violation in adapter.validate(config, request):
		problems.add(f"{where}: {violation}")
	problems.raise_if_any(shipment.name)
	return request


def _company_address(address_name, account, role, problems) -> tuple[Address | None, str | None]:
	if not address_name:
		problems.add(f"Carrier Account {account.name}: set a Sender Address")
		return None, None
	address = _address_doc(address_name, role, problems)
	if not address:
		return None, None
	contact = {
		"name": account.company,
		"company": account.company,
		"email": address.email_id,
		"phone": address.phone,
	}
	return _domain_address(address, contact, role, problems)


def _customer_address(shipment, side, role, problems) -> tuple[Address | None, str | None]:
	"""The customer's address from the Shipment's `side` ("delivery", or "pickup" for a return)."""
	address_name = shipment.get(f"{side}_address_name")
	if not address_name:
		problems.add(f"Shipment {shipment.name}: {side.title()} Address is required")
		return None, None
	address = _address_doc(address_name, role, problems)
	if not address:
		return None, None

	contact = frappe._dict()
	if contact_name := shipment.get(f"{side}_contact_name"):
		contact = (
			frappe.db.get_value(
				"Contact",
				contact_name,
				["full_name", "first_name", "last_name", "email_id", "mobile_no", "phone"],
				as_dict=True,
			)
			or frappe._dict()
		)
	party_type = shipment.get("delivery_to_type" if side == "delivery" else "pickup_from_type")
	party = shipment.get("delivery_to" if side == "delivery" else "pickup") or shipment.get(
		f"{side}_{frappe.scrub(party_type or '')}"
	)
	name = (
		contact.full_name
		or " ".join(part for part in (contact.first_name, contact.last_name) if part)
		or party
	)
	resolved = {
		"name": name,
		"company": party if party and party != name else None,
		"email": contact.email_id or shipment.get(f"{side}_contact_email") or address.email_id,
		"phone": contact.mobile_no or contact.phone or address.phone,
	}
	return _domain_address(address, resolved, role, problems)


def _address_doc(name, role, problems):
	address = frappe.db.get_value("Address", name, ADDRESS_FIELDS, as_dict=True)
	if not address:
		problems.add(f"{role} address {name} not found")
	return address


def _domain_address(address, contact, role, problems) -> tuple[Address | None, str]:
	country = (frappe.db.get_value("Country", address.country, "code") or "").upper()
	try:
		return to_domain_address(address, contact, country_code=country, role=role), country
	except CapabilityError as exc:
		problems.add(exc.message, unsupported=True)
	except ShippingValidationError as exc:
		for violation in exc.violations:
			problems.add(violation)
	return None, country


def _parcels(shipment, where, problems) -> list[Parcel]:
	rows = shipment.get("shipment_parcel") or []
	if not rows:
		problems.add(f"{where}: add at least one parcel")
	parcels = []
	for row in rows:
		weight, count = flt(row.weight, 3), cint(row.count)
		if weight <= 0:
			problems.add(f"{where}, parcel row {row.idx}: Weight (kg) is required and must be more than 0")
		if count < 1:
			problems.add(f"{where}, parcel row {row.idx}: Count must be at least 1")
		if weight <= 0 or count < 1:
			continue
		for _ in range(count):
			parcels.append(
				Parcel(
					index=len(parcels) + 1,
					weight_kg=_decimal(weight, 3),
					length_cm=_dimension(row.length),
					width_cm=_dimension(row.width),
					height_cm=_dimension(row.height),
				)
			)
	return parcels


def _services(shipment, where, problems) -> tuple[ServiceLevel | None, frozenset[ServiceLevel]]:
	service = None
	try:
		service = ServiceLevel(shipment.si_service_level or ServiceLevel.STANDARD.value)
	except ValueError:
		problems.add(f"{where}: unknown Service Level {shipment.si_service_level!r}")

	raw = (shipment.si_options or "").strip()
	try:
		values = json.loads(raw) if raw else []
	except ValueError:
		values = None
	if not (isinstance(values, list) and all(isinstance(value, str) for value in values)):
		problems.add(f'{where}: Options must be a JSON list of service levels, e.g. ["SIGNATURE"]')
		return service, frozenset()

	known = {level.value for level in ServiceLevel}
	if unknown := [value for value in values if value not in known]:
		problems.add(f"{where}: unknown Options {', '.join(repr(value) for value in unknown)}")
	return service, frozenset(ServiceLevel(value) for value in values if value in known)


def _dimension(value) -> Decimal | None:
	return _decimal(value, 1) if flt(value) > 0 else None


def _decimal(value, precision: int) -> Decimal:
	return Decimal(str(flt(value, precision)))
