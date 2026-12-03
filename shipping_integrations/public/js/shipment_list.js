// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

// Extends ERPNext's Shipment list settings (loaded before this file) with a bulk action.
(() => {
	const settings = (frappe.listview_settings["Shipment"] =
		frappe.listview_settings["Shipment"] || {});
	const base_onload = settings.onload;

	settings.onload = function (listview) {
		if (base_onload) {
			base_onload.call(this, listview);
		}
		if (!frappe.model.can_write("Shipment")) {
			return;
		}
		listview.page.add_actions_menu_item(__("Create labels"), () => {
			const shipments = listview.get_checked_items(true);
			if (!shipments.length) {
				return;
			}
			frappe
				.xcall("shipping_integrations.shipping.services.labels.create_labels_bulk", {
					shipments,
				})
				.then(({ queued, skipped }) => {
					const lines = skipped.map(
						({ shipment, reason }) =>
							`<li>${frappe.utils.escape_html(shipment)}: ${frappe.utils.escape_html(
								reason
							)}</li>`
					);
					frappe.msgprint({
						title: __("Create labels"),
						indicator: skipped.length ? "orange" : "green",
						message:
							__("{0} label requests queued, {1} skipped.", [
								queued.length,
								skipped.length,
							]) + (lines.length ? `<ul>${lines.join("")}</ul>` : ""),
					});
					listview.refresh();
				});
		});
		if (!frappe.model.can_create("Shipping Print Run")) {
			return;
		}
		listview.page.add_actions_menu_item(__("Create print run"), () => {
			const shipments = listview.get_checked_items(true);
			if (!shipments.length) {
				return;
			}
			frappe
				.xcall("shipping_integrations.shipping.services.print_runs.create_print_run", {
					shipments,
				})
				.then(({ run, skipped }) => {
					if (skipped.length) {
						const lines = skipped.map(
							({ shipment, reason }) =>
								`<li>${frappe.utils.escape_html(
									shipment
								)}: ${frappe.utils.escape_html(reason)}</li>`
						);
						frappe.msgprint({
							title: __("Create print run"),
							indicator: "orange",
							message: __("Skipped:") + `<ul>${lines.join("")}</ul>`,
						});
					}
					frappe.set_route("Form", "Shipping Print Run", run);
				});
		});
	};
})();
