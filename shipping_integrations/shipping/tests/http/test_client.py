import email.utils
import json
import time
import unittest

import requests
import urllib3.exceptions

from shipping_integrations.shipping.core.errors import (
	CarrierAuthError,
	CarrierNotFoundError,
	CarrierRateLimitError,
	CarrierServerError,
	CarrierTransientError,
	CarrierValidationError,
)
from shipping_integrations.shipping.http.client import (
	MAX_RETRY_AFTER,
	CarrierHttpClient,
	new_session,
)
from shipping_integrations.shipping.tests.fakes import FakeSession, response

URL = "https://api.example/v1/shipments?apikey=query-secret-1234"
SECRET = "s3cr3t-9b8c7d6e5f4a"


class FakeAuth:
	def __init__(self, *tokens):
		self.tokens = list(tokens) or ["tok-aaaaaaaaaaaa"]
		self.invalidated = 0

	def headers(self):
		return {"Authorization": f"Bearer {self.tokens[0]}"}

	def invalidate(self):
		self.invalidated += 1
		if len(self.tokens) > 1:
			self.tokens.pop(0)


def connect_failure():
	reason = urllib3.exceptions.NewConnectionError(None, "Failed to establish a new connection")
	return requests.ConnectionError(urllib3.exceptions.MaxRetryError(None, "/", reason))


def dropped_connection():
	return requests.ConnectionError(urllib3.exceptions.ProtocolError("Connection aborted."))


class ClientTestCase(unittest.TestCase):
	def make(self, *outcomes, auth=None, **kwargs):
		self.session = FakeSession(*outcomes)
		self.sleeps = []
		self.records = []
		return CarrierHttpClient(
			self.session,
			auth=auth,
			on_call=self.records.append,
			sleep=self.sleeps.append,
			rng=lambda: 0.0,
			**kwargs,
		)

	def get(self, client, **kwargs):
		return client.request("GET", URL, operation="status", idempotent=True, **kwargs)

	def post(self, client, **kwargs):
		return client.request(
			"POST", URL, json={"ref": "SHIPMENT-1"}, operation="create_label", idempotent=False, **kwargs
		)


class TestSuccess(ClientTestCase):
	def test_returns_the_response_and_sends_safely(self):
		client = self.make(response(200, {"ok": True}), auth=FakeAuth())
		resp = self.get(client, params={"page": 1}, headers={"X-Trace": "1"}, accept="application/pdf")
		self.assertEqual(resp.json(), {"ok": True})

		call = self.session.calls[0]
		self.assertIs(call["verify"], True)
		self.assertIs(call["allow_redirects"], False)
		self.assertEqual(call["timeout"], (5, 30))
		self.assertEqual(call["headers"]["Accept"], "application/pdf")
		self.assertEqual(call["headers"]["Authorization"], "Bearer tok-aaaaaaaaaaaa")
		self.assertEqual(call["headers"]["X-Trace"], "1")
		self.assertEqual(call["params"], {"page": 1})

	def test_timeouts(self):
		client = self.make(response(200), response(200))
		self.get(client, timeout=60)
		self.get(client, timeout=(3, 10))
		self.assertEqual([call["timeout"] for call in self.session.calls], [(5, 60), (3, 10)])

	def test_new_session_verifies_tls(self):
		self.assertIs(new_session().verify, True)


class TestStatusMapping(ClientTestCase):
	def test_401_refreshes_once_and_retries(self):
		auth = FakeAuth("tok-old-000000", "tok-new-000000")
		client = self.make(response(401), response(201, {"id": 1}), auth=auth)
		self.assertEqual(self.post(client).status_code, 201)
		self.assertEqual(auth.invalidated, 1)
		self.assertEqual(
			[call["headers"]["Authorization"] for call in self.session.calls],
			["Bearer tok-old-000000", "Bearer tok-new-000000"],
		)

	def test_second_401_is_an_auth_error(self):
		auth = FakeAuth()
		client = self.make(response(401), response(401), auth=auth)
		with self.assertRaisesRegex(CarrierAuthError, "after a token refresh"):
			self.get(client)
		self.assertEqual(auth.invalidated, 1)
		self.assertEqual(len(self.session.calls), 2)

	def test_401_without_auth(self):
		with self.assertRaises(CarrierAuthError):
			self.get(self.make(response(401)))
		self.assertEqual(len(self.session.calls), 1)

	def test_403(self):
		auth = FakeAuth()
		with self.assertRaises(CarrierAuthError):
			self.get(self.make(response(403), auth=auth))
		self.assertEqual(auth.invalidated, 0)

	def test_400_and_422_use_parse_error(self):
		for status in (400, 422):
			with self.subTest(status=status):
				client = self.make(
					response(
						status, {"errors": [{"message": "Postcode invalid"}, {"message": "Weight missing"}]}
					),
					parse_error=lambda r: [e["message"] for e in r.json()["errors"]],
				)
				with self.assertRaises(CarrierValidationError) as caught:
					self.post(client)
				self.assertEqual(caught.exception.violations, ("Postcode invalid", "Weight missing"))
				self.assertEqual(caught.exception.details["status_code"], status)

	def test_validation_error_without_or_with_broken_parse_error(self):
		for parse_error in (None, lambda r: 1 / 0, lambda r: []):
			with self.subTest(parse_error=parse_error):
				client = self.make(response(400, content=b"<html>", headers={}), parse_error=parse_error)
				with self.assertRaises(CarrierValidationError) as caught:
					self.post(client)
				self.assertEqual(
					caught.exception.violations, ("The carrier rejected the request (HTTP 400)",)
				)

	def test_violations_scrub_known_secrets(self):
		client = self.make(
			response(400, {"errors": [{"message": f"bad secret {SECRET}"}]}),
			parse_error=lambda r: [e["message"] for e in r.json()["errors"]],
			secrets=[SECRET],
		)
		with self.assertRaises(CarrierValidationError) as caught:
			self.post(client)
		self.assertNotIn(SECRET, str(caught.exception))

	def test_404(self):
		with self.assertRaises(CarrierNotFoundError):
			self.get(self.make(response(404)))

	def test_other_4xx_are_validation_errors_and_not_retried(self):
		for status in (405, 409, 410):
			with self.subTest(status=status):
				with self.assertRaises(CarrierValidationError):
					self.post(self.make(response(status)))
				self.assertEqual(len(self.session.calls), 1)

	def test_other_5xx_are_server_errors_and_not_retried(self):
		for status in (500, 501, 505):
			with self.subTest(status=status):
				with self.assertRaises(CarrierServerError):
					self.get(self.make(response(status)))
				self.assertEqual(len(self.session.calls), 1)

	def test_redirect_is_a_server_error(self):
		with self.assertRaises(CarrierServerError):
			self.get(self.make(response(302, headers={"Location": "https://elsewhere.example"})))


