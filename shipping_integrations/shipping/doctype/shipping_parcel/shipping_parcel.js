// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

frappe.ui.form.on("Shipping Parcel", {
	refresh(frm) {
		// A view of the private label; only a print run records printing (story 07).
		if (frm.doc.label_file) {
			frm.add_custom_button(__("Open label"), () =>
				window.open(frm.doc.label_file, "_blank")
			);
		}
		// The stored label again, counted as a reprint; never a new barcode (story 08).
		if (frm.doc.label_file && !frm.doc.voided) {
			frm.add_custom_button(__("Reprint label"), () =>
				shipping_integrations.reprint_label(frm.doc.name, {
					after: () => frm.reload_doc(),
				})
			);
		}
		// Tracking (story 09): the events, and a refresh at most every 5 minutes.
		if (frm.doc.tracking_number) {
			shipping_integrations.show_tracking(frm, "tracking_timeline", {
				parcel: frm.doc.name,
			});
		}
		const final = ["DELIVERED", "RETURNED_TO_SENDER", "CANCELLED"].includes(frm.doc.status);
		if (frm.doc.tracking_number && !frm.doc.voided && !final) {
			frm.add_custom_button(__("Refresh tracking"), () =>
				shipping_integrations.refresh_tracking(
					{ parcel: frm.doc.name },
					{ after: () => frm.reload_doc() }
				)
			);
		}
	},
});
