"""PostNL v4 requests and responses (pure). Spec: `docs/carriers/postnl/`; decisions in ADR-008.

A Carrier Account's product map holds descriptive product tokens (`PRODUCTS`), joined with `+` when
one service needs several, e.g. `signature+stated_address_only`.
"""

import base64
import binascii
from collections.abc import Mapping
from dataclasses import dataclass, field
from decimal import ROUND_CEILING, ROUND_HALF_UP, Decimal
from typing import Any

from ...core.enums import Direction, Environment, ParcelStatus
from ...core.errors import CapabilityError, CarrierServerError
from ...core.model import AccountConfig, Address, LabelResult, ParcelLabel, ShipmentRequest

BASE_URLS = {
	Environment.SANDBOX: "https://api-sandbox.postnl.nl",
	Environment.PRODUCTION: "https://api.postnl.nl",
}
SHIPMENT_PATH = "/shipment/delivery/v4/labelconfirm"
RETURN_PATH = "/shipment/delivery/v4/return/generate"  # Return v4 (ADR-017)
BARCODE_PATH = "/shipment/delivery/v4/barcode"
STATUS_PATH = "/shipment/v2/status/barcode/{barcode}"  # Shippingstatus v2: v4 doesn't exist yet (ADR-014)
TRACK_AND_TRACE_URL = "https://jouw.postnl.nl/track-and-trace/{barcode}-{country}-{postcode}"

ORIGIN = "NL"
DOMESTIC = frozenset({"NL", "BE"})  # domestic services and multicollo
EU = frozenset({"DE"})  # Parcel EU: a bundle instead of services, one parcel per shipment
DESTINATIONS = DOMESTIC | EU
# Return v4 routes: NL→NL, NL→BE, BE→BE, BE→NL. No international returns yet, so none from DE (ADR-017).
RETURN_ORIGINS = frozenset({"NL", "BE"})
RETURN_DESTINATIONS = frozenset({"NL", "BE"})
MAX_WEIGHT_KG = Decimal("31.5")
MAX_ITEMS = 50
LABEL_SETTINGS = {"outputType": "pdf", "pageOrientation": "portrait", "resolution": "200"}


P = ParcelStatus

# PostNL's T&T status codes (`docs/carriers/postnl/shippingstatus-v2-tt-status-codes.md`), all of them.
POSTNL_STATUS_MAP: dict[str, ParcelStatus] = {
	# 1, Collectie
	"1": P.PRE_ANNOUNCED,  # Shipment pre-alerted
	"13": P.PRE_ANNOUNCED,  # Pre-alerted, not yet accepted
	"2": P.HANDED_OVER,  # Shipment accepted
	"3": P.HANDED_OVER,  # Shipment collected
	"4": P.EXCEPTION,  # Shipment not collected
	"14": P.EXCEPTION,  # Pre-alerted, definitely not accepted
	"15": P.EXCEPTION,  # Missing collection
	"18": P.EXCEPTION,  # Definitely missing
	"19": P.EXCEPTION,  # Shipment rejected
	# 2, Sortering
	"5": P.IN_TRANSIT,  # Shipment sorted
	"6": P.EXCEPTION,  # Shipment not sorted
	"16": P.EXCEPTION,  # Missing in sorting
	"21": P.IN_TRANSIT,  # Shipment in storage
	# 3, Distributie
	"7": P.OUT_FOR_DELIVERY,  # Shipment out for delivery
	"8": P.EXCEPTION,  # Shipment not delivered
	"9": P.IN_TRANSIT,  # Shipment at customs
	"17": P.EXCEPTION,  # Missing in distribution
	"20": P.IN_TRANSIT,  # Shipment in clearance process
	# 4, Afgeleverd
	"11": P.DELIVERED,  # Shipment delivered
	"12": P.AVAILABLE_FOR_PICKUP,  # Shipment at pick-up location
	"22": P.DELIVERED,  # Shipment picked up from post office
	"23": P.HANDED_OVER,  # Pick-up order collected (from the sender)
}
IGNORED_STATUS_CODES = frozenset({"99"})  # "Not applicable"
# Unknown codes: only the sorting phase is clearly in transit; anything else needs a look.
IN_TRANSIT_PHASES = frozenset({"2"})