class TestRateLimit(ClientTestCase):
	def test_retry_after_honoured(self):
		client = self.make(response(429, headers={"Retry-After": "7"}), response(200))
		self.get(client)
		self.assertEqual(self.sleeps, [7.0])

	def test_retry_after_capped_at_60(self):
		client = self.make(response(429, headers={"Retry-After": "3600"}), response(200))
		self.post(client)
		self.assertEqual(self.sleeps, [MAX_RETRY_AFTER])

	def test_retry_after_as_http_date(self):
		later = email.utils.formatdate(time.time() + 20, usegmt=True)
		client = self.make(response(429, headers={"Retry-After": later}), response(200))
		self.get(client)
		self.assertTrue(15 <= self.sleeps[0] <= 21, self.sleeps)

	def test_without_retry_after_uses_backoff(self):
		client = self.make(response(429), response(200))
		self.get(client)
		self.assertEqual(self.sleeps, [1])

	def test_gives_up_after_3_retries(self):
		client = self.make(*[response(429, headers={"Retry-After": "2"})] * 4)
		with self.assertRaises(CarrierRateLimitError) as caught:
			self.get(client)
		self.assertEqual(caught.exception.retry_after, 2.0)
		self.assertEqual(len(self.session.calls), 4)
		self.assertEqual(self.sleeps, [2.0, 2.0, 2.0])


class TestTransient(ClientTestCase):
	def test_gateway_errors_retried_with_backoff_for_reads(self):
		for status in (502, 503, 504):
			with self.subTest(status=status):
				client = self.make(response(status), response(status), response(200))
				self.get(client)
				self.assertEqual(self.sleeps, [1, 2])

	def test_backoff_has_jitter(self):
		self.session = FakeSession(*[response(503)] * 4)
		sleeps = []
		client = CarrierHttpClient(self.session, sleep=sleeps.append, rng=lambda: 1.0)
		with self.assertRaises(CarrierTransientError) as caught:
			self.get(client)
		self.assertEqual(sleeps, [1.5, 3.0, 6.0])
		self.assertFalse(caught.exception.ambiguous)
		self.assertEqual(len(self.session.calls), 4)

	def test_connect_errors_retried(self):
		client = self.make(connect_failure(), requests.ConnectTimeout("connect timed out"), response(200))
		self.get(client)
		self.assertEqual(len(self.session.calls), 3)

	def test_idempotent_read_timeout_retried(self):
		client = self.make(requests.ReadTimeout("read timed out"), response(200))
		self.get(client)
		self.assertEqual(len(self.session.calls), 2)

	def test_retries_exhausted(self):
		client = self.make(*[requests.ReadTimeout("read timed out")] * 4)
		with self.assertRaises(CarrierTransientError) as caught:
			self.get(client)
		self.assertFalse(caught.exception.ambiguous)
		self.assertEqual(len(self.session.calls), 4)


