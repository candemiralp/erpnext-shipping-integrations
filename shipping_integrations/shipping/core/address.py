"""Address parsing and validation for NL, BE and DE (pure). The parser never guesses: text it
can't split with certainty raises `ShippingValidationError`, and the user fills the `si_` fields."""

import re
from collections.abc import Mapping

from .errors import CapabilityError, ShippingValidationError
from .model import Address

SUPPORTED_COUNTRIES = frozenset({"NL", "BE", "DE"})

_POSTCODES = {
	"NL": re.compile(r"(\d{4}) ?([A-Z]{2})"),
	"BE": re.compile(r"\d{4}"),
	"DE": re.compile(r"\d{5}"),
}

# The street is lazy and the addition anchored, so the house number is the last number token
# that only a valid addition follows: "Straat van de 5e Mei 4", "Platz der 17. Juni 2".
_ADDITION = (
	r"(?P<attached>[A-Za-z]{1,3})"  # 12a, 12bis
	r"| (?P<spaced>[A-Za-z]{1,3})"  # 12 A, 12 bis, 12 hs, 12 III
	r"| ?(?P<separator>[-/]) ?(?P<after>[0-9A-Za-z]{1,4})"  # 12-3, 12 / 3, 1-3
)
_BUS = r"| (?i:bus|boîte|boite|bte) ?(?P<box>[0-9A-Za-z]{1,4})"  # BE: 12 bus 3, 12 boîte 3
_SPLIT = "^(?P<street>.*?\\S)(?: |(?<=\\.))(?P<number>\\d{{1,5}})(?:{})?$"
_SPLITTERS = {
	"NL": re.compile(_SPLIT.format(_ADDITION)),
	"BE": re.compile(_SPLIT.format(_ADDITION + _BUS)),
	"DE": re.compile(_SPLIT.format(_ADDITION)),
}
# A street that itself ends in a house-number-like token means two splits are possible:
# "Kerkstraat 12 a 3", "Kerkstraat 12 3" (12, floor 3?). Years are fine: "Plein 1944 12".
_AMBIGUOUS_STREET = re.compile(r"(?:^| )(?:\d{1,3}|\d+ ?[A-Za-z]{1,3})$")
_LETTER = re.compile(r"[^\W\d_]")
_DIGITS = re.compile(r"[0-9]+")
_SEPARATORS = re.compile(r"[\s,]+")


def unsupported_country(country: str) -> CapabilityError:
	return CapabilityError(
		f"Destination country {country or '(none)'} is not supported yet", details={"country": country}
	)


def split_street(line: str, country: str) -> tuple[str, str, str | None]:
	"""`(street, house_number, addition)` from one address line, e.g. "Kerkstraat 12-3"
	→ `("Kerkstraat", "12", "-3")`. Raises `ShippingValidationError` when not certain."""
	country = (country or "").strip().upper()
	if country not in SUPPORTED_COUNTRIES:
		raise unsupported_country(country)

	text = _SEPARATORS.sub(" ", line or "").strip()
	match = _SPLITTERS[country].fullmatch(text)
	street = match["street"] if match else ""
	if not match or not _LETTER.search(street) or _AMBIGUOUS_STREET.search(street):
		raise ShippingValidationError(
			[
				f"Can't split {text!r} into street and house number. "
				"Fill street and house number on the address."
			],
			details={"line": text, "country": country},
		)

	groups = match.groupdict()
	if groups.get("box"):
		addition = f"bus {groups['box']}"
	elif groups["separator"]:
		addition = f"{groups['separator']}{groups['after']}"
	else:
		addition = groups["attached"] or groups["spaced"]
	return street, match["number"], addition


def normalize_postcode(postcode: str | None, country: str) -> str | None:
	"""The postcode in its canonical form (NL `1234AB`), or None when it is invalid for `country`."""
	pattern = _POSTCODES.get((country or "").strip().upper())
	text = _SEPARATORS.sub(" ", postcode or "").strip().upper()
	match = pattern.fullmatch(text) if pattern else None
	if not match:
		return None
	return "".join(match.groups()) if pattern.groups else match[0]


def street_parts(address: Mapping, country: str) -> tuple[str, str, str | None]:
	"""Street, house number and addition of an Address doc (as a dict). Filled `si_` fields win;
	otherwise `address_line1` is parsed. `address_line2` never becomes the house number."""
	street = (address.get("si_street") or "").strip()
	number = (address.get("si_house_number") or "").strip()
	addition = (address.get("si_house_number_addition") or "").strip() or None
	if not (street or number):
		if not (address.get("address_line1") or "").strip():
			raise ShippingValidationError(["address line 1 is required"])
		return split_street(address["address_line1"], country)

	violations = []
	if not street:
		violations.append("Street is required when House Number is filled")
	if not number:
		violations.append("House Number is required when Street is filled")
	elif not _DIGITS.fullmatch(number):
		violations.append(
			f"House Number {number!r} must contain digits only; put the rest in House Number Addition"
		)
	if violations:
		raise ShippingValidationError(violations)
	return street, number, addition


def to_domain_address(
	address: Mapping, contact: Mapping, *, country_code: str, role: str = "Delivery"
) -> Address:
	"""An `Address` from an Address doc (as a dict) and a resolved contact `{name, company, email,
	phone}`. Every problem is collected, prefixed with the role and the Address name, e.g.
	"Delivery address ADDR-0012: postcode '1234' is invalid for NL"."""
	where = f"{role} address {address.get('name')}"
	country = (country_code or "").strip().upper()
	if country not in SUPPORTED_COUNTRIES:
		error = unsupported_country(country)
		raise CapabilityError(f"{where}: {error.message}", details=error.details)

	violations = []
	try:
		street, number, addition = street_parts(address, country)
	except ShippingValidationError as exc:
		violations += exc.violations
		street, number, addition = "", "", None
	postcode = normalize_postcode(address.get("pincode"), country)
	if not postcode:
		violations.append(f"postcode {address.get('pincode') or ''!r} is invalid for {country}")
	if not (address.get("city") or "").strip():
		violations.append("city is required")
	if not (contact.get("name") or "").strip():
		violations.append("recipient name is required (set a contact)")
	if violations:
		raise ShippingValidationError([f"{where}: {v}" for v in violations])

	try:
		return Address(
			name=contact["name"].strip(),
			company=_text(contact.get("company")),
			street=street,
			house_number=number,
			house_number_addition=addition,
			postal_code=postcode,
			city=address["city"].strip(),
			country=country,
			email=_text(contact.get("email")),
			phone=_text(contact.get("phone")),
		)
	except ShippingValidationError as exc:
		raise ShippingValidationError([f"{where}: {v}" for v in exc.violations]) from None


def _text(value: str | None) -> str | None:
	return (value or "").strip() or None
