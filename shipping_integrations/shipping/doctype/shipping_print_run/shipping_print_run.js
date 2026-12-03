// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

const PRINT_RUNS = "shipping_integrations.shipping.services.print_runs";

frappe.ui.form.on("Shipping Print Run", {
	onload(frm) {
		if (frm.is_new() && !frm.doc.company) {
			frm.set_value("company", frappe.defaults.get_user_default("Company"));
		}
	},

	refresh(frm) {
		const status = frm.doc.status;
		frm.set_df_property("parcels", "read_only", status === "Draft" ? 0 : 1);
		if (frm.is_new()) {
			return;
		}
		if (status === "Ready" && frm.doc.merged_file) {
			frm.add_custom_button(__("Open / Print"), () =>
				window.open(frm.doc.merged_file, "_blank")
			).addClass("btn-primary");
		}
		if (!frm.has_perm("write")) {
			return;
		}
		const call = (method) => frappe.xcall(`${PRINT_RUNS}.${method}`, { run: frm.doc.name });

		if (status === "Draft") {
			frm.add_custom_button(__("Add all unprinted labels"), () =>
				save_first(frm)
					.then(() => call("add_unprinted_labels"))
					.then((count) => {
						frappe.show_alert({
							message: __("{0} labels added", [count]),
							indicator: count ? "green" : "orange",
						});
						frm.reload_doc();
					})
			);
		}
		if (status !== "Printed") {
			frm.add_custom_button(status === "Draft" ? __("Build PDF") : __("Rebuild PDF"), () =>
				save_first(frm)
					.then(() => call("build_run"))
					.then((result) => show_build_result(frm, result))
			);
		}
		if (status === "Ready") {
			frm.add_custom_button(__("Mark as printed"), () =>
				frappe.confirm(
					__("Did every label of this run come out of the printer correctly?"),
					() => call("mark_run_printed").then(() => frm.reload_doc())
				)
			);
		}
	},
});

function save_first(frm) {
	return frm.is_dirty() ? frm.save() : Promise.resolve();
}

function show_build_result(frm, result) {
	if (result.ok) {
		frappe.show_alert({
			message: result.message,
			indicator: result.queued ? "blue" : "green",
		});
	} else {
		frappe.msgprint({
			title: __("Print run failed"),
			indicator: "red",
			message: frappe.utils.escape_html(result.message).replace(/\n/g, "<br>"),
		});
	}
	frm.reload_doc();
}
