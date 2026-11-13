import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from shipping_integrations.setup.custom_fields import CUSTOM_FIELDS

ROLES = ("Shipping User", "Shipping Manager")

# Apps that write the same core Shipment fields (carrier, AWB, tracking) as this app.
CONFLICTING_APPS = ("erpnext_shipping",)


def before_install():
	check_conflicting_apps()


def after_install():
	ensure_roles()
	ensure_custom_fields()


def after_migrate():
	check_conflicting_apps()
	ensure_roles()
	ensure_custom_fields()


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
