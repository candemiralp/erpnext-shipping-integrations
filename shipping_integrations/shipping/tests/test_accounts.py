import dataclasses
from unittest.mock import patch

import frappe
import redis
from frappe.tests.utils import FrappeTestCase

from shipping_integrations.shipping.core.enums import Direction, Environment, LabelFormat, ServiceLevel
from shipping_integrations.shipping.core.errors import CarrierRateLimitError, CarrierTransientError
from shipping_integrations.shipping.doctype.carrier_account.carrier_account import get_carrier_options
from shipping_integrations.shipping.http.auth import OAuth2ClientCredentials, token_cache_key
from shipping_integrations.shipping.services import accounts
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter
from shipping_integrations.shipping.tests.fakes import FakeSession, OAuthFakeAdapter, response, token
from shipping_integrations.shipping.tests.utils import (
	API_KEY,
	CLIENT_ID,
	CLIENT_SECRET,
	COMPANY,
	OTHER_COMPANY,
	TEST_CARRIERS,
	WEBHOOK_SECRET,
	carrier_hooks,
	company_address,
	ensure_company,
	make_account,
)

MODULE = "shipping_integrations.shipping.tests.test_accounts"


class UnknownCredential(FakeAdapter):
	code = "fake_unknown_credential"
	capabilities = dataclasses.replace(
		FakeAdapter.capabilities, required_credentials=frozenset({"no_such_field"})
	)


class NoLabelFormats(FakeAdapter):
	code = "fake_no_formats"
	capabilities = dataclasses.replace(FakeAdapter.capabilities, label_formats=frozenset())


CARRIERS = {
	**TEST_CARRIERS,
	"fake_unknown_credential": [f"{MODULE}.UnknownCredential"],
	"fake_no_formats": [f"{MODULE}.NoLabelFormats"],
}


