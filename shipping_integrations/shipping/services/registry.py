"""Carrier adapters registered through the `shipping_carriers` hook of installed apps."""

import frappe

from shipping_integrations.shipping.core import registry
from shipping_integrations.shipping.core.adapter import BaseAdapter


def get_adapters() -> dict[str, type[BaseAdapter]]:
	return registry.load_adapters(_hook_values(), frappe.get_attr)


def get_adapter(code: str) -> type[BaseAdapter]:
	return registry.get_adapter(get_adapters(), code)


def _hook_values() -> dict[str, str]:
	"""Frappe merges dict hooks into `{code: [path, ...]}`; one path per code is allowed."""
	values = {}
	for code, paths in frappe.get_hooks("shipping_carriers").items():
		unique = list(dict.fromkeys(paths))
		if len(unique) != 1:
			raise ImportError(f"Carrier code {code!r} must be registered once, got {unique}")
		values[code] = unique[0]
	return values
