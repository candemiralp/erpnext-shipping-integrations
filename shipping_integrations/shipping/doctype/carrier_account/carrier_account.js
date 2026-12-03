// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

const CREDENTIAL_FIELDS = [
	"client_id",
	"client_secret",
	"api_key",
	"webhook_secret",
	"customer_code",
	"customer_number",
	"account_number",
];

frappe.ui.form.on("Carrier Account", {
	setup(frm) {
		for (const fieldname of ["sender_address", "return_address"]) {
			frm.set_query(fieldname, () => ({
				query: "frappe.contacts.doctype.address.address.address_query",
				filters: { link_doctype: "Company", link_name: frm.doc.company },
			}));
		}
	},

	onload(frm) {
		frappe
			.xcall(
				"shipping_integrations.shipping.doctype.carrier_account.carrier_account.get_carrier_options"
			)
			.then((options) => {
				frm.carrier_options = options;
				frm.set_df_property("carrier", "options", ["", ...Object.keys(options).sort()]);
				frm.trigger("apply_carrier_options");
			});
	},

	refresh(frm) {
		if (!frm.is_new()) {
			frm.add_custom_button(__("Test connection"), () => {
				if (frm.is_dirty()) {
					frappe.msgprint(__("Save the account first."));
					return;
				}
				frm.call({
					method: "test_connection",
					doc: frm.doc,
					freeze: true,
					freeze_message: __("Connecting to the carrier…"),
				}).then(({ message }) => {
					frappe.msgprint({
						title: message.ok ? __("Connection OK") : __("Connection failed"),
						message: message.message,
						indicator: message.ok ? "green" : "red",
					});
				});
			});
		}
	},

	carrier(frm) {
		frm.trigger("apply_carrier_options");
	},

	apply_carrier_options(frm) {
		const options = (frm.carrier_options || {})[frm.doc.carrier];
		const required = options ? options.required_credentials : [];
		for (const fieldname of CREDENTIAL_FIELDS) {
			frm.toggle_reqd(fieldname, required.includes(fieldname));
		}
		if (options) {
			frm.set_df_property("label_format", "options", options.label_formats);
			if (!options.label_formats.includes(frm.doc.label_format)) {
				frm.set_value("label_format", options.label_formats[0]);
			}
		}
	},
});
