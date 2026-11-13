"""Fixtures for integration tests on the test site: a company, its address, carrier accounts."""

from unittest.mock import patch

import frappe

from shipping_integrations.shipping.tests.fakes import OAUTH_PATH

FAKE_PATH = "shipping_integrations.shipping.tests.core.test_contract.FakeAdapter"
TEST_CARRIERS = {"fake": [FAKE_PATH], "fake_oauth": [OAUTH_PATH]}

COMPANY = "_Test Shipping Company"
OTHER_COMPANY = "_Test Shipping Company 2"

CLIENT_ID = "client-id-4f9a2c7e"
CLIENT_SECRET = "s3cr3t-9b8c7d6e5f4a"
API_KEY = "apikey-1e2d3c4b5a69"
WEBHOOK_SECRET = "whsec-0a9b8c7d6e5f"


def carrier_hooks(value=None):
	"""Patch the `shipping_carriers` hook as frappe.get_hooks returns it: {code: [path, ...]}."""
	value = TEST_CARRIERS if value is None else value
	real = frappe.get_hooks

	def fake(hook=None, *args, **kwargs):
		return value if hook == "shipping_carriers" else real(hook, *args, **kwargs)

	return patch("frappe.get_hooks", side_effect=fake)


def ensure_company(name: str = COMPANY, abbr: str = "_TSC") -> str:
	if not frappe.db.exists("Company", name):
		# The test site skips the setup wizard; Company.on_update needs this record from it.
		if not frappe.db.exists("Warehouse Type", "Transit"):
			frappe.get_doc({"doctype": "Warehouse Type", "name": "Transit"}).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "Company",
				"company_name": name,
				"abbr": abbr,
				"default_currency": "EUR",
				"country": "Netherlands",
				"create_chart_of_accounts_based_on": "Standard Template",
				"chart_of_accounts": "Standard",
			}
		).insert(ignore_permissions=True)
	return name


def company_address(company: str = COMPANY) -> str:
	title = f"{company} Warehouse"
	if name := frappe.db.get_value("Address", {"address_title": title}):
		return name
	# Normally made by the setup wizard, which the test site skips.
	if not frappe.db.exists("Address Template", {"is_default": 1}):
		frappe.get_doc({"doctype": "Address Template", "country": "Netherlands", "is_default": 1}).insert(
			ignore_permissions=True
		)
	return (
		frappe.get_doc(
			{
				"doctype": "Address",
				"address_title": title,
				"address_type": "Shipping",
				"address_line1": "Industrieweg 10",
				"city": "Utrecht",
				"pincode": "3542AD",
				"country": "Netherlands",
				"is_your_company_address": 1,
				"links": [{"link_doctype": "Company", "link_name": company}],
			}
		)
		.insert(ignore_permissions=True)
		.name
	)


def make_account(name: str = "_Test Fake Account", *, insert: bool = True, **overrides):
	values = {
		"doctype": "Carrier Account",
		"account_name": name,
		"carrier": "fake",
		"enabled": 1,
		"environment": "Sandbox",
		"company": COMPANY,
		"client_id": CLIENT_ID,
		"client_secret": CLIENT_SECRET,
		"api_key": API_KEY,
		"webhook_secret": WEBHOOK_SECRET,
		"customer_code": "DEVC",
		"customer_number": "11223344",
		"sender_address": company_address(),
		"label_format": "PDF_A6_PORTRAIT",
		"rate_limit_per_minute": 60,
	}
	doc = frappe.get_doc({**values, **overrides})
	return doc.insert(ignore_permissions=True) if insert else doc


def make_user(email: str, *roles: str) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc(
			{
				"doctype": "User",
				"email": email,
				"first_name": email.split("@")[0],
				"send_welcome_email": 0,
				"roles": [{"role": role} for role in roles],
			}
		).insert(ignore_permissions=True)
	return email


def set_settings(**values) -> None:
	settings = frappe.get_single("Shipping Settings")
	settings.update(values)
	settings.save(ignore_permissions=True)
