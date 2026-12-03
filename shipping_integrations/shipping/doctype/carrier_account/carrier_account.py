# Copyright (c) 2026, Can Demiralp and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

from shipping_integrations.shipping.services import accounts, registry


class CarrierAccount(Document):
	"""Credentials and configuration of one carrier contract. Validation never calls the carrier."""

	def validate(self):
		adapter_class = self._adapter_class()
		self._validate_required_credentials(adapter_class)
		self._validate_label_format(adapter_class)
		self._validate_addresses()
		self._validate_products()
		self._validate_single_production_account()
		if cint(self.rate_limit_per_minute) < 1:
			frappe.throw(_("Rate Limit per Minute must be at least 1"))

	@frappe.whitelist()
	def test_connection(self):
		frappe.only_for("Shipping Manager")
		self.check_permission("write")
		return accounts.test_connection(self.name)

	def _adapter_class(self):
		adapters = registry.get_adapters()
		if self.carrier not in adapters:
			frappe.throw(
				_("Carrier {0} is not registered. Registered carriers: {1}").format(
					frappe.bold(self.carrier), ", ".join(sorted(adapters)) or _("none")
				)
			)
		return adapters[self.carrier]

	def _validate_required_credentials(self, adapter_class):
		missing = []
		for fieldname in sorted(adapter_class.capabilities.required_credentials):
			df = self.meta.get_field(fieldname)
			if not df:
				frappe.throw(
					_("Carrier {0} requires {1}, which is not a Carrier Account field").format(
						self.carrier, fieldname
					)
				)
			if not self.get(fieldname):
				missing.append(_(df.label))
		if missing:
			frappe.throw(
				_("Carrier {0} requires: {1}").format(frappe.bold(self.carrier), ", ".join(missing)),
				title=_("Missing credentials"),
			)

	def _validate_label_format(self, adapter_class):
		formats = sorted(f.value for f in adapter_class.capabilities.label_formats)
		if self.label_format not in formats:
			frappe.throw(
				_("Carrier {0} does not support label format {1}. Supported: {2}").format(
					self.carrier, self.label_format, ", ".join(formats)
				)
			)

	def _validate_addresses(self):
		if not self.return_address:
			self.return_address = self.sender_address
		# A return Shipment is delivered to the return address, which ERPNext requires to be the company's.
		for label, address in (
			(_("Sender Address"), self.sender_address),
			(_("Return Address"), self.return_address),
		):
			if address and not frappe.db.exists(
				"Dynamic Link",
				{
					"parenttype": "Address",
					"parent": address,
					"link_doctype": "Company",
					"link_name": self.company,
				},
			):
				frappe.throw(
					_("{0} {1} does not belong to company {2}").format(
						label, frappe.bold(address), frappe.bold(self.company)
					)
				)

	def _validate_products(self):
		seen = set()
		for row in self.products:
			if not row.enabled:
				continue
			key = (row.direction, row.country, row.service_level)
			if key in seen:
				frappe.throw(
					_("Row #{0}: {1} / {2} / {3} is mapped twice").format(
						row.idx, row.direction, row.country, row.service_level
					)
				)
			seen.add(key)

	def _validate_single_production_account(self):
		if not (self.enabled and self.environment == "Production") or self.allow_multiple:
			return
		other = frappe.db.get_value(
			"Carrier Account",
			{
				"carrier": self.carrier,
				"company": self.company,
				"environment": "Production",
				"enabled": 1,
				"name": ("!=", self.name or ""),
			},
		)
		if other:
			frappe.throw(
				_(
					"{0} is already the enabled Production account for carrier {1} and company {2}. "
					"Disable it, or set Allow Multiple Production Accounts."
				).format(frappe.bold(other), self.carrier, self.company)
			)


@frappe.whitelist()
def get_carrier_options() -> dict:
	"""Registered carriers with their label formats and required credential fields (for the form)."""
	frappe.has_permission("Carrier Account", "read", throw=True)
	return {
		code: {
			"label_formats": sorted(f.value for f in cls.capabilities.label_formats),
			"required_credentials": sorted(cls.capabilities.required_credentials),
		}
		for code, cls in registry.get_adapters().items()
	}
