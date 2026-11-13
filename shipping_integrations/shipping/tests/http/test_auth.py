import unittest

import requests

from shipping_integrations.shipping.core.errors import (
	CarrierAuthError,
	CarrierRateLimitError,
	CarrierServerError,
	CarrierTransientError,
)
from shipping_integrations.shipping.http.auth import (
	ApiKeyForJwt,
	ApiKeyHeader,
	MemoryTokenCache,
	OAuth2ClientCredentials,
	token_cache_key,
)
from shipping_integrations.shipping.tests.fakes import FakeSession, response, token

TOKEN_URL = "https://auth.example/token"
CLIENT_ID = "client-id-4f9a2c7e"
CLIENT_SECRET = "s3cr3t-9b8c7d6e5f4a"
API_KEY = "key-77d1e0c95b2a"


class Clock:
	def __init__(self, now=1_800_000_000.0):
		self.now = now

	def __call__(self):
		return self.now


class TestApiKeyHeader(unittest.TestCase):
	def test_static_header(self):
		auth = ApiKeyHeader("apikey", API_KEY)
		self.assertEqual(auth.headers(), {"apikey": API_KEY})
		auth.invalidate()
		self.assertEqual(auth.headers(), {"apikey": API_KEY})
		self.assertNotIn(API_KEY, repr(auth))


class TestTokenCacheKey(unittest.TestCase):
	def test_account_and_client_id_hash(self):
		key = token_cache_key("PostNL Magnatlas", CLIENT_ID)
		self.assertTrue(key.startswith("si_token::PostNL Magnatlas::"))
		self.assertNotIn(CLIENT_ID, key)
		self.assertNotEqual(key, token_cache_key("PostNL Magnatlas", "another-client-id"))
		self.assertNotEqual(key, token_cache_key("Other account", CLIENT_ID))


class TestOAuth2ClientCredentials(unittest.TestCase):
	def setUp(self):
		self.clock = Clock()
		self.cache = MemoryTokenCache(self.clock)

	def make(self, *outcomes, scope=None):
		self.session = FakeSession(*outcomes)
		return OAuth2ClientCredentials(
			TOKEN_URL, CLIENT_ID, CLIENT_SECRET, scope, self.cache, session=self.session
		)

	def test_fetches_once_then_uses_the_cache(self):
		auth = self.make(token("tok-aaaaaaaaaa"))
		self.assertEqual(auth.headers(), {"Authorization": "Bearer tok-aaaaaaaaaa"})
		self.assertEqual(auth.headers(), {"Authorization": "Bearer tok-aaaaaaaaaa"})
		self.assertEqual(len(self.session.calls), 1)

		call = self.session.calls[0]
		self.assertEqual(call["url"], TOKEN_URL)
		self.assertEqual(call["data"], {"grant_type": "client_credentials"})
		self.assertEqual(call["auth"], (CLIENT_ID, CLIENT_SECRET))
		self.assertIs(call["verify"], True)

	def test_scope_sent(self):
		auth = self.make(token(), scope="shipping tracking")
		auth.headers()
		self.assertEqual(self.session.calls[0]["data"]["scope"], "shipping tracking")

	def test_refetch_after_expiry_with_30s_margin(self):
		auth = self.make(token("tok-first-0001", expires_in=300), token("tok-second-002"))
		auth.headers()
		self.clock.now += 269
		self.assertEqual(auth.headers()["Authorization"], "Bearer tok-first-0001")
		self.clock.now += 2  # 271s: past expires_in - 30
		self.assertEqual(auth.headers()["Authorization"], "Bearer tok-second-002")
		self.assertEqual(len(self.session.calls), 2)

	def test_invalidate_forces_a_new_token(self):
		auth = self.make(token("tok-first-0001"), token("tok-second-002"))
		auth.headers()
		auth.invalidate()
		self.assertEqual(auth.headers()["Authorization"], "Bearer tok-second-002")

	def test_short_lived_token_not_cached(self):
		auth = self.make(token("tok-short-0001", expires_in=20), token("tok-short-0002", expires_in=20))
		auth.headers()
		auth.headers()
		self.assertEqual(len(self.session.calls), 2)
		self.assertIsNone(self.cache.get())

	def test_rejected_credentials(self):
		for status in (400, 401, 403):
			with self.subTest(status=status):
				auth = self.make(
					response(status, {"error": "invalid_client", "client_secret": CLIENT_SECRET})
				)
				with self.assertRaises(CarrierAuthError) as caught:
					auth.headers()
				self.assertNotIn(CLIENT_SECRET, f"{caught.exception} {caught.exception.details}")
				self.assertEqual(caught.exception.details["status_code"], status)

	def test_token_endpoint_failures(self):
		cases = [
			(response(503), CarrierTransientError),
			(requests.ConnectionError("connection refused"), CarrierTransientError),
			(requests.ReadTimeout("read timed out"), CarrierTransientError),
			(response(429), CarrierRateLimitError),
			(response(200, content=b"<html>", headers={"Content-Type": "text/html"}), CarrierServerError),
			(response(200, {"token_type": "Bearer"}), CarrierServerError),
			(response(302), CarrierServerError),
		]
		for outcome, error in cases:
			with self.subTest(outcome=outcome), self.assertRaises(error):
				self.make(outcome).headers()

	def test_repr_hides_credentials(self):
		auth = self.make()
		self.assertNotIn(CLIENT_SECRET, repr(auth))
		self.assertNotIn(CLIENT_ID, repr(auth))


