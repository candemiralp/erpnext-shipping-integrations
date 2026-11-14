// Copyright (c) 2026, Magnatlas and contributors
// For license information, please see license.txt

frappe.ui.form.on("Shipping Parcel", {
	refresh(frm) {
		// A view of the private label; only a print run records printing (story 07).
		if (frm.doc.label_file) {
			frm.add_custom_button(__("Open label"), () =>
				window.open(frm.doc.label_file, "_blank")
			);
		}
	},
});
