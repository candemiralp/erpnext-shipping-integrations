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

from ...core.enums import Environment
from ...core.errors import CapabilityError, CarrierServerError
from ...core.model import AccountConfig, Address, LabelResult, ParcelLabel, ShipmentRequest

BASE_URLS = {
	Environment.SANDBOX: "https://api-sandbox.postnl.nl",
	Environment.PRODUCTION: "https://api.postnl.nl",
}
SHIPMENT_PATH = "/shipment/delivery/v4/labelconfirm"
BARCODE_PATH = "/shipment/delivery/v4/barcode"
TRACK_AND_TRACE_URL = "https://jouw.postnl.nl/track-and-trace/{barcode}-{country}-{postcode}"

ORIGIN = "NL"
DOMESTIC = frozenset({"NL", "BE"})  # domestic services and multicollo
EU = frozenset({"DE"})  # Parcel EU: a bundle instead of services, one parcel per shipment
DESTINATIONS = DOMESTIC | EU
MAX_WEIGHT_KG = Decimal("31.5")
MAX_ITEMS = 50
LABEL_SETTINGS = {"outputType": "pdf", "pageOrientation": "portrait", "resolution": "200"}


@dataclass(frozen=True)
class Product:
	countries: frozenset[str]
	services: Mapping[str, Any] = field(default_factory=dict)
	bundle: str | None = None  # internationalShipmentData.bundle
	insured: bool = False  # sends the request's insured value as services.insuredValue
	max_insured: Decimal | None = None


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


def products(account: AccountConfig, request: ShipmentRequest) -> tuple[list[Product], list[str]]:
	"""The products for the request's service and options, and every problem with the mapped rows.
	A service without a row is not listed here: `available_services` already leaves it out."""
	country = request.receiver.country
	found, problems = [], []
	for service in sorted(request.services, key=lambda s: s.value):
		row = account.product_map.get((request.direction, country, service))
		if row is None:
			continue
		for token in (part.strip() for part in row.split("+")):
			product = PRODUCTS.get(token)
			if product is None:
				problems.append(
					f"Carrier Account {account.name} maps {service.value} to {country} to {row!r}: "
					f"{token!r} is not a PostNL product ({', '.join(PRODUCTS)})"
				)
			elif country not in product.countries:
				problems.append(
					f"Carrier Account {account.name} maps {service.value} to {country} to {token!r}, "
					f"which PostNL offers only to {', '.join(sorted(product.countries))}"
				)
			else:
				found.append(product)
	bundles = sorted({p.bundle for p in found if p.bundle})
	if len(bundles) > 1:
		problems.append(f"PostNL takes one product per shipment to {country}, got {', '.join(bundles)}")
	if any(p.insured for p in found) and not request.insured_value:
		problems.append("PostNL insured shipments need an insured value of more than 0")
	return found, problems


def products_for(account: AccountConfig, request: ShipmentRequest) -> list[Product]:
	"""Like `products`, but every unmapped service or bad row raises `CapabilityError`."""
	country = request.receiver.country
	found, problems = products(account, request)
	missing = [
		s.value
		for s in sorted(request.services, key=lambda s: s.value)
		if (request.direction, country, s) not in account.product_map
	]
	if missing:
		problems.insert(
			0, f"Carrier Account {account.name} has no PostNL product for {', '.join(missing)} to {country}"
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
	)


def _compact(value: Any) -> Any:
	"""Drops None, empty strings and empty objects (PostNL rejects empty values), keeps False and 0."""
	if isinstance(value, dict):
		compacted = {key: _compact(item) for key, item in value.items()}
		return {key: item for key, item in compacted.items() if item not in (None, "", {}, [])}
	if isinstance(value, list):
		return [_compact(item) for item in value]
	return value
