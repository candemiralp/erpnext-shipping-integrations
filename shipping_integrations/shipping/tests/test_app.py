import frappe
from frappe.tests.utils import FrappeTestCase

APP = "shipping_integrations"


class TestAppSmoke(FrappeTestCase):
	def test_app_is_installed(self):
		self.assertIn(APP, frappe.get_installed_apps())

	def test_depends_only_on_erpnext(self):
		self.assertEqual(frappe.get_hooks("required_apps", app_name=APP), ["erpnext"])

	def test_extension_hooks_are_registered_and_empty(self):
		for hook in ("shipping_carriers", "shipping_event_handlers"):
			with self.subTest(hook=hook):
				self.assertEqual(frappe.get_hooks(hook, app_name=APP), {})

	def test_module_def_exists(self):
		self.assertEqual(frappe.db.get_value("Module Def", "Shipping", "app_name"), APP)