# Events whose status code says "delivered" although the parcel came back to the sender. On a return
# shipment (Return v4) they are the delivery to us (ADR-018).
RETURNED_EVENTS = frozenset({"I07", "J63", "X24"})
# Events that start the way back to the sender: a "delivered" status after one is the return.
RETURN_EVENTS = RETURNED_EVENTS | frozenset(
	{
		"H01", "H02", "H03", "H04", "H05", "H07", "H08", "H09", "H10", "H12", "H15", "H16", "H17",
		"H18", "H20", "H22", "H24", "H35", "H38", "H51", "H52", "K43", "X22", "Y16", "Y18", "Y19",
		"Y20", "Y21", "Y40", "Y47",
	}
)  # fmt: skip
# The way back to the sender without the arrival: after one of these, a return shipment's "delivered" is
# the parcel back at the customer, not with us. The return-specific A10 (label generated), X81, X20 and
# X21 (return received) ride on status codes 1 and 5, which already map (ADR-018).
GOING_BACK_EVENTS = RETURN_EVENTS - RETURNED_EVENTS


def parcel_status(code: str, phase: str | None) -> tuple[ParcelStatus | None, bool]:
	"""(canonical status, known) for a PostNL status code. None: the code says nothing (99).
	An unknown code is IN_TRANSIT only in the sorting phase, otherwise EXCEPTION."""
	if code in IGNORED_STATUS_CODES:
		return None, True
	if code in POSTNL_STATUS_MAP:
		return POSTNL_STATUS_MAP[code], True
	return (P.IN_TRANSIT if phase in IN_TRANSIT_PHASES else P.EXCEPTION), False


@dataclass(frozen=True)
class Product:
	countries: frozenset[str]
	services: Mapping[str, Any] = field(default_factory=dict)
	bundle: str | None = None  # internationalShipmentData.bundle
	insured: bool = False  # sends the request's insured value as services.insuredValue
	max_insured: Decimal | None = None
	print_method: str | None = None  # returns: labelSettings.printMethod


PRODUCTS = {
	"standard": Product(DOMESTIC),
	"signature": Product(DOMESTIC, {"deliveryConfirmation": "signature"}),
	"stated_address_only": Product(DOMESTIC, {"statedAddressOnly": True}),
	"age_check_18": Product(frozenset({"NL"}), {"minimalAgeCheck": "18+"}),
	"insured": Product(DOMESTIC, insured=True, max_insured=Decimal(5000)),
	"eu_track_trace": Product(EU, bundle="track_trace"),
	"eu_insured": Product(EU, bundle="insured", max_insured=Decimal(50)),
	"eu_insured_plus": Product(EU, bundle="insured_plus", max_insured=Decimal(500)),
}
# RETURN rows are keyed on the origin (the customer's country).
RETURN_PRODUCTS = {
	"return_label": Product(RETURN_ORIGINS, print_method="consumerPrint"),  # label printed by the customer
	"return_code": Product(RETURN_ORIGINS, print_method="retailPrint"),  # code shown at a PostNL point
}


def customer_country(request: ShipmentRequest) -> str:
	"""The country product rows are keyed on: the destination outbound, the origin for returns."""
	return request.sender.country if request.direction == Direction.RETURN else request.receiver.country


def products(account: AccountConfig, request: ShipmentRequest) -> tuple[list[Product], list[str]]:
	"""The products for the request's service and options, and every problem with the mapped rows.
	A service without a row is not listed here: `available_services` already leaves it out."""
	country = customer_country(request)
	table = RETURN_PRODUCTS if request.direction == Direction.RETURN else PRODUCTS
	kind = "return product" if request.direction == Direction.RETURN else "product"
	found, problems = [], []
	for service in sorted(request.services, key=lambda s: s.value):
		row = account.product_map.get((request.direction, country, service))
		if row is None:
			continue
		for token in (part.strip() for part in row.split("+")):
			product = table.get(token)
			if product is None:
				problems.append(
					f"Carrier Account {account.name} maps {request.direction.value} {service.value} for "
					f"{country} to {row!r}: {token!r} is not a PostNL {kind} ({', '.join(table)})"
				)
			elif country not in product.countries:
				problems.append(
					f"Carrier Account {account.name} maps {request.direction.value} {service.value} for "
					f"{country} to {token!r}, which PostNL offers only for "
					f"{', '.join(sorted(product.countries))}"
				)
			else:
				found.append(product)
	bundles = sorted({p.bundle for p in found if p.bundle})
	methods = sorted({p.print_method for p in found if p.print_method})
	if len(methods) > 1:
		problems.append(
			f"PostNL takes one return product per return from {country}, got {', '.join(methods)}"
		)
	if len(bundles) > 1:
		problems.append(f"PostNL takes one product per shipment to {country}, got {', '.join(bundles)}")
	if any(p.insured for p in found) and not request.insured_value:
		problems.append("PostNL insured shipments need an insured value of more than 0")
	return found, problems


