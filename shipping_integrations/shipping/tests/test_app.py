import frappe
from frappe.tests.utils import FrappeTestCase

APP = "shipping_integrations"


class TestAppSmoke(FrappeTestCase):
	def test_app_is_installed(self):
		self.assertIn(APP, frappe.get_installed_apps())

	def test_depends_only_on_erpnext(self):
		self.assertEqual(frappe.get_hooks("required_apps", app_name=APP), ["erpnext"])

	def test_extension_hooks_are_registered(self):
		# The app's own return email handler (story 13).
		self.assertEqual(
			frappe.get_hooks("shipping_event_handlers", app_name=APP),
			{
				"return_label_created": [
					"shipping_integrations.shipping.services.return_delivery.on_return_label_created"
				]
			},
		)
		self.assertEqual(
			frappe.get_hooks("shipping_carriers", app_name=APP),
			{
				"external": ["shipping_integrations.shipping.carriers.external.adapter.ExternalAdapter"],
				"postnl": ["shipping_integrations.shipping.carriers.postnl.adapter.PostNLAdapter"],
			},
		)

	def test_module_def_exists(self):
		self.assertEqual(frappe.db.get_value("Module Def", "Shipping", "app_name"), APP)
