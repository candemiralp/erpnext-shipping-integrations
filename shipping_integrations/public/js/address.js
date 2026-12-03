// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

const ADDRESS_METHODS = "shipping_integrations.shipping.services.addresses";

frappe.ui.form.on("Address", {
	refresh(frm) {
		const shipping_role =
			frappe.user.has_role("Shipping User") || frappe.user.has_role("Shipping Manager");
		if (frm.is_new() || !shipping_role) {
			return;
		}
		frm.add_custom_button(__("Check for shipping"), () => {
			if (frm.is_dirty()) {
				frappe.msgprint(__("Save the address first."));
				return;
			}
			frappe
				.xcall(`${ADDRESS_METHODS}.check_address`, { name: frm.doc.name })
				.then((result) => show_shipping_split(frm, result));
		});
	},
});

function show_shipping_split(frm, result) {
	const problems = result.problems.length
		? `<div class="alert alert-warning"><ul>${result.problems
				.map((problem) => `<li>${frappe.utils.escape_html(problem)}</li>`)
				.join("")}</ul>${__("Fill the street and house number below.")}</div>`
		: `<p>${__(
				"This is how labels will show the address. Confirm to save it on the address."
		  )}</p>`;

	const dialog = new frappe.ui.Dialog({
		title: __("Check for shipping"),
		fields: [
			{ fieldtype: "HTML", fieldname: "problems", options: problems },
			{
				fieldtype: "Data",
				fieldname: "street",
				label: __("Street"),
				reqd: 1,
				default: result.street,
			},
			{
				fieldtype: "Data",
				fieldname: "house_number",
				label: __("House Number"),
				description: __("Digits only"),
				reqd: 1,
				default: result.house_number,
			},
			{
				fieldtype: "Data",
				fieldname: "house_number_addition",
				label: __("House Number Addition"),
				default: result.house_number_addition,
			},
			{
				fieldtype: "Data",
				fieldname: "postal_code",
				label: __("Postcode"),
				read_only: 1,
				default: result.postal_code,
			},
		],
		primary_action_label: __("Confirm"),
		primary_action(values) {
			frappe
				.xcall(`${ADDRESS_METHODS}.confirm_address`, {
					name: frm.doc.name,
					street: values.street,
					house_number: values.house_number,
					house_number_addition: values.house_number_addition,
				})
				.then(() => {
					dialog.hide();
					frm.reload_doc();
					frappe.show_alert({
						message: __("Address checked for shipping"),
						indicator: "green",
					});
				});
		},
	});
	dialog.show();
}
