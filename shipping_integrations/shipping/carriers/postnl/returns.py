"""PostNL return labels through Return v4 (pure). Spec: `docs/carriers/postnl/return-v4.json`; decisions
in ADR-017.

In a return the consumer is the `sender` and the company the `receiver`, the same roles as our
`ShipmentRequest` for `Direction.RETURN`. One call creates the label and the pre-announcement. The return
period starts then, and the response carries no expiry date, so it's computed from the period.
"""

import base64
import binascii
from datetime import date, timedelta
from typing import Any

from ...core.errors import CapabilityError, CarrierServerError
from ...core.model import AccountConfig, LabelResult, ParcelLabel, ShipmentRequest
from . import mapping

RETURN_PERIOD_DAYS = 35  # PostNL's standard; longer periods need a contract (ADR-017)
LABEL_SETTINGS = {"outputType": "pdf", "pageOrientation": "portrait"}  # no resolution for PDF
LABEL_TYPE = "label"  # the parcel label (A6)
CODE_LABEL_TYPE = "printcodelabel"  # retailPrint: the code the customer shows at a PostNL point


def to_postnl_return(request: ShipmentRequest, account: AccountConfig) -> dict[str, Any]:
	"""The Return v4 body. Raises `CapabilityError` for an unmapped or invalid return product."""
	print_method = _print_method(account, request)
	if len(request.parcels) != 1:
		raise CapabilityError(
			f"PostNL takes one parcel per return (got {len(request.parcels)})",
			details={"reference": request.reference},
		)
	consumer, company = request.sender, request.receiver
	parcel = request.parcels[0]
	reserved = request.reserved_tracking_numbers
	return mapping._compact(
		{
			"receiver": {
				**mapping.customer(account),
				"address": {**mapping._address(company), "companyName": company.company or company.name},
				"contact": {"email": company.email},
			},
			"sender": {
				"address": mapping._address(consumer),
				# A name is never split: v4 takes the full name in lastName (ADR-008).
				"contact": {
					"lastName": consumer.name,
					"email": consumer.email,
					"mobileNumber": consumer.phone,
				},
			},
			"labelSettings": {"printMethod": print_method, **LABEL_SETTINGS},
			"returnOptions": {"domestic": {"returnPeriod": str(RETURN_PERIOD_DAYS)}},
			"items": [
				{
					"barcode": reserved[0] if reserved else None,
					"dimensions": {
						"weight": mapping.grams(parcel.weight_kg),
						"length": mapping._millimetres(parcel.length_cm),
						"width": mapping._millimetres(parcel.width_cm),
						"height": mapping._millimetres(parcel.height_cm),
					},
					"customerReferences": {"shipmentReference": request.reference},
				}
			],
			"shipmentType": "parcel",
		}
	)


def from_postnl_return(payload: Any, request: ShipmentRequest, account: AccountConfig, *, today: date):
	"""The `LabelResult` of a Return v4 response, or `CarrierServerError`. A retailPrint return also
	carries the code: the barcode, and PostNL's printable code label."""
	details = {"reference": request.reference}
	items = payload.get("items") if isinstance(payload, dict) else None
	items = [item for item in items if isinstance(item, dict)] if isinstance(items, list) else None
	if not items or len(items) != 1:
		count = len(items) if items else 0
		raise CarrierServerError(f"PostNL returned {count} return labels for 1 parcel", details=details)
	item = items[0]

	barcode = item.get("barcode")
	if not (isinstance(barcode, str) and barcode):
		raise CarrierServerError("PostNL returned no barcode for the return", details=details)
	details["barcode"] = barcode
	reserved = request.reserved_tracking_numbers
	if reserved and barcode != reserved[0]:
		raise CarrierServerError(
			f"PostNL returned barcode {barcode!r}, which was not requested", details=details
		)

	labels = [label for label in item.get("labels") or [] if isinstance(label, dict)]
	by_type: dict[str, list[dict]] = {}
	for label in labels:
		by_type.setdefault(str(label.get("labelType") or "").lower(), []).append(label)
	parcel_labels = by_type.get(LABEL_TYPE) or ([] if len(labels) != 1 else labels)
	if len(parcel_labels) != 1:
		raise CarrierServerError(
			f"PostNL returned {len(parcel_labels)} return labels for {barcode}", details=details
		)

	retail = _print_method(account, request) == "retailPrint"
	code_label = None
	if retail:
		code_labels = by_type.get(CODE_LABEL_TYPE) or []
		if len(code_labels) != 1:
			raise CarrierServerError(f"PostNL returned no return code label for {barcode}", details=details)
		code_label = _pdf(code_labels[0], f"return code label for {barcode}", details)

	label = ParcelLabel(
		index=1,
		tracking_number=barcode,
		label=_pdf(parcel_labels[0], f"return label for {barcode}", details),
		label_format=request.label_format,
		carrier_label_id=None,
		tracking_url=None,
		return_code=barcode if retail else None,  # the code PostNL prints is the barcode itself
		return_code_label=code_label,
		expires_on=today + timedelta(days=RETURN_PERIOD_DAYS),
	)
	return LabelResult(
		carrier_shipment_id=barcode, parcels=(label,), raw_reference=payload.get("traceId") or None
	)


def _print_method(account: AccountConfig, request: ShipmentRequest) -> str:
	"""The return's print method; `CapabilityError` for an unmapped or invalid return product."""
	(method,) = {p.print_method for p in mapping.products_for(account, request)}
	return method


def _pdf(label: dict, what: str, details: dict) -> bytes:
	content = label.get("label")
	try:
		pdf = base64.b64decode("".join(content.split()), validate=True)
	except (AttributeError, binascii.Error, ValueError):
		raise CarrierServerError(f"PostNL {what} is not valid base64", details=details) from None
	if not pdf.startswith(b"%PDF"):
		raise CarrierServerError(f"PostNL {what} is not a PDF", details=details)
	return pdf