def products_for(account: AccountConfig, request: ShipmentRequest) -> list[Product]:
	"""Like `products`, but every unmapped service or bad row raises `CapabilityError`."""
	country = customer_country(request)
	found, problems = products(account, request)
	missing = [
		s.value
		for s in sorted(request.services, key=lambda s: s.value)
		if (request.direction, country, s) not in account.product_map
	]
	if missing:
		problems.insert(
			0,
			f"Carrier Account {account.name} has no PostNL {request.direction.value} product for "
			f"{', '.join(missing)} for {country}",
		)
	if problems:
		raise CapabilityError("; ".join(problems), details={"account": account.name, "violations": problems})
	return found


def customer(account: AccountConfig) -> dict[str, str]:
	codes = account.customer_codes
	if not (codes.get("customer_code") and codes.get("customer_number")):
		raise CapabilityError(
			f"Carrier Account {account.name} needs a PostNL customer code and customer number",
			details={"account": account.name},
		)
	return {"customerNumber": codes["customer_number"], "customerCode": codes["customer_code"]}


def to_postnl_shipment(request: ShipmentRequest, account: AccountConfig) -> dict[str, Any]:
	"""The Shipment v4 (`labelconfirm`) body. Raises `CapabilityError` for an unmapped service."""
	services: dict[str, Any] = {}
	bundle = None
	for product in products_for(account, request):
		services.update(product.services)
		if product.insured:
			services["insuredValue"] = float(request.insured_value)
		bundle = product.bundle or bundle

	sender, receiver = request.sender, request.receiver
	eu = receiver.country in EU
	return _compact(
		{
			"sender": {
				**customer(account),
				"address": {**_address(sender), "companyName": sender.company or sender.name},
				"contact": {"email": sender.email, "mobileNumber": sender.phone},
			},
			"receiver": {
				"address": _address(receiver),
				# A name is never split: v4 takes the full name in lastName (migration guide).
				"contact": {
					"lastName": receiver.name,
					"email": receiver.email,
					"mobileNumber": receiver.phone,
				},
				"type": ("business" if receiver.company else "consumer") if eu else None,
			},
			"shipmentType": "parcel",
			"items": [_item(request, parcel) for parcel in request.parcels],
			"services": services,
			"internationalShipmentData": {"bundle": bundle},
			"labelSettings": dict(LABEL_SETTINGS),
		}
	)


def barcodes(payload: Any, count: int) -> tuple[str, ...]:
	"""The barcodes of a Barcode v4 response; exactly `count` of them."""
	numbers = payload.get("barcodes") if isinstance(payload, dict) else None
	if not (isinstance(numbers, list) and all(isinstance(n, str) and n for n in numbers)):
		raise CarrierServerError("PostNL returned no barcodes", details={"operation": "barcode"})
	if len(numbers) != count or len(set(numbers)) != count:
		raise CarrierServerError(
			f"PostNL returned {len(set(numbers))} barcodes for {count} parcels",
			details={"operation": "barcode"},
		)
	return tuple(numbers)


def from_postnl_labels(payload: Any, request: ShipmentRequest) -> LabelResult:
	"""One `ParcelLabel` per parcel from a Shipment v4 response, or `CarrierServerError`."""
	details = {"reference": request.reference}
	items = payload.get("items") if isinstance(payload, dict) else None
	if not isinstance(items, list):
		raise CarrierServerError("PostNL returned a label response without items", details=details)
	items = [item for item in items if isinstance(item, dict)]
	count = len(request.parcels)
	if len(items) != count:
		raise CarrierServerError(f"PostNL returned {len(items)} labels for {count} parcels", details=details)

	reserved = request.reserved_tracking_numbers
	if reserved:
		index_of = {number: index for index, number in enumerate(reserved, start=1)}
		indexed = []
		for item in items:
			if item.get("barcode") not in index_of:
				raise CarrierServerError(
					f"PostNL returned barcode {item.get('barcode')!r}, which was not requested",
					details=details,
				)
			indexed.append((index_of[item["barcode"]], item))
		if len({index for index, _item in indexed}) != count:
			raise CarrierServerError(
				f"PostNL returned the same barcode twice for {count} parcels", details=details
			)
	else:
		indexed = list(enumerate(items, start=1))

	labels = tuple(
		sorted(
			(_parcel_label(index, item, request) for index, item in indexed), key=lambda label: label.index
		)
	)
	return LabelResult(
		carrier_shipment_id=labels[0].tracking_number,  # parcel 1 is the multicollo parent
		parcels=labels,
		raw_reference=payload.get("traceId") or None,
	)


