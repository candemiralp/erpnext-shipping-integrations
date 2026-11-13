import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import setup_custom_perms

from shipping_integrations.setup.custom_fields import CUSTOM_FIELDS

ROLES = ("Shipping User", "Shipping Manager")

# Shipment permissions of the shipping roles (Custom DocPerm on the core DocType). Amend stays
# off; see docs/decisions.md (ADR-006).
_SHIPMENT_USER = ("read", "write", "create", "submit", "print", "email", "report", "share")
SHIPMENT_PERMISSIONS = {
	"Shipping User": _SHIPMENT_USER,
	"Shipping Manager": (*_SHIPMENT_USER, "cancel", "delete", "export"),
}

# Apps that write the same core Shipment fields (carrier, AWB, tracking) as this app.
CONFLICTING_APPS = ("erpnext_shipping",)


def before_install():
	check_conflicting_apps()


def after_install():
	ensure_roles()
	ensure_custom_fields()
	ensure_permissions()


def after_migrate():
	check_conflicting_apps()
	ensure_roles()
	ensure_custom_fields()
	ensure_permissions()


def check_conflicting_apps():
	installed = set(frappe.get_installed_apps())
	for app in CONFLICTING_APPS:
		if app in installed:
			frappe.throw(
				_(
					"Shipping Integrations cannot run on a site that has {0} installed. Both apps write "
					"the carrier, AWB and tracking fields of Shipment. Uninstall {0} first."
				).format(frappe.bold(app)),
				title=_("Conflicting app installed"),
			)


def ensure_roles():
	for role_name in ROLES:
		if not frappe.db.exists("Role", role_name):
			frappe.get_doc({"doctype": "Role", "role_name": role_name, "desk_access": 1}).insert(
				ignore_permissions=True
			)


def ensure_custom_fields():
	create_custom_fields(CUSTOM_FIELDS, update=True)


def ensure_permissions():
	"""Add the Shipment rules of the shipping roles when missing. An existing rule is kept as is,
	so a change made in the Role Permission Manager survives migrate."""
	setup_custom_perms("Shipment")
	for role, ptypes in SHIPMENT_PERMISSIONS.items():
		rule = {"parent": "Shipment", "role": role, "permlevel": 0, "if_owner": 0}
		if frappe.db.exists("Custom DocPerm", rule):
			continue
		frappe.get_doc(
			{
				"doctype": "Custom DocPerm",
				"parenttype": "DocType",
				"parentfield": "permissions",
				**rule,
				**dict.fromkeys(ptypes, 1),
			}
		).insert(ignore_permissions=True)
	frappe.clear_cache(doctype="Shipment")
