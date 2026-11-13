"""Carrier adapter registry (pure). Services pass the `shipping_carriers` hook and a resolver."""

from collections.abc import Callable, Mapping

from .adapter import BaseAdapter, Capabilities
from .errors import CapabilityError


def load_adapters(
	hook_values: Mapping[str, str], resolver: Callable[[str], object]
) -> dict[str, type[BaseAdapter]]:
	"""Resolve `{code: "dotted.path.AdapterClass"}` and check each class.

	A broken registration raises `ImportError`, so it fails loudly at startup.
	"""
	adapters = {}
	for code, path in hook_values.items():
		where = f"Carrier adapter {path!r} (registered as {code!r})"
		try:
			cls = resolver(path)
		except (ImportError, AttributeError) as exc:
			raise ImportError(f"{where} can't be imported: {exc}") from exc

		if not (isinstance(cls, type) and issubclass(cls, BaseAdapter)):
			raise ImportError(f"{where} is not a subclass of BaseAdapter")
		if getattr(cls, "code", None) != code:
			raise ImportError(f"{where} has code {getattr(cls, 'code', None)!r}; it must match the key")
		if not isinstance(getattr(cls, "capabilities", None), Capabilities):
			raise ImportError(f"{where} has no Capabilities in `capabilities`")
		adapters[code] = cls
	return adapters


def get_adapter(adapters: Mapping[str, type[BaseAdapter]], code: str) -> type[BaseAdapter]:
	try:
		return adapters[code]
	except KeyError:
		raise CapabilityError(
			f"No carrier adapter is registered for {code!r}", details={"carrier": code}
		) from None
