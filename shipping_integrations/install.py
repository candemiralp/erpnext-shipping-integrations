import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import setup_custom_perms
from frappe.query_builder import DocType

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

# The return email (story 13): a starting point, never overwritten. Its context is minimal on purpose
# (services/return_delivery.py): no prices, no order contents.
RETURN_EMAIL_TEMPLATE = "Shipping Return Label"
RETURN_EMAIL_SUBJECT = "Your return label for {{ original_shipment }}"
RETURN_EMAIL_RESPONSE = """<p>Dear {{ customer_name }},</p>
<p>Here is how to send your return for shipment {{ original_shipment }} with {{ carrier }}.</p>
{% if return_code %}
<p>Your return code is <strong>{{ return_code }}</strong>; it is attached as well. Take the parcel and
this code (printed or on your phone) to a {{ carrier }} point. They print the label for you.</p>
{% else %}
<p>Print the attached return label, stick it on the parcel over any old labels, and take the parcel to
a {{ carrier }} point.</p>
{% endif %}
{% if expires_on %}<p>The return label is valid until {{ expires_on }}.</p>{% endif %}
<p>Kind regards</p>
"""


def before_install():
	check_conflicting_apps()


def after_install():
	ensure_roles()
	ensure_custom_fields()
	ensure_permissions()
	ensure_return_email_template()


def after_migrate():
	check_conflicting_apps()
	ensure_roles()
	ensure_custom_fields()
	ensure_permissions()
	ensure_return_email_template()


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


def ensure_return_email_template():
	"""Create the return email template when it is missing; an existing one is never changed. Saved
	Shipping Settings get it as their template only when it was just created (an empty field may be a
	choice). Never-saved settings are left alone: their field default names it, and storing one value
	would make Frappe drop the other fields' defaults."""
	if frappe.db.exists("Email Template", RETURN_EMAIL_TEMPLATE):
		return
	frappe.get_doc(
		{
			"doctype": "Email Template",
			"name": RETURN_EMAIL_TEMPLATE,
			"subject": RETURN_EMAIL_SUBJECT,
			"response": RETURN_EMAIL_RESPONSE,
		}
	).insert(ignore_permissions=True)
	singles = DocType("Singles")
	saved = (
		frappe.qb.from_(singles).select(singles.field).where(singles.doctype == "Shipping Settings").limit(1)
	).run()
	if saved and not frappe.db.get_single_value("Shipping Settings", "return_email_template"):
		frappe.db.set_single_value("Shipping Settings", "return_email_template", RETURN_EMAIL_TEMPLATE)
