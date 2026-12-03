// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

// Ship with carrier (story 06a): a submitted Delivery Note becomes a labelled Shipment in one step.
frappe.ui.form.on("Delivery Note", {
	refresh(frm) {
		if (frm.doc.docstatus !== 1 || frm.doc.is_return || !frappe.model.can_read("Shipment")) {
			return;
		}
		const name = frm.doc.name;
		const desk = shipping_integrations.DESK;
		const is_current = shipping_integrations.refresh_guard(frm);
		frappe
			.xcall(`${desk}.get_delivery_note_shipping`, { delivery_note: name })
			.then((info) => {
				if (frm.doc.name !== name || !is_current()) {
					return;
				}
				const group = __("Shipping");
				const mark = (value) =>
					frappe
						.xcall(`${desk}.mark_no_shipment_needed`, {
							delivery_notes: [name],
							value,
						})
						.then(([result]) => {
							if (!result.ok) {
								frappe.msgprint(frappe.utils.escape_html(result.message));
							}
							frm.reload_doc();
						});

				// The intro shows on every tab; the form dashboard only on Connections (v15).
				const reason = info.label_error ? `: ${info.label_error}` : "";
				frm.set_intro(
					frappe.utils.escape_html(__("Shipping: {0}", [__(info.status)]) + reason),
					indicator(info.status)
				);
				if (info.shipment) {
					frm.add_custom_button(__("View Shipment"), () =>
						frappe.set_route("Form", "Shipment", info.shipment)
					);
				} else if (info.can_ship && frappe.model.can_create("Shipment")) {
					frm.add_custom_button(__("Ship with carrier"), () =>
						shipping_integrations.ship_dialog(name)
					).addClass("btn-primary");
					frm.add_custom_button(__("No shipment needed"), () => mark(1), group);
				} else if (info.status === "Not required") {
					frm.add_custom_button(__("Shipment needed after all"), () => mark(0), group);
				}
			});
	},
});

function indicator(status) {
	return (
		{
			"Not shipped": "orange",
			"Shipment draft": "gray",
			"Awaiting label": "blue",
			"Label unknown": "orange",
			"Label failed": "red",
			"Labelled, not printed": "yellow",
			Printed: "green",
			"Not required": "gray",
		}[status] || "gray"
	);
}
