"""PostNL: pre-announced outbound labels for NL, BE and DE through the v4 APIs (ADR-008), return labels
from NL and BE through Return v4 (ADR-017), and their status through Shippingstatus v2 (ADR-014).

Barcodes are reserved first (Barcode v4), then one Shipment v4 (or Return v4) call creates the labels and
the pre-announcement. Re-sending the same barcodes is how an ambiguous outcome is resolved.
"""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from ...core.adapter import BaseAdapter, Capabilities
from ...core.enums import Direction, LabelFormat, ServiceLevel
from ...core.errors import CarrierServerError
from . import auth, mapping, returns, tracking

LABEL_TIMEOUT = 60  # seconds to read a label response (overview §3.2)

# PostNL's maximum lengths (Shipment v4 spec) that our data can exceed.
_MAX_LENGTHS = (("name", 35), ("company", 35), ("street", 95), ("house_number_addition", 10), ("city", 35))
_EMAIL_MAX = 50
_MOBILE_LENGTH = (7, 17)
_AMSTERDAM = ZoneInfo("Europe/Amsterdam")


class PostNLAdapter(BaseAdapter):
	code = "postnl"
	title = "PostNL"
	capabilities = Capabilities(
		directions=frozenset({Direction.OUTBOUND, Direction.RETURN}),
		multi_parcel=True,
		void=False,
		reserve_tracking_numbers=True,
		find_by_reference=False,
		tracking_pull=True,  # Shippingstatus v2 (ADR-014)
		tracking_push=False,
		return_in_box=True,  # a Return v4 label printed with the outbound one (ADR-017)
		label_formats=frozenset({LabelFormat.PDF_A6_PORTRAIT}),
		required_credentials=frozenset({"api_key", "customer_code", "customer_number"}),
		return_code_delay=timedelta(minutes=10),  # Return v4: share the code 10 min after the call
	)

	@classmethod
	def make_auth(cls, account, *, cache, session):
		return auth.make_auth(account)

	@classmethod
	def parse_error(cls, response):
		return mapping.parse_error(response)

	def ping(self, account):
		"""PostNL has no cheap read: one barcode proves the API key and the customer code/number pair."""
		self._reserve(account, 1, operation="ping")

	def available_services(self, account, *, origin, destination, direction):
		if direction == Direction.RETURN:
			# Rows are keyed on the customer's country, which is the origin of a return.
			served = origin in mapping.RETURN_ORIGINS and destination in mapping.RETURN_DESTINATIONS
			customer_country = origin
		else:
			served = origin == mapping.ORIGIN and destination in mapping.DESTINATIONS
			customer_country = destination
		if not served:
			return frozenset()
		return frozenset(
			service
			for (row_direction, country, service) in account.product_map
			if row_direction == direction and country == customer_country
		)

	def validate(self, account, request):
		violations = super().validate(account, request)
		if request.direction not in self.capabilities.directions:
			return violations

		products, problems = mapping.products(account, request)
		violations += problems
		if not (
			account.customer_codes.get("customer_code") and account.customer_codes.get("customer_number")
		):
			violations.append(
				f"Carrier Account {account.name} needs a PostNL customer code and customer number"
			)
		if request.direction == Direction.RETURN:
			return violations + _return_problems(request)

		country = request.receiver.country
		count = len(request.parcels)
		if country in mapping.EU and count > 1:
			violations.append(f"PostNL takes one parcel per shipment to {country} (multicollo is NL/BE only)")
		elif count > mapping.MAX_ITEMS:
			violations.append(f"PostNL takes at most {mapping.MAX_ITEMS} parcels per shipment (got {count})")
		for parcel in request.parcels:
			if parcel.weight_kg > mapping.MAX_WEIGHT_KG:
				violations.append(
					f"Parcel {parcel.index}: {parcel.weight_kg} kg is more than PostNL's maximum of "
					f"{mapping.MAX_WEIGHT_KG} kg"
				)

		if ServiceLevel.INSURED in request.services and request.insured_value:
			for product in products:
				if product.max_insured is not None and request.insured_value > product.max_insured:
					violations.append(
						f"PostNL insures up to EUR {product.max_insured} for this product to {country} "
						f"(insured value {request.insured_value})"
					)

		if not request.sender.email:
			violations.append("Sender email is required by PostNL")
		if country != mapping.ORIGIN and not request.receiver.email:
			violations.append(f"Receiver email is required for PostNL shipments to {country}")
		violations += _length_problems("Sender", request.sender)
		violations += _length_problems("Receiver", request.receiver)
		return violations

	def reserve_tracking_numbers(self, account, request, count):
		return self._reserve(account, count, operation="reserve_tracking_numbers")

	def create_labels(self, account, request):
		# CapabilityError before any call
		if request.direction == Direction.RETURN:
			path, payload = mapping.RETURN_PATH, returns.to_postnl_return(request, account)
		else:
			path, payload = mapping.SHIPMENT_PATH, mapping.to_postnl_shipment(request, account)
		response = self.http.request(
			"POST",
			self._url(account, path),
			json=payload,
			timeout=LABEL_TIMEOUT,
			operation="create_labels",
			idempotent=False,  # an ambiguous outcome is resolved by re-sending the reserved barcodes
		)
		body = _json(response, "create_labels")
		if request.direction == Direction.RETURN:
			return returns.from_postnl_return(body, request, account, today=datetime.now(_AMSTERDAM).date())
		return mapping.from_postnl_labels(body, request)

	def fetch_tracking(self, account, tracking_numbers):
		return tracking.fetch_tracking(self, account, tracking_numbers)

	def tracking_url(self, account, tracking_number, postal_code, country):
		return mapping.tracking_url(tracking_number, postal_code, country)

	def _reserve(self, account, count: int, *, operation: str) -> tuple[str, ...]:
		response = self.http.request(
			"POST",
			self._url(account, mapping.BARCODE_PATH),
			json={**mapping.customer(account), "numberOfBarcodes": count},
			operation=operation,
			idempotent=True,  # a repeated call can only waste (free) barcodes
		)
		return mapping.barcodes(_json(response, operation), count)

	@staticmethod
	def _url(account, path: str) -> str:
		return mapping.BASE_URLS[account.environment] + path


