"""Redaction for logs (overview §3.2). Pure: the HTTP client redacts before reporting a call."""

import base64
import binascii
import json
import re
from collections.abc import Mapping
from typing import Any

REDACTED = "***"
MAX_LOG_BYTES = 64 * 1024

# Keys are compared lower case with "-" and "_" removed, so `X-Api-Key`, `accessToken` and
# `webhook_secret` match too. `key` matches only exactly: `tracking_key` stays readable.
_EXACT = frozenset({"authorization", "key", "apikey"})
_SUFFIXES = ("apikey", "token", "secret", "password")

# A long base64 string inside a JSON body is a label (PostNL returns labels that way).
_BASE64_MIN_LENGTH = 1024
_BASE64 = re.compile(r"[A-Za-z0-9+/\r\n]+={0,2}")

_TEXT_TYPES = ("json", "xml", "text/", "x-www-form-urlencoded", "javascript")


def is_sensitive(key: Any) -> bool:
	if not isinstance(key, str):
		return False
	normalised = key.lower().replace("-", "").replace("_", "")
	return normalised in _EXACT or normalised.endswith(_SUFFIXES)


def redact(obj: Any) -> Any:
	"""A copy of `obj` with sensitive values replaced, recursively through dicts and lists."""
	if isinstance(obj, Mapping):
		return {key: REDACTED if is_sensitive(key) else redact(value) for key, value in obj.items()}
	if isinstance(obj, list | tuple):
		return [redact(value) for value in obj]
	if isinstance(obj, bytes | bytearray):
		return binary_placeholder(len(obj))
	if isinstance(obj, str) and _looks_like_base64(obj):
		return binary_placeholder(_decoded_length(obj))
	return obj


def binary_placeholder(size: int) -> str:
	return f"<binary {size} bytes>"


def body_for_log(content: bytes | None, content_type: str | None) -> str | None:
	"""A response body as safe text: redacted JSON, binary replaced, truncated to 64 KB."""
	if content is None:
		return None
	content_type = (content_type or "").lower()
	if content and not any(marker in content_type for marker in _TEXT_TYPES):
		return binary_placeholder(len(content))
	try:
		text = content.decode("utf-8")
	except UnicodeDecodeError:
		return binary_placeholder(len(content))

	try:
		parsed = json.loads(text)
	except ValueError:
		return truncate(text)
	return to_log_text(parsed)


def to_log_text(obj: Any) -> str:
	"""Redact and serialise `obj` for a log field."""
	return truncate(json.dumps(redact(obj), indent=1, ensure_ascii=False, default=str, sort_keys=True))


def truncate(text: str, limit: int = MAX_LOG_BYTES) -> str:
	encoded = text.encode("utf-8")
	if len(encoded) <= limit:
		return text
	kept = encoded[:limit].decode("utf-8", errors="ignore")
	return f"{kept}\n… [truncated, {len(encoded)} bytes in total]"


def _looks_like_base64(value: str) -> bool:
	return len(value) >= _BASE64_MIN_LENGTH and _BASE64.fullmatch(value) is not None


def _decoded_length(value: str) -> int:
	try:
		return len(base64.b64decode(value, validate=False))
	except (binascii.Error, ValueError):
		return len(value)