class TestNonIdempotent(ClientTestCase):
	def test_ambiguous_outcomes_not_retried(self):
		for outcome in (
			requests.ReadTimeout("read timed out"),
			dropped_connection(),
			requests.exceptions.ChunkedEncodingError("broken body"),
			response(502),
			response(504),
		):
			with self.subTest(outcome=outcome):
				client = self.make(outcome, response(201))
				with self.assertRaises(CarrierTransientError) as caught:
					self.post(client)
				self.assertTrue(caught.exception.ambiguous)
				self.assertEqual(len(self.session.calls), 1)
				self.assertEqual(self.sleeps, [])

	def test_never_sent_or_rejected_is_retried(self):
		for outcome in (connect_failure(), requests.ConnectTimeout("connect timed out"), response(503)):
			with self.subTest(outcome=outcome):
				client = self.make(outcome, response(201))
				self.assertEqual(self.post(client).status_code, 201)
				self.assertEqual(len(self.session.calls), 2)

	def test_503_exhausted_is_not_ambiguous(self):
		client = self.make(*[response(503)] * 4)
		with self.assertRaises(CarrierTransientError) as caught:
			self.post(client)
		self.assertFalse(caught.exception.ambiguous)


class TestThrottle(ClientTestCase):
	def test_runs_before_every_attempt(self):
		calls = []
		client = self.make(response(503), response(200), throttle=lambda: calls.append(1))
		self.get(client)
		self.assertEqual(len(calls), 2)

	def test_refusal_waits_for_the_next_window(self):
		refusals = [CarrierRateLimitError("over our limit", retry_after=12.5)]

		def throttle():
			if refusals:
				raise refusals.pop()

		client = self.make(response(201), throttle=throttle)
		self.assertEqual(self.post(client).status_code, 201)  # nothing was sent: a label call waits too
		self.assertEqual(self.sleeps, [12.5])
		self.assertEqual(len(self.session.calls), 1)

	def test_wait_is_capped_at_60(self):
		refusals = [CarrierRateLimitError("over our limit", retry_after=500)]

		def throttle():
			if refusals:
				raise refusals.pop()

		client = self.make(response(200), throttle=throttle)
		self.get(client)
		self.assertEqual(self.sleeps, [MAX_RETRY_AFTER])

	def test_persistent_refusal_stops_the_call(self):
		def refuse():
			raise CarrierRateLimitError("over our limit", retry_after=30)

		client = self.make(throttle=refuse)
		with self.assertRaises(CarrierRateLimitError):
			self.get(client)
		self.assertEqual(self.session.calls, [])
		self.assertEqual(self.sleeps, [30, 30, 30])
		self.assertIsInstance(self.records[0].error, CarrierRateLimitError)
		self.assertIsNone(self.records[0].status_code)


class TestOnCall(ClientTestCase):
	def test_one_redacted_record_per_request(self):
		auth = FakeAuth("tok-old-000000", "tok-new-000000")
		body = {"id": 7, "access_token": "echoed-token-1234", "note": f"secret is {SECRET}"}
		client = self.make(response(401), response(201, body), auth=auth, secrets=[SECRET])
		client.request(
			"post",
			URL,
			json={"Customer": {"ApiKey": "body-key-12345678"}, "client_secret": SECRET},
			headers={"X-Api-Key": "header-key-1234"},
			params={"apikey": "query-secret-1234"},
			operation="create_label",
			idempotent=False,
		)

		self.assertEqual(len(self.records), 1)
		record = self.records[0]
		self.assertEqual(record.operation, "create_label")
		self.assertEqual(record.method, "POST")
		self.assertEqual(record.url_path, "/v1/shipments")
		self.assertEqual(record.status_code, 201)
		self.assertEqual(record.attempts, 2)
		self.assertIsNone(record.error)
		self.assertGreaterEqual(record.duration_ms, 0)

		logged = record.request + record.response
		for secret in (
			SECRET,
			"tok-new-000000",
			"echoed-token-1234",
			"body-key-12345678",
			"header-key-1234",
			"query-secret-1234",
		):
			self.assertNotIn(secret, logged)
		request = json.loads(record.request)
		self.assertEqual(request["headers"]["Authorization"], "***")
		self.assertEqual(request["json"]["Customer"]["ApiKey"], "***")
		self.assertEqual(json.loads(record.response)["id"], 7)

	def test_failure_record(self):
		client = self.make(response(404, {"message": "no such barcode"}))
		with self.assertRaises(CarrierNotFoundError) as caught:
			self.get(client)
		record = self.records[0]
		self.assertIs(record.error, caught.exception)
		self.assertEqual(record.status_code, 404)
		self.assertIn("no such barcode", record.response)

	def test_binary_response_replaced(self):
		pdf = b"%PDF-1.4" + b"\x00\xff" * 500
		client = self.make(response(200, content=pdf, headers={"Content-Type": "application/pdf"}))
		self.get(client)
		self.assertEqual(self.records[0].response, f"<binary {len(pdf)} bytes>")

	def test_transport_error_record(self):
		client = self.make(requests.ReadTimeout("read timed out"))
		with self.assertRaises(CarrierTransientError):
			self.post(client)
		record = self.records[0]
		self.assertIsNone(record.status_code)
		self.assertIsNone(record.response)
		self.assertTrue(record.error.ambiguous)

	def test_auth_failure_reported(self):
		class BrokenAuth(FakeAuth):
			def headers(self):
				raise CarrierAuthError("token rejected")

		client = self.make(auth=BrokenAuth())
		with self.assertRaises(CarrierAuthError):
			self.get(client)
		self.assertIsInstance(self.records[0].error, CarrierAuthError)