def _json(response, operation: str):
	try:
		return response.json()
	except ValueError:
		raise CarrierServerError(
			f"{operation}: PostNL returned a response that is not JSON", details={"operation": operation}
		) from None


def _return_problems(request) -> list[str]:
	"""Return v4 rules: one parcel, the consumer's email and mobile, the company's name."""
	problems = []
	if len(request.parcels) != 1:
		problems.append(f"PostNL takes one parcel per return (got {len(request.parcels)})")
	for parcel in request.parcels:
		if parcel.weight_kg > mapping.MAX_WEIGHT_KG:
			problems.append(
				f"Parcel {parcel.index}: {parcel.weight_kg} kg is more than PostNL's maximum of "
				f"{mapping.MAX_WEIGHT_KG} kg"
			)
	if not request.sender.email:
		problems.append("Sender email is required by PostNL for returns")
	if not request.sender.phone:
		problems.append("Sender mobile number is required by PostNL for returns")
	if not (request.receiver.company or request.receiver.name):
		problems.append("Receiver company name is required by PostNL for returns")
	problems += _length_problems("Sender", request.sender)
	problems += _length_problems("Receiver", request.receiver)
	return problems


def _length_problems(role: str, address) -> list[str]:
	problems = [
		f"{role} {field.replace('_', ' ')} is longer than PostNL's {limit} characters"
		for field, limit in _MAX_LENGTHS
		if len(getattr(address, field) or "") > limit
	]
	if address.email and len(address.email) > _EMAIL_MAX:
		problems.append(f"{role} email is longer than PostNL's {_EMAIL_MAX} characters")
	low, high = _MOBILE_LENGTH
	if address.phone and not low <= len(address.phone) <= high:
		problems.append(f"{role} phone must be {low} to {high} characters for PostNL")
	return problems
