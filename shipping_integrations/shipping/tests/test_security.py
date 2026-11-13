"""A full request/response cycle with real-looking secrets leaves no secret in the Shipping Log
row, the exception text or repr(AccountConfig) (story 03, Security)."""

import frappe
from frappe.tests.utils import FrappeTestCase

from shipping_integrations.shipping.core.errors import CarrierValidationError
from shipping_integrations.shipping.http.auth import token_cache_key
from shipping_integrations.shipping.services import accounts
from shipping_integrations.shipping.tests.fakes import FakeSession, response, token
from shipping_integrations.shipping.tests.utils import (
	API_KEY,
	CLIENT_ID,
	CLIENT_SECRET,
	WEBHOOK_SECRET,
	carrier_hooks,
	ensure_company,
	make_account,
	set_settings,
)

FIRST_TOKEN = "tok-live-7e6d5c4b3a29"
SECOND_TOKEN = "tok-live-f0e1d2c3b4a5"
SECRETS = (CLIENT_SECRET, API_KEY, WEBHOOK_SECRET, FIRST_TOKEN, SECOND_TOKEN)
NAME = "_Test Security Account"


class TestNoSecretsLeak(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_company()

	def setUp(self):
		hooks = carrier_hooks()
		hooks.start()
		self.addCleanup(hooks.stop)
		frappe.db.delete("Carrier Account", {"name": NAME})
		frappe.db.delete("Shipping Log")
		set_settings(debug_logging=1)
		make_account(NAME, carrier="fake_oauth")
		cache = accounts.RedisTokenCache(token_cache_key(NAME, CLIENT_ID))
		cache.delete()
		self.addCleanup(cache.delete)

	def test_full_cycle(self):
		echo = {
			"errors": [{"message": f"Invalid field, you sent {CLIENT_SECRET} and {API_KEY}"}],
			"echo": {
				"headers": {"Authorization": f"Bearer {SECOND_TOKEN}"},
				"client_secret": CLIENT_SECRET,
				"apiKey": API_KEY,
				"note": f"token={SECOND_TOKEN} hook={WEBHOOK_SECRET}",
			},
		}
		session = FakeSession(
			token(FIRST_TOKEN),
			response(401, {"message": f"token {FIRST_TOKEN} expired"}),
			token(SECOND_TOKEN),
			response(422, echo),
		)
		config = accounts.get_account_config(NAME)
		adapter = accounts.get_adapter(config, reference=("Carrier Account", NAME), session=session)

		with self.assertRaises(CarrierValidationError) as caught:
			adapter.announce(
				config,
				{
					"Customer": {"ApiKey": API_KEY, "CustomerCode": "DEVC"},
					"Message": f"secret {CLIENT_SECRET}",
				},
			)

		# The secrets really were on the wire, so the test proves the redaction.
		self.assertEqual(session.calls[3]["headers"]["Authorization"], f"Bearer {SECOND_TOKEN}")

		logs = frappe.get_all("Shipping Log", filters={"carrier_account": NAME}, fields=["*"])
		self.assertEqual(len(logs), 1)
		self.assertEqual(
			(logs[0].operation, logs[0].status_code, logs[0].outcome), ("announce", 422, "Failure")
		)
		self.assertIn("DEVC", logs[0].request, "non-secret data is kept")

		error = caught.exception
		texts = {
			"Shipping Log": frappe.as_json(logs[0]),
			"exception": f"{error}\n{error!r}\n{error.details!r}\n{error.violations!r}",
			"repr(AccountConfig)": repr(config),
			"repr(adapter)": f"{adapter!r} {adapter.http!r} {adapter.http.auth!r}",
		}
		for where, text in texts.items():
			for secret in SECRETS:
				with self.subTest(where=where, secret=secret[:6]):
					self.assertNotIn(secret, text)
