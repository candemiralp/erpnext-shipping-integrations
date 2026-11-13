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

	refresh(frm) {
		if (frm.doc.docstatus !== 1 || !frm.has_perm("write")) {
			return;
		}
		const status = frm.doc.si_label_status || "NOT_REQUESTED";
		const call = (method, args = {}) =>
			frappe
				.xcall(`shipping_integrations.shipping.services.labels.${method}`, {
					shipment: frm.doc.name,
					...args,
				})
				.then(() => frm.reload_doc());

		if (["NOT_REQUESTED", "FAILED"].includes(status)) {
			frm.add_custom_button(__("Create label"), () => call("create_label"));
		}
		if (status !== "UNKNOWN") {
			return;
		}
		frm.add_custom_button(__("Resolve"), () => call("resolve"));
		if (frappe.user.has_role("Shipping Manager")) {
			const group = __("Label");
			frm.add_custom_button(
				__("Mark as not created"),
				() =>
					frappe.confirm(
						__(
							"Only do this when the carrier portal shows no label for reference {0}. The label can then be requested again.",
							[frm.doc.si_reference || frm.doc.name]
						),
						() => call("mark_not_created")
					),
				group
			);
			frm.add_custom_button(
				__("Enter tracking manually"),
				() => enter_tracking(call),
				group
			);
		}
	},
});

function enter_tracking(call) {
	const dialog = new frappe.ui.Dialog({
		title: __("Enter tracking manually"),
		fields: [
			{
				fieldname: "tracking_numbers",
				fieldtype: "Small Text",
				label: __("Tracking Numbers"),
				description: __("One per parcel, one per line, in parcel order"),
				reqd: 1,
			},
		],
		primary_action_label: __("Save"),
		primary_action({ tracking_numbers }) {
			dialog.hide();
			call("enter_tracking_manually", { tracking_numbers });
		},
	});
	dialog.show();
}
