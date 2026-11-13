# Custom fields on ERPNext core DocTypes, applied by install.ensure_custom_fields().
# Every fieldname uses the `si_` prefix. Never edit ERPNext JSON instead.
from shipping_integrations.shipping.core.enums import LabelStatus, ParcelStatus, ServiceLevel


def _options(enum, *, blank=False) -> str:
	return "\n".join(([""] if blank else []) + [member.value for member in enum])


CUSTOM_FIELDS = {
	"Shipment": [
		{
			"fieldname": "si_section",
			"fieldtype": "Section Break",
			"label": "Shipping Integrations",
			"collapsible": 1,
			"insert_after": "tracking_status_info",
		},
		{
			"fieldname": "si_carrier_account",
			"fieldtype": "Link",
			"label": "Carrier Account",
			"options": "Carrier Account",
			"allow_on_submit": 1,
			"insert_after": "si_section",
		},
		{
			"fieldname": "si_service_level",
			"fieldtype": "Select",
			"label": "Service Level",
			"options": _options(ServiceLevel),
			"default": ServiceLevel.STANDARD.value,
			"allow_on_submit": 1,
			"insert_after": "si_carrier_account",
		},
		{
			"fieldname": "si_options",
			"fieldtype": "Small Text",
			"label": "Options",
			"description": 'Extra service levels as a JSON list, e.g. ["SIGNATURE"]',
			"allow_on_submit": 1,
			"insert_after": "si_service_level",
		},
		{
			"fieldname": "si_is_return",
			"fieldtype": "Check",
			"label": "Is Return",
			"read_only": 1,
			"insert_after": "si_options",
		},
		{
			"fieldname": "si_return_against",
			"fieldtype": "Link",
			"label": "Return Against",
			"options": "Shipment",
			"read_only": 1,
			"depends_on": "si_is_return",
			"insert_after": "si_is_return",
		},
		{
			"fieldname": "si_column_break",
			"fieldtype": "Column Break",
			"insert_after": "si_return_against",
		},
		{
			"fieldname": "si_label_status",
			"fieldtype": "Select",
			"label": "Label Status",
			"options": _options(LabelStatus),
			"default": LabelStatus.NOT_REQUESTED.value,
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 1,
			"in_standard_filter": 1,
			"insert_after": "si_column_break",
		},
		{
			"fieldname": "si_status",
			"fieldtype": "Select",
			"label": "Parcel Status",
			"options": _options(ParcelStatus, blank=True),
			"read_only": 1,
			"no_copy": 1,
			"allow_on_submit": 1,
			"insert_after": "si_label_status",
		},
		{
			"fieldname": "si_reference",
			"fieldtype": "Data",
			"label": "Carrier Reference",
			"description": "Sent to the carrier; set to the Shipment name on submit",
			"read_only": 1,
			"no_copy": 1,
			"unique": 1,
			"insert_after": "si_status",
		},
		{
			"fieldname": "si_label_attempt",
			"fieldtype": "Int",
			"label": "Label Attempt",
			"read_only": 1,
			"no_copy": 1,
			"insert_after": "si_reference",
		},
	],
	"Address": [
		{
			"fieldname": "si_address_section",
			"fieldtype": "Section Break",
			"label": "Street and House Number (Shipping)",
			"description": "Filled by Check for shipping. When filled, these win over Address Line 1.",
			"collapsible": 1,
			"insert_after": "disabled",
		},
		{
			"fieldname": "si_street",
			"fieldtype": "Data",
			"label": "Street",
			"insert_after": "si_address_section",
		},
		{
			"fieldname": "si_house_number",
			"fieldtype": "Data",
			"label": "House Number",
			"insert_after": "si_street",
		},
		{
			"fieldname": "si_address_column_break",
			"fieldtype": "Column Break",
			"insert_after": "si_house_number",
		},
		{
			"fieldname": "si_house_number_addition",
			"fieldtype": "Data",
			"label": "House Number Addition",
			"insert_after": "si_address_column_break",
		},
		{
			"fieldname": "si_address_verified",
			"fieldtype": "Check",
			"label": "Address Verified",
			"read_only": 1,
			"insert_after": "si_house_number_addition",
		},
	],
}
