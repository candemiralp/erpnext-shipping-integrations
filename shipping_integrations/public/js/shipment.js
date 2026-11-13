// Copyright (c) 2026, Magnatlas and contributors
// For license information, please see license.txt

frappe.ui.form.on("Shipment", {
	setup(frm) {
		frm.set_query("si_carrier_account", () => ({
			filters: frm.doc.pickup_company
				? { enabled: 1, company: frm.doc.pickup_company }
				: { enabled: 1 },
		}));
	},

	onload(frm) {
		if (!frm.is_new() || frm.doc.si_carrier_account) {
			return;
		}
		frappe
			.xcall("shipping_integrations.shipping.services.shipments.get_defaults")
			.then((defaults) => {
				for (const [fieldname, value] of Object.entries(defaults || {})) {
					if (value) {
						frm.set_value(fieldname, value);
					}
				}
			});
	},
});