def parse_error(response: Any) -> list[str]:
	"""Violations from a PostNL error body: RFC 9457 `errors` ({field: [messages]}), else its title,
	else the gateway's `message`. A body that isn't JSON gives none (the client uses a generic one)."""
	try:
		body = response.json()
	except ValueError:
		return []
	if not isinstance(body, dict):
		return []

	violations = []
	errors = body.get("errors")
	if isinstance(errors, dict):
		for name, messages in errors.items():
			for message in messages if isinstance(messages, list) else [messages]:
				if not message:
					continue
				message = str(message)
				known = not name or message.lower().startswith(str(name).lower())
				violations.append(message if known else f"{name}: {message}")
	if not violations:
		violations = [str(body[key]) for key in ("detail", "title", "message") if body.get(key)][:1]
	return violations


def tracking_url(tracking_number: str, postal_code: str | None, country: str | None) -> str | None:
	if not tracking_number:
		return None
	postcode = "".join((postal_code or "").split()).upper()
	return TRACK_AND_TRACE_URL.format(
		barcode=tracking_number, country=(country or "").upper(), postcode=postcode
	)


def grams(weight_kg: Decimal) -> int:
	"""PostNL wants whole grams; rounded up so a label never understates the weight."""
	return int((Decimal(str(weight_kg)) * 1000).to_integral_value(rounding=ROUND_CEILING))


def _millimetres(length_cm: Decimal | None) -> int | None:
	if length_cm is None:
		return None
	return int((Decimal(str(length_cm)) * 10).to_integral_value(rounding=ROUND_HALF_UP))


def _address(address: Address) -> dict[str, Any]:
	return {
		"street": address.street,
		"houseNumber": address.house_number,
		"houseNumberAddition": address.house_number_addition,
		"postalCode": address.postal_code,
		"city": address.city,
		"countryIso": address.country,
		"companyName": address.company,
	}


def _item(request: ShipmentRequest, parcel) -> dict[str, Any]:
	reserved = request.reserved_tracking_numbers
	return {
		"barcode": reserved[parcel.index - 1] if reserved else None,
		"dimensions": {
			"weight": grams(parcel.weight_kg),
			"length": _millimetres(parcel.length_cm),
			"width": _millimetres(parcel.width_cm),
			"height": _millimetres(parcel.height_cm),
		},
		"customerReferences": {"shipmentReference": request.reference},
	}


def _parcel_label(index: int, item: dict, request: ShipmentRequest) -> ParcelLabel:
	barcode = item.get("barcode")
	details = {"reference": request.reference, "parcel": index}
	if not (isinstance(barcode, str) and barcode):
		raise CarrierServerError(f"PostNL returned no barcode for parcel {index}", details=details)
	details["barcode"] = barcode

	labels = [label for label in item.get("labels") or [] if isinstance(label, dict)]
	chosen = [label for label in labels if str(label.get("labelType") or "").lower() == "label"] or labels
	if len(chosen) != 1:
		raise CarrierServerError(
			f"PostNL returned {len(chosen)} labels for parcel {index} ({barcode})", details=details
		)
	content = chosen[0].get("label")
	try:
		pdf = base64.b64decode("".join(content.split()), validate=True)
	except (AttributeError, binascii.Error, ValueError):
		raise CarrierServerError(
			f"PostNL label for parcel {index} ({barcode}) is not valid base64", details=details
		) from None
	if not pdf.startswith(b"%PDF"):
		raise CarrierServerError(f"PostNL label for parcel {index} ({barcode}) is not a PDF", details=details)
	return ParcelLabel(
		index=index,
		tracking_number=barcode,
		label=pdf,
		label_format=request.label_format,
		carrier_label_id=None,
		tracking_url=None,
		partner_tracking_number=item.get("partnerBarcode") or None,  # Parcel EU (DE)
	)


def _compact(value: Any) -> Any:
	"""Drops None, empty strings and empty objects (PostNL rejects empty values), keeps False and 0."""
	if isinstance(value, dict):
		compacted = {key: _compact(item) for key, item in value.items()}
		return {key: item for key, item in compacted.items() if item not in (None, "", {}, [])}
	if isinstance(value, list):
		return [_compact(item) for item in value]
	return value