def jwt(access="jwt-access-0001", refresh="jwt-refresh-0001", *, now, access_ttl=900, refresh_ttl=86400):
	return response(
		200,
		{
			"accessToken": access,
			"accessTokenExpiration": int(now + access_ttl),
			"refreshToken": refresh,
			"refreshTokenExpiration": int(now + refresh_ttl),
		},
	)


class TestApiKeyForJwt(unittest.TestCase):
	REFRESH_URL = "https://auth.example/refresh-token"

	def setUp(self):
		self.clock = Clock()
		self.cache = MemoryTokenCache(self.clock)

	def make(self, *outcomes):
		self.session = FakeSession(*outcomes)
		return ApiKeyForJwt(
			TOKEN_URL,
			CLIENT_ID,
			API_KEY,
			self.cache,
			session=self.session,
			refresh_url=self.REFRESH_URL,
			clock=self.clock,
		)

	def test_exchanges_the_key_once(self):
		auth = self.make(jwt(now=self.clock.now))
		self.assertEqual(auth.headers(), {"Authorization": "Bearer jwt-access-0001"})
		self.assertEqual(auth.headers(), {"Authorization": "Bearer jwt-access-0001"})
		self.assertEqual(len(self.session.calls), 1)
		self.assertEqual(self.session.calls[0]["json"], {"userId": CLIENT_ID, "key": API_KEY})

	def test_expired_access_token_uses_the_refresh_token(self):
		now = self.clock.now
		auth = self.make(jwt(now=now), jwt("jwt-access-0002", "jwt-refresh-0002", now=now + 900))
		auth.headers()
		self.clock.now += 871  # within 30s of access expiry
		self.assertEqual(auth.headers()["Authorization"], "Bearer jwt-access-0002")

		refresh_call = self.session.calls[1]
		self.assertEqual(refresh_call["url"], self.REFRESH_URL)
		self.assertEqual(refresh_call["json"], {"refreshToken": "jwt-refresh-0001"})

	def test_invalidate_keeps_the_refresh_token(self):
		now = self.clock.now
		auth = self.make(jwt(now=now), jwt("jwt-access-0002", "jwt-refresh-0002", now=now))
		auth.headers()
		auth.invalidate()
		self.assertEqual(auth.headers()["Authorization"], "Bearer jwt-access-0002")
		self.assertEqual(self.session.calls[1]["url"], self.REFRESH_URL)

	def test_rejected_refresh_falls_back_to_the_key(self):
		now = self.clock.now
		auth = self.make(jwt(now=now), response(401), jwt("jwt-access-0003", now=now))
		auth.headers()
		auth.invalidate()
		self.assertEqual(auth.headers()["Authorization"], "Bearer jwt-access-0003")
		self.assertEqual(
			[call["url"] for call in self.session.calls], [TOKEN_URL, self.REFRESH_URL, TOKEN_URL]
		)

	def test_expired_refresh_token_exchanges_the_key(self):
		now = self.clock.now
		auth = self.make(jwt(now=now, refresh_ttl=1000), jwt("jwt-access-0004", now=now + 2000))
		auth.headers()
		self.clock.now += 2000
		self.assertEqual(auth.headers()["Authorization"], "Bearer jwt-access-0004")
		self.assertEqual(self.session.calls[1]["url"], TOKEN_URL)

	def test_rejected_key(self):
		auth = self.make(response(401, {"key": API_KEY}))
		with self.assertRaises(CarrierAuthError) as caught:
			auth.headers()
		self.assertNotIn(API_KEY, str(caught.exception))

	def test_without_refresh_url_exchanges_again(self):
		now = self.clock.now
		self.session = FakeSession(jwt(now=now), jwt("jwt-access-0005", now=now))
		auth = ApiKeyForJwt(TOKEN_URL, CLIENT_ID, API_KEY, self.cache, session=self.session, clock=self.clock)
		auth.headers()
		auth.invalidate()
		self.assertEqual(auth.headers()["Authorization"], "Bearer jwt-access-0005")
		self.assertEqual(self.session.calls[1]["url"], TOKEN_URL)

	def test_repr_hides_the_key(self):
		self.assertNotIn(API_KEY, repr(self.make()))
