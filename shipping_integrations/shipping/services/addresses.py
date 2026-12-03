"""Address hooks and the **Check for shipping** button: street and house number for labels."""

import re

import frappe
from frappe import _

from ..core.address import SUPPORTED_COUNTRIES, normalize_postcode, street_parts, unsupported_country
from ..core.errors import ShippingValidationError

SPLIT_FIELDS = ("si_street", "si_house_number", "si_house_number_addition")
SHIPPING_ROLES = ("Shipping User", "Shipping Manager")


def validate(doc, method=None):
	"""A split that no longer matches Address Line 1 must never win over parsing it."""
	if doc.flags.si_address_checked:
		return
	split_changed = any(doc.has_value_changed(field) for field in SPLIT_FIELDS)
	line_changed = not doc.is_new() and any(
		doc.has_value_changed(field) for field in ("address_line1", "country")
	)
	if line_changed and not split_changed:
		for field in SPLIT_FIELDS:
			doc.set(field, None)
	if line_changed or split_changed:
		doc.si_address_verified = 0


@frappe.whitelist()
def check_address(name: str) -> dict:
	"""The split the label would use (the `si_` fields, or parsed), the normalised postcode and
	every problem. Problems are returned, not thrown, so the form can show them next to the split."""
	frappe.only_for(SHIPPING_ROLES)
	doc = frappe.get_doc("Address", name)
	doc.check_permission("read")
	return check(doc)


@frappe.whitelist(methods=["POST"])
def confirm_address(name: str, street: str, house_number: str, house_number_addition: str | None = None):
	frappe.only_for(SHIPPING_ROLES)
	doc = frappe.get_doc("Address", name)
	doc.check_permission("write")
	street, house_number = (street or "").strip(), (house_number or "").strip()
	if not street or not re.fullmatch(r"[0-9]+", house_number):
		frappe.throw(_("Street and a House Number of digits only are required"))
	doc.update(
		{
			"si_street": street,
			"si_house_number": house_number,
			"si_house_number_addition": (house_number_addition or "").strip() or None,
			"si_address_verified": 1,
		}
	)
	doc.flags.si_address_checked = True
	doc.save()
	return check(doc)


def check(doc) -> dict:
	country = (frappe.db.get_value("Country", doc.country, "code") or "").upper()
	result = {
		"country": country,
		"street": None,
		"house_number": None,
		"house_number_addition": None,
		"postal_code": None,
		"from_fields": bool(doc.si_street or doc.si_house_number),
		"problems": [],
	}
	if country not in SUPPORTED_COUNTRIES:
		result["problems"].append(unsupported_country(country).message)
		return result

	try:
		result["street"], result["house_number"], result["house_number_addition"] = street_parts(
			doc.as_dict(), country
		)
	except ShippingValidationError as exc:
		result["problems"] += exc.violations
		result["street"], result["house_number"], result["house_number_addition"] = _partial_split(doc)
	result["postal_code"] = normalize_postcode(doc.pincode, country)
	if not result["postal_code"]:
		result["problems"].append(f"Postcode {doc.pincode or ''!r} is invalid for {country}")
	return result


def _partial_split(doc) -> tuple[str | None, str | None, str | None]:
	"""What the dialog can pre-fill when the split fails: the `si_` fields filled so far, or Address
	Line 1 as the street when it holds no digit (a street name without its number). A line with
	digits is left out: which part is the number is exactly what couldn't be worked out."""
	if doc.si_street or doc.si_house_number:
		return (
			(doc.si_street or "").strip() or None,
			(doc.si_house_number or "").strip() or None,
			(doc.si_house_number_addition or "").strip() or None,
		)
	line = (doc.address_line1 or "").strip()
	return (line if line and not re.search(r"\d", line) else None), None, None