class AccountTestCase(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_company()
		ensure_company(OTHER_COMPANY, "_TSC2")

	def setUp(self):
		hooks = carrier_hooks(CARRIERS)
		hooks.start()
		self.addCleanup(hooks.stop)
		frappe.db.delete("Carrier Account")
		frappe.db.delete("Carrier Product Map")


class TestCarrierAccountValidation(AccountTestCase):
	def test_save_with_registered_carrier(self):
		account = make_account()
		self.assertEqual(account.name, "_Test Fake Account")
		self.assertEqual(account.return_address, account.sender_address, "return address defaults to sender")

	def test_explicit_return_address_kept(self):
		company_address()  # the default Address Template
		depot = frappe.db.get_value("Address", {"address_title": "_Test Return Depot"}) or (
			frappe.get_doc(
				{
					"doctype": "Address",
					"address_title": "_Test Return Depot",
					"address_line1": "Depotweg 3",
					"city": "Utrecht",
					"pincode": "3542AB",
					"country": "Netherlands",
					"links": [{"link_doctype": "Company", "link_name": COMPANY}],
				}
			)
			.insert(ignore_permissions=True)
			.name
		)
		account = make_account(return_address=depot)
		self.assertEqual(account.return_address, depot)

	def test_return_address_of_another_company(self):
		# A return Shipment is delivered to it, and ERPNext requires the company's own address (story 12).
		with self.assertRaisesRegex(frappe.ValidationError, "Return Address .* does not belong to company"):
			make_account(return_address=company_address(OTHER_COMPANY))

	def test_unregistered_carrier(self):
		with self.assertRaisesRegex(frappe.ValidationError, "not registered"):
			make_account(carrier="dhl")

	def test_missing_required_credentials_all_listed(self):
		with self.assertRaises(frappe.ValidationError) as caught:
			make_account(client_id="", client_secret="")
		self.assertIn("Client ID", str(caught.exception))
		self.assertIn("Client Secret", str(caught.exception))

	def test_saved_password_counts_as_filled(self):
		account = make_account()
		account = frappe.get_doc("Carrier Account", account.name)
		account.customer_code = "CHANGED"
		account.save(ignore_permissions=True)
		self.assertEqual(
			accounts.get_account_config(account.name).credentials["client_secret"], CLIENT_SECRET
		)

	def test_required_credential_that_is_no_field(self):
		with self.assertRaisesRegex(frappe.ValidationError, "no_such_field"):
			make_account(carrier="fake_unknown_credential")

	def test_label_format_not_supported_by_carrier(self):
		with self.assertRaisesRegex(frappe.ValidationError, "label format"):
			make_account(carrier="fake_no_formats")

	def test_sender_address_of_another_company(self):
		with self.assertRaisesRegex(frappe.ValidationError, "does not belong"):
			make_account(company=OTHER_COMPANY)

	def test_rate_limit_at_least_one(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Rate Limit"):
			make_account(rate_limit_per_minute=0)

	def test_product_mapped_twice(self):
		row = {"direction": "OUTBOUND", "country": "Netherlands", "service_level": "STANDARD"}
		with self.assertRaisesRegex(frappe.ValidationError, "mapped twice"):
			make_account(products=[{**row, "carrier_product": "3085"}, {**row, "carrier_product": "3189"}])
		make_account(
			products=[{**row, "carrier_product": "3085"}, {**row, "carrier_product": "3189", "enabled": 0}]
		)

	def test_one_enabled_production_account_per_carrier_and_company(self):
		make_account("_Test Prod 1", environment="Production")
		with self.assertRaisesRegex(frappe.ValidationError, "already the enabled Production account"):
			make_account("_Test Prod 2", environment="Production")

		make_account("_Test Prod 3", environment="Production", allow_multiple=1)
		make_account("_Test Prod 4", environment="Production", enabled=0)
		make_account("_Test Sandbox", environment="Sandbox")
		make_account("_Test Prod Other Carrier", environment="Production", carrier="fake_oauth")
		make_account(
			"_Test Prod Other Company", environment="Production", company=OTHER_COMPANY, sender_address=None
		)

	def test_resaving_the_production_account_is_fine(self):
		account = make_account("_Test Prod 1", environment="Production")
		account.save(ignore_permissions=True)

	def test_validate_never_calls_the_carrier(self):
		with (
			patch("requests.Session.request", side_effect=AssertionError("no HTTP in validate")),
			patch.object(
				OAuth2ClientCredentials, "headers", side_effect=AssertionError("no auth in validate")
			),
		):
			account = make_account(carrier="fake_oauth")
			account.save(ignore_permissions=True)

	def test_carrier_options_for_the_form(self):
		options = get_carrier_options()
		self.assertEqual(
			options["fake"],
			{"label_formats": ["PDF_A6_PORTRAIT"], "required_credentials": ["client_id", "client_secret"]},
		)
		self.assertEqual(set(options), set(CARRIERS))


class TestAccountConfig(AccountTestCase):
	def test_decrypts_credentials_and_builds_the_product_map(self):
		make_account(
			products=[
				{
					"direction": "OUTBOUND",
					"country": "Netherlands",
					"service_level": "STANDARD",
					"carrier_product": "3085",
				},
				{
					"direction": "OUTBOUND",
					"country": "Belgium",
					"service_level": "SIGNATURE",
					"carrier_product": "4946",
				},
				{
					"direction": "RETURN",
					"country": "Germany",
					"service_level": "STANDARD",
					"carrier_product": "4910",
				},
				{
					"direction": "OUTBOUND",
					"country": "Germany",
					"service_level": "STANDARD",
					"carrier_product": "4945",
					"enabled": 0,
				},
			]
		)
		config = accounts.get_account_config("_Test Fake Account")

		self.assertEqual(config.carrier, "fake")
		self.assertEqual(config.environment, Environment.SANDBOX)
		self.assertEqual(config.label_format, LabelFormat.PDF_A6_PORTRAIT)
		self.assertEqual(
			dict(config.credentials),
			{
				"client_id": CLIENT_ID,
				"client_secret": CLIENT_SECRET,
				"api_key": API_KEY,
				"webhook_secret": WEBHOOK_SECRET,
			},
		)
		self.assertEqual(
			dict(config.customer_codes), {"customer_code": "DEVC", "customer_number": "11223344"}
		)
		self.assertEqual(
			dict(config.product_map),
			{
				(Direction.OUTBOUND, "NL", ServiceLevel.STANDARD): "3085",
				(Direction.OUTBOUND, "BE", ServiceLevel.SIGNATURE): "4946",
				(Direction.RETURN, "DE", ServiceLevel.STANDARD): "4910",
			},
		)

	def test_empty_credentials_left_out(self):
		make_account(api_key="", webhook_secret="")
		self.assertEqual(
			set(accounts.get_account_config("_Test Fake Account").credentials), {"client_id", "client_secret"}
		)

	def test_client_wiring(self):
		make_account(carrier="fake_oauth", rate_limit_per_minute=25)
		config = accounts.get_account_config("_Test Fake Account")
		adapter = accounts.get_adapter(config, session=FakeSession())
		client = adapter.http

		self.assertIsInstance(adapter, OAuthFakeAdapter)
		self.assertIsInstance(client.auth, OAuth2ClientCredentials)
		self.assertEqual(client.auth.cache.key, token_cache_key("_Test Fake Account", CLIENT_ID))
		self.assertEqual(client.throttle.limit, 25)
		self.assertEqual(client.parse_error, OAuthFakeAdapter.parse_error)
		self.assertEqual(set(client.secrets), {CLIENT_SECRET, API_KEY, WEBHOOK_SECRET})

	def test_adapter_without_auth(self):
		make_account()
		client = accounts.get_client(accounts.get_account_config("_Test Fake Account"))
		self.assertIsNone(client.auth)


class TestConnection(AccountTestCase):
	def setUp(self):
		super().setUp()
		make_account(carrier="fake_oauth")
		self.name = "_Test Fake Account"
		cache = accounts.RedisTokenCache(token_cache_key(self.name, CLIENT_ID))
		self.addCleanup(cache.delete)

	def test_ok(self):
		session = FakeSession(token(), response(200, {"status": "up"}))
		self.assertEqual(
			accounts.test_connection(self.name, session=session), {"ok": True, "message": "Connection OK"}
		)
		self.assertEqual(session.calls[1]["url"], f"{OAuthFakeAdapter.base_url}/ping")

	def test_rejected_credentials_logged_and_translated(self):
		result = accounts.test_connection(self.name, session=FakeSession(response(401)))
		self.assertFalse(result["ok"])
		self.assertIn("rejected the credentials", result["message"])

		log = frappe.get_last_doc("Shipping Log", filters={"carrier_account": self.name})
		self.assertEqual((log.operation, log.outcome), ("test_connection", "Failure"))
		self.assertEqual((log.reference_doctype, log.reference_name), ("Carrier Account", self.name))

	def test_ping_failure(self):
		result = accounts.test_connection(self.name, session=FakeSession(token(), response(404)))
		self.assertEqual(
			result,
			{"ok": False, "message": accounts.connection_error_message(accounts.CarrierNotFoundError())},
		)
		log = frappe.get_last_doc("Shipping Log", filters={"carrier_account": self.name})
		self.assertEqual((log.operation, log.status_code), ("ping", 404))

	def test_always_authenticates_afresh(self):
		accounts.test_connection(self.name, session=FakeSession(token(), response(200)))
		session = FakeSession(token(), response(200))
		accounts.test_connection(self.name, session=session)
		self.assertEqual(session.calls[0]["url"], OAuthFakeAdapter.token_url)

	def test_button_method(self):
		doc = frappe.get_doc("Carrier Account", self.name)
		with patch.object(accounts, "new_session", return_value=FakeSession(token(), response(200))):
			self.assertTrue(doc.test_connection()["ok"])


class Clock:
	def __init__(self, now):
		self.now = now

	def __call__(self):
		return self.now


class BrokenRedis:
	def make_key(self, key):
		return key

	def pipeline(self):
		raise redis.exceptions.ConnectionError("Redis is down")


class TestRateLimiter(FrappeTestCase):
	WINDOW_START = 1_800_000_000  # a minute boundary

	def setUp(self):
		self.clock = Clock(self.WINDOW_START + 15)
		self.limiter = accounts.RateLimiter("_Test Rate Account", 3, clock=self.clock)
		for window in (30_000_000, 30_000_001):
			self.addCleanup(
				frappe.cache.delete, frappe.cache.make_key(f"si_rate::_Test Rate Account::{window}")
			)

	def test_under_at_and_over_the_limit(self):
		self.limiter()
		self.limiter()
		self.limiter()  # at the limit
		with self.assertRaises(CarrierRateLimitError) as caught:
			self.limiter()
		self.assertEqual(caught.exception.retry_after, 45)

	def test_window_resets(self):
		for _ in range(3):
			self.limiter()
		self.clock.now = self.WINDOW_START + 60
		self.limiter()

	def test_window_key_expires(self):
		self.limiter()
		key = frappe.cache.make_key("si_rate::_Test Rate Account::30000000")
		self.assertTrue(0 < frappe.cache.ttl(key) <= 120)

	def test_redis_unavailable_fails_closed(self):
		limiter = accounts.RateLimiter("_Test Rate Account", 3, redis=BrokenRedis(), clock=self.clock)
		with self.assertRaises(CarrierTransientError) as caught:
			limiter()
		self.assertFalse(caught.exception.ambiguous)

	def test_token_cache_redis_unavailable(self):
		cache = accounts.RedisTokenCache("si_token::x::y", redis=BrokenTokenRedis())
		with self.assertRaises(CarrierTransientError):
			cache.get()


class BrokenTokenRedis:
	def make_key(self, key):
		return key

	def get(self, key):
		raise redis.exceptions.ConnectionError("Redis is down")
