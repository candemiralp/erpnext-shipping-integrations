"""Test doubles for the HTTP layer (pure): a scripted session, responses, and an adapter that
authenticates with OAuth 2.0 and talks through `CarrierHttpClient`."""

import json

import requests

from shipping_integrations.shipping.http.auth import OAuth2ClientCredentials
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter

OAUTH_PATH = "shipping_integrations.shipping.tests.fakes.OAuthFakeAdapter"


def response(status=200, body=None, *, headers=None, content=None) -> requests.Response:
	"""A `requests.Response`: `body` is sent as JSON, `content` as raw bytes."""
	resp = requests.Response()
	resp.status_code = status
	if content is None:
		content = json.dumps(body).encode() if body is not None else b""
		resp.headers["Content-Type"] = "application/json"
	resp._content = content
	resp.headers.update(headers or {})
	return resp


def token(access_token="tok-4c1d7e9a2b3f", expires_in=3600) -> requests.Response:
	return response(200, {"access_token": access_token, "token_type": "Bearer", "expires_in": expires_in})


class FakeSession:
	"""Returns (or raises) the scripted outcomes in order, for `request` and `post` alike."""

	def __init__(self, *outcomes):
		self.outcomes = list(outcomes)
		self.calls = []

	def request(self, method, url, **kwargs):
		self.calls.append({"method": method, "url": url, **kwargs})
		if not self.outcomes:
			raise AssertionError(f"unexpected call: {method} {url}")
		outcome = self.outcomes.pop(0)
		if isinstance(outcome, BaseException):
			raise outcome
		return outcome

	def post(self, url, **kwargs):
		return self.request("POST", url, **kwargs)


class OAuthFakeAdapter(FakeAdapter):
	code = "fake_oauth"
	token_url = "https://auth.fake.example/oauth2/token"
	base_url = "https://api.fake.example/v1"

	@classmethod
	def make_auth(cls, account, *, cache, session):
		credentials = account.credentials
		return OAuth2ClientCredentials(
			cls.token_url,
			credentials["client_id"],
			credentials["client_secret"],
			None,
			cache,
			session=session,
		)

	@classmethod
	def parse_error(cls, response):
		return [error["message"] for error in response.json().get("errors", [])]

	def ping(self, account):
		self.http.request("GET", f"{self.base_url}/ping", operation="ping", idempotent=True)

	def announce(self, account, payload):
		return self.http.request(
			"POST", f"{self.base_url}/shipments", json=payload, operation="announce", idempotent=False
		).json()
