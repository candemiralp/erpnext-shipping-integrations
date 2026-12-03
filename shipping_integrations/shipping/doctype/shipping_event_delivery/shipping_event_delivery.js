// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

const EVENTS = "shipping_integrations.shipping.services.events";

frappe.ui.form.on("Shipping Event Delivery", {
	refresh(frm) {
		if (!frappe.user.has_role("Shipping Manager")) return;
		if (["Failed", "Dead"].includes(frm.doc.status)) {
			frm.add_custom_button(__("Retry"), () =>
				frappe
					.call(`${EVENTS}.retry_delivery`, { delivery: frm.doc.name })
					.then(() => frm.reload_doc())
			);
		}
		if (frm.doc.status !== "Done") {
			frm.add_custom_button(__("Mark done"), () =>
				frappe.prompt(
					{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
					({ reason }) =>
						frappe
							.call(`${EVENTS}.mark_delivery_done`, {
								delivery: frm.doc.name,
								reason,
							})
							.then(() => frm.reload_doc()),
					__("Mark done"),
					__("Mark done")
				)
			);
		}
	},
});
