import frappe
from frappe.tests.utils import FrappeTestCase

from shipping_integrations.shipping.doctype.carrier_account.carrier_account import get_carrier_options
from shipping_integrations.shipping.tests.utils import make_user

SHIPPING_USER = "si-shipping-user@example.com"
SHIPPING_MANAGER = "si-shipping-manager@example.com"
DOCTYPES = (
	"Carrier Account",
	"Shipping Log",
	"Shipping Settings",
	"Shipping Event",
	"Shipping Event Delivery",
)


class TestPermissions(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(SHIPPING_USER, "Shipping User")
		make_user(SHIPPING_MANAGER, "Shipping Manager")

	def tearDown(self):
		frappe.set_user("Administrator")

	def test_shipping_user_has_no_access(self):
		for doctype in DOCTYPES:
			for ptype in ("read", "write", "create"):
				with self.subTest(doctype=doctype, ptype=ptype):
					self.assertFalse(frappe.has_permission(doctype, ptype, user=SHIPPING_USER))

	def test_shipping_manager_reads_everything(self):
		for doctype in DOCTYPES:
			with self.subTest(doctype=doctype):
				self.assertTrue(frappe.has_permission(doctype, "read", user=SHIPPING_MANAGER))

	def test_shipping_manager_manages_accounts_and_settings(self):
		for doctype in ("Carrier Account", "Shipping Settings"):
			with self.subTest(doctype=doctype):
				self.assertTrue(frappe.has_permission(doctype, "write", user=SHIPPING_MANAGER))
		self.assertTrue(frappe.has_permission("Carrier Account", "create", user=SHIPPING_MANAGER))

	def test_shipping_log_is_read_only_in_the_ui(self):
		for ptype in ("write", "create"):
			with self.subTest(ptype=ptype):
				self.assertFalse(frappe.has_permission("Shipping Log", ptype, user=SHIPPING_MANAGER))

	def test_outbox_is_read_only_in_the_ui(self):
		for doctype in ("Shipping Event", "Shipping Event Delivery"):
			for ptype in ("write", "create", "delete"):
				with self.subTest(doctype=doctype, ptype=ptype):
					self.assertFalse(frappe.has_permission(doctype, ptype, user=SHIPPING_MANAGER))

	def test_only_the_manager_deletes_shipping_logs(self):
		self.assertTrue(frappe.has_permission("Shipping Log", "delete", user=SHIPPING_MANAGER))
		self.assertFalse(frappe.has_permission("Shipping Log", "delete", user=SHIPPING_USER))

	def test_carrier_options_need_account_access(self):
		frappe.set_user(SHIPPING_USER)
		with self.assertRaises(frappe.PermissionError):
			get_carrier_options()
		frappe.set_user(SHIPPING_MANAGER)
		self.assertIsInstance(get_carrier_options(), dict)

	def test_test_connection_needs_shipping_manager(self):
		frappe.set_user(SHIPPING_USER)
		doc = frappe.new_doc("Carrier Account")
		with self.assertRaises(frappe.PermissionError):
			doc.test_connection()
