"""Canonical vocabulary of the app (overview §2). Values equal names: they back Select fields."""

from enum import Enum


class Direction(str, Enum):
	OUTBOUND = "OUTBOUND"
	RETURN = "RETURN"


class ServiceLevel(str, Enum):
	STANDARD = "STANDARD"
	SIGNATURE = "SIGNATURE"
	NO_NEIGHBOUR = "NO_NEIGHBOUR"
	AGE_CHECK_18 = "AGE_CHECK_18"
	INSURED = "INSURED"


class LabelFormat(str, Enum):
	PDF_A6_PORTRAIT = "PDF_A6_PORTRAIT"


class ParcelStatus(str, Enum):
	CREATED = "CREATED"
	PRE_ANNOUNCED = "PRE_ANNOUNCED"
	HANDED_OVER = "HANDED_OVER"
	IN_TRANSIT = "IN_TRANSIT"
	OUT_FOR_DELIVERY = "OUT_FOR_DELIVERY"
	AVAILABLE_FOR_PICKUP = "AVAILABLE_FOR_PICKUP"
	DELIVERED = "DELIVERED"
	EXCEPTION = "EXCEPTION"
	RETURNED_TO_SENDER = "RETURNED_TO_SENDER"
	CANCELLED = "CANCELLED"


class LabelStatus(str, Enum):
	NOT_REQUESTED = "NOT_REQUESTED"
	REQUESTED = "REQUESTED"
	LABELLED = "LABELLED"
	FAILED = "FAILED"
	UNKNOWN = "UNKNOWN"
	VOIDED = "VOIDED"


class Environment(str, Enum):
	"""Carrier Account environment; values match its Select options (story 03)."""

	SANDBOX = "Sandbox"
	PRODUCTION = "Production"
