from unittest.mock import patch

import frappe
from frappe.custom.doctype.custom_field.custom_field import delete_custom_fields
from frappe.tests.utils import FrappeTestCase

from shipping_integrations import install

# A Section Break has no DB column, so applying it causes no DDL (and no implicit commit).
TEST_FIELDS = {
	"Shipment": [
		{
			"fieldname": "si_scaffold_test",
			"fieldtype": "Section Break",
			"label": "Scaffold Test",
			"insert_after": "awb_number",
		}
	]
}


class TestEnsureRoles(FrappeTestCase):
	def test_twice_creates_each_role_once_with_desk_access(self):
		install.ensure_roles()
		install.ensure_roles()

		for role_name in install.ROLES:
			roles = frappe.get_all("Role", filters={"name": role_name}, fields=["name", "desk_access"])
			self.assertEqual(len(roles), 1)
			self.assertEqual(roles[0].desk_access, 1)


class TestEnsureCustomFields(FrappeTestCase):
	def test_twice_creates_each_field_once(self):
		self.addCleanup(delete_custom_fields, TEST_FIELDS)

		with patch.object(install, "CUSTOM_FIELDS", TEST_FIELDS):
			install.ensure_custom_fields()
			install.ensure_custom_fields()

		self.assertEqual(
			frappe.db.count("Custom Field", {"dt": "Shipment", "fieldname": "si_scaffold_test"}), 1
		)

	def test_runs_with_the_real_definitions(self):
		install.ensure_custom_fields()
		install.ensure_custom_fields()


def installed_apps_with(*extra):
	"""Patch frappe.get_installed_apps to add `extra` apps to the site.

	Like the real function, `_ensure_on_bench=True` returns only apps present on the bench,
	so translation loading inside frappe.throw does not try to import the fake apps.
	"""
	real = frappe.get_installed_apps

	def fake(*, _ensure_on_bench=False):
		apps = real(_ensure_on_bench=_ensure_on_bench)
		return apps if _ensure_on_bench else [*apps, *extra]

	return patch("frappe.get_installed_apps", side_effect=fake)


class TestEnsurePermissions(FrappeTestCase):
	def test_twice_adds_each_shipment_rule_once(self):
		install.ensure_permissions()
		install.ensure_permissions()

		for role in install.SHIPMENT_PERMISSIONS:
			with self.subTest(role=role):
				self.assertEqual(frappe.db.count("Custom DocPerm", {"parent": "Shipment", "role": role}), 1)
		self.assertTrue(frappe.db.exists("Custom DocPerm", {"parent": "Shipment", "role": "Stock Manager"}))

	def test_an_administrators_change_is_kept(self):
		rule = {"parent": "Shipment", "role": "Shipping User"}
		frappe.db.set_value("Custom DocPerm", rule, "submit", 0)
		install.ensure_permissions()
		self.assertEqual(frappe.db.get_value("Custom DocPerm", rule, "submit"), 0)


class TestConflictGuard(FrappeTestCase):
	def test_erpnext_shipping_installed_throws(self):
		with (
			installed_apps_with("erpnext_shipping"),
			self.assertRaisesRegex(frappe.ValidationError, "erpnext_shipping"),
		):
			install.check_conflicting_apps()

	def test_without_erpnext_shipping_passes(self):
		with installed_apps_with():
			install.check_conflicting_apps()

	def test_before_install_and_after_migrate_raise_on_conflict(self):
		with installed_apps_with("erpnext_shipping"):
			for hook in (install.before_install, install.after_migrate):
				with self.subTest(hook=hook.__name__), self.assertRaises(frappe.ValidationError):
					hook()
