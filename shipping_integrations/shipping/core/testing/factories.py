"""Valid domain objects for tests. Every field can be overridden by keyword."""

from decimal import Decimal

from ..enums import Direction, Environment, LabelFormat, ServiceLevel
from ..model import AccountConfig, Address, Parcel, ShipmentRequest


def make_address(**overrides) -> Address:
	values = {
		"name": "Jan Jansen",
		"company": None,
		"street": "Damrak",
		"house_number": "1",
		"house_number_addition": None,
		"postal_code": "1012LG",
		"city": "Amsterdam",
		"country": "NL",
		"email": "jan@example.com",
		"phone": None,
	}
	return Address(**{**values, **overrides})


def make_sender(**overrides) -> Address:
	return make_address(
		**{
			"name": "Warehouse",
			"company": "Magnatlas B.V.",
			"street": "Industrieweg",
			"house_number": "10",
			"postal_code": "3542AD",
			"city": "Utrecht",
			**overrides,
		}
	)


def make_parcel(index: int = 1, **overrides) -> Parcel:
	values = {"weight_kg": Decimal("1.5"), "length_cm": None, "width_cm": None, "height_cm": None}
	return Parcel(index=index, **{**values, **overrides})


def make_request(parcel_count: int = 1, **overrides) -> ShipmentRequest:
	values = {
		"reference": "SHIPMENT-00001",
		"direction": Direction.OUTBOUND,
		"sender": make_sender(),
		"receiver": make_address(),
		"parcels": tuple(make_parcel(i) for i in range(1, parcel_count + 1)),
		"service": ServiceLevel.STANDARD,
		"options": frozenset(),
		"label_format": LabelFormat.PDF_A6_PORTRAIT,
		"insured_value": None,
	}
	return ShipmentRequest(**{**values, **overrides})


def make_account(**overrides) -> AccountConfig:
	values = {
		"name": "Test Account",
		"carrier": "fake",
		"environment": Environment.SANDBOX,
		"credentials": {"client_id": "client-id-4f9a2c7e", "client_secret": "s3cr3t-9b8c7d6e5f4a"},
		"customer_codes": {"customer_code": "DEVC"},
	}
	return AccountConfig(**{**values, **overrides})
