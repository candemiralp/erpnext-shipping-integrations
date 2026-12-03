import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from frappe.permissions import setup_custom_perms
from frappe.query_builder import DocType
from frappe.utils import cint
from frappe.utils.password import get_decrypted_password, set_encrypted_password

from shipping_integrations.setup.custom_fields import CUSTOM_FIELDS
from shipping_integrations.shipping.core.errors import CarrierTransientError
from shipping_integrations.shipping.http.auth import token_cache_key
from shipping_integrations.shipping.services.accounts import RedisTokenCache

ROLES = ("Shipping User", "Shipping Manager")
MODULE = "Shipping"  # custom fields carry it, so uninstalling the app removes them

# Shipment permissions of the shipping roles (Custom DocPerm on the core DocType). Amend stays
# off; see docs/decisions.md (ADR-006).
_SHIPMENT_USER = ("read", "write", "create", "submit", "print", "email", "report", "share")
SHIPMENT_PERMISSIONS = {
	"Shipping User": _SHIPMENT_USER,
	"Shipping Manager": (*_SHIPMENT_USER, "cancel", "delete", "export"),
}

# Number cards of the Shipping workspace (story 14): type Custom, counted by services/monitoring.py.
# Created here because this Frappe build doesn't sync number_card folders; `document_type` makes
# Frappe show a card only to users who can read that DocType.
_MONITORING = "shipping_integrations.shipping.services.monitoring"
NUMBER_CARDS = (
	("Shipping Label Problems", "card_label_problems", "Shipment", "#e24c4c"),
	("Shipping Unprinted Labels", "card_unprinted", "Shipping Parcel", "#ecad4b"),
	("Shipping Tracking Problems", "card_tracking_problems", "Shipping Parcel", "#ecad4b"),
	("Shipping Delivery Problems", "card_delivery_problems", "Shipping Event Delivery", "#e24c4c"),
	("Shipping Log Failures", "card_log_failures", "Shipping Log", "#7575ff"),
)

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
	# Before the DocTypes are synced: install then saves every Single with its defaults, and
	# Shipping Settings' return_email_template default must link to an existing template.
	ensure_return_email_template()


def after_install():
	ensure_roles()
	ensure_custom_fields()
	ensure_permissions()
	ensure_return_email_template()
	ensure_number_cards()


def after_migrate():
	check_conflicting_apps()
	ensure_roles()
	ensure_custom_fields()
	ensure_permissions()
	ensure_return_email_template()
	ensure_number_cards()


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
	fields = {doctype: [{**df, "module": MODULE} for df in dfs] for doctype, dfs in CUSTOM_FIELDS.items()}
	create_custom_fields(fields, update=True)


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


def ensure_number_cards():
	"""Create the workspace's number cards, or bring them back to these values."""
	for label, method, doctype, color in NUMBER_CARDS:
		values = {
			"label": label,
			"type": "Custom",
			"method": f"{_MONITORING}.{method}",
			"document_type": doctype,
			"color": color,
			"is_public": 1,
			"is_standard": 0,  # standard cards are exported to files in developer mode
			"module": MODULE,
			# The cards count documents. A currency makes Frappe show "€ 4.00" for 4, and insert
			# fills a None Link with the user's default currency: only "" stays empty.
			"currency": "",
		}
		if frappe.db.exists("Number Card", label):
			doc = frappe.get_doc("Number Card", label)
			if any(_differs(doc.get(field), value) for field, value in values.items()):
				doc.update(values)
				doc.save(ignore_permissions=True)
		else:
			frappe.get_doc({"doctype": "Number Card", "name": label, **values}).insert(
				ignore_permissions=True
			)


def _differs(current, wanted) -> bool:
	"""An empty Link reads back as None or "" depending on how it was saved."""
	if wanted == "":
		return current not in (None, "")
	return current != wanted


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


def before_uninstall():
	"""Remove what Frappe's uninstall doesn't: the shipping roles' rules on core Shipment. The custom
	fields go with the module (ensure_custom_fields), the DocTypes, workspace and cards too."""
	frappe.db.delete("Custom DocPerm", {"parent": "Shipment", "role": ("in", ROLES)})
	frappe.clear_cache(doctype="Shipment")


def prepare_restored_copy():
	"""Run on a site restored from a backup, before its scheduler runs (docs/usage/11-cutover.md):
	`bench --site <copy> execute shipping_integrations.install.prepare_restored_copy`.

	A copy must never poll, label or receive webhooks for production: the integration is switched
	off, Production Carrier Accounts are disabled, every webhook secret is replaced and the cached
	carrier tokens are dropped."""
	frappe.db.set_single_value("Shipping Settings", "enabled", 0)
	summary = {"disabled": [], "webhook_secrets_rotated": []}
	for row in frappe.get_all("Carrier Account", fields=["name", "environment", "enabled", "client_id"]):
		if row.environment == "Production" and cint(row.enabled):
			frappe.db.set_value("Carrier Account", row.name, "enabled", 0)
			summary["disabled"].append(row.name)
		if get_decrypted_password("Carrier Account", row.name, "webhook_secret", raise_exception=False):
			set_encrypted_password(
				"Carrier Account", row.name, frappe.generate_hash(length=32), "webhook_secret"
			)
			summary["webhook_secrets_rotated"].append(row.name)
		try:
			RedisTokenCache(token_cache_key(row.name, row.client_id or "")).delete()
		except CarrierTransientError:  # the copy's Redis isn't up: its token cache is empty anyway
			summary.setdefault("token_cache_not_cleared", []).append(row.name)
	return summary
