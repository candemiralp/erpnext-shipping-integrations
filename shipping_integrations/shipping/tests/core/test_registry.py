import unittest

from shipping_integrations.shipping.core.errors import CapabilityError
from shipping_integrations.shipping.core.registry import get_adapter, load_adapters
from shipping_integrations.shipping.tests.core.test_contract import FakeAdapter


class NoCapabilities(FakeAdapter):
	capabilities = None


class NotAnAdapter:
	code = "fake"
	capabilities = FakeAdapter.capabilities


def resolver(objects):
	def resolve(path):
		try:
			return objects[path]
		except KeyError:
			raise AttributeError(f"module has no attribute {path!r}") from None

	return resolve


class TestLoadAdapters(unittest.TestCase):
	def test_valid_hook_loads(self):
		adapters = load_adapters({"fake": "x.FakeAdapter"}, resolver({"x.FakeAdapter": FakeAdapter}))
		self.assertEqual(adapters, {"fake": FakeAdapter})

	def test_empty_hook(self):
		self.assertEqual(load_adapters({}, resolver({})), {})

	def test_wrong_code(self):
		with self.assertRaisesRegex(ImportError, "must match the key"):
			load_adapters({"postnl": "x.FakeAdapter"}, resolver({"x.FakeAdapter": FakeAdapter}))

	def test_missing_capabilities(self):
		with self.assertRaisesRegex(ImportError, "Capabilities"):
			load_adapters({"fake": "x.NoCapabilities"}, resolver({"x.NoCapabilities": NoCapabilities}))

	def test_non_subclass(self):
		for obj in (NotAnAdapter, FakeAdapter(None), "not a class"):
			with self.subTest(obj=obj), self.assertRaisesRegex(ImportError, "not a subclass of BaseAdapter"):
				load_adapters({"fake": "x.Obj"}, resolver({"x.Obj": obj}))

	def test_unresolvable_path(self):
		with self.assertRaisesRegex(ImportError, "'x.Missing' .*can't be imported"):
			load_adapters({"fake": "x.Missing"}, resolver({}))


class TestGetAdapter(unittest.TestCase):
	def test_known_code(self):
		self.assertIs(get_adapter({"fake": FakeAdapter}, "fake"), FakeAdapter)

	def test_unknown_code(self):
		with self.assertRaisesRegex(CapabilityError, "dhl"):
			get_adapter({"fake": FakeAdapter}, "dhl")
