import base64
import json
import unittest

from shipping_integrations.shipping.http.redaction import (
	MAX_LOG_BYTES,
	body_for_log,
	is_sensitive,
	redact,
	to_log_text,
	truncate,
)


class TestRedact(unittest.TestCase):
	def test_overview_keys_any_case_and_separator(self):
		for key in (
			"authorization",
			"Authorization",
			"apikey",
			"ApiKey",
			"api_key",
			"X-Api-Key",
			"access_token",
			"accessToken",
			"refresh_token",
			"refreshToken",
			"client_secret",
			"CLIENT-SECRET",
			"password",
			"key",
			"Key",
			"secret",
			"webhook_secret",
		):
			with self.subTest(key=key):
				self.assertTrue(is_sensitive(key))

	def test_ordinary_keys_kept(self):
		for key in ("tracking_key", "client_id", "barcode", "monkey", "name", 1, None):
			with self.subTest(key=key):
				self.assertFalse(is_sensitive(key))

	def test_nested_and_lists(self):
		payload = {
			"Customer": {"Address": [{"City": "Utrecht", "password": "p"}], "ApiKey": "k"},
			"items": [[{"secret": "s"}], "plain"],
			"tracking_key": "postnl:3S1",
		}
		self.assertEqual(
			redact(payload),
			{
				"Customer": {"Address": [{"City": "Utrecht", "password": "***"}], "ApiKey": "***"},
				"items": [[{"secret": "***"}], "plain"],
				"tracking_key": "postnl:3S1",
			},
		)
		self.assertEqual(payload["Customer"]["ApiKey"], "k", "the input is not modified")

	def test_bytes_and_base64_become_placeholders(self):
		label = b"%PDF-1.4" + b"\x00" * 2000
		encoded = base64.b64encode(label).decode()
		self.assertEqual(redact({"label": label}), {"label": f"<binary {len(label)} bytes>"})
		self.assertEqual(redact({"Content": encoded}), {"Content": f"<binary {len(label)} bytes>"})
		self.assertEqual(redact({"note": "short text"}), {"note": "short text"})


class TestBodyForLog(unittest.TestCase):
	def test_json_redacted(self):
		body = json.dumps({"access_token": "tok-123456789", "expires_in": 3600}).encode()
		text = body_for_log(body, "application/json; charset=utf-8")
		self.assertNotIn("tok-123456789", text)
		self.assertEqual(json.loads(text), {"access_token": "***", "expires_in": 3600})

	def test_binary_replaced(self):
		pdf = b"%PDF-1.4 label bytes \xff\xfe"
		self.assertEqual(body_for_log(pdf, "application/pdf"), f"<binary {len(pdf)} bytes>")
		self.assertEqual(body_for_log(b"\xff\xfe\x00", "text/plain"), "<binary 3 bytes>")
		self.assertEqual(body_for_log(b"abc", None), "<binary 3 bytes>")

	def test_label_inside_json_replaced(self):
		label = b"%PDF" + bytes(range(256)) * 10
		body = json.dumps({"Labels": [{"Content": base64.b64encode(label).decode()}]}).encode()
		text = body_for_log(body, "application/json")
		self.assertIn(f"<binary {len(label)} bytes>", text)

	def test_text_kept_and_empty(self):
		self.assertEqual(body_for_log(b"Bad Gateway", "text/html"), "Bad Gateway")
		self.assertEqual(body_for_log(b"", None), "")
		self.assertIsNone(body_for_log(None, None))

	def test_truncated_to_64_kb(self):
		big = {"rows": ["x" * 100] * 1000}
		text = to_log_text(big)
		self.assertLessEqual(len(text.encode()), MAX_LOG_BYTES + 100)
		self.assertIn("[truncated,", text)

	def test_truncate_keeps_multibyte_text_valid(self):
		text = truncate("€" * 100, limit=10)
		self.assertTrue(text.startswith("€€€"))
		self.assertIn("300 bytes in total", text)
		self.assertEqual(truncate("short"), "short")
