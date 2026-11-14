// Copyright (c) 2026, Magnatlas and contributors
// For license information, please see license.txt

// The label flow's shared dialogs (story 06a): Ship with carrier, Print labels and Reprint (08).
// Used by the Delivery Note and Shipment forms and the "Delivery Notes to Ship" report.
frappe.provide("shipping_integrations");

shipping_integrations.DESK = "shipping_integrations.shipping.services.desk";
shipping_integrations.SERVICE_LEVELS = [
	"STANDARD",
	"SIGNATURE",
	"NO_NEIGHBOUR",
	"AGE_CHECK_18",
	"INSURED",
];

// Ask for account, service and boxes, then create, submit and label the Delivery Note's Shipment.
// `route: false` stays on the current page (the desk report) instead of opening the Shipment.
shipping_integrations.ship_dialog = function (delivery_note, { route = true, after } = {}) {
	const desk = shipping_integrations.DESK;
	return frappe.xcall(`${desk}.get_delivery_note_shipping`, { delivery_note }).then((info) => {
		if (!info.enabled) {
			frappe.msgprint(__("Shipping is disabled in Shipping Settings."));
			return;
		}
		if (!info.can_ship) {
			if (info.shipment) {
				frappe.set_route("Form", "Shipment", info.shipment);
			}
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Ship {0} with carrier", [delivery_note]),
			fields: [
				{
					fieldname: "account",
					fieldtype: "Link",
					options: "Carrier Account",
					label: __("Carrier Account"),
					reqd: 1,
					default: info.account,
					get_query: () => ({ filters: { enabled: 1 } }),
				},
				{
					fieldname: "service",
					fieldtype: "Select",
					label: __("Service Level"),
					options: shipping_integrations.SERVICE_LEVELS.join("\n"),
					default: info.service,
					reqd: 1,
				},
				{ fieldtype: "Column Break" },
				{
					fieldname: "boxes",
					fieldtype: "Int",
					label: __("Boxes"),
					default: 1,
					reqd: 1,
					onchange: () => {
						const boxes = dialog.get_value("boxes");
						if (info.weight_kg && boxes > 0) {
							dialog.set_value("weight", per_box(info.weight_kg, boxes));
						}
					},
				},
				{
					fieldname: "weight",
					fieldtype: "Float",
					label: __("Weight per Box (kg)"),
					default: info.weight_kg ? per_box(info.weight_kg, 1) : null,
					reqd: 1,
					description: info.weight_kg
						? __("The items weigh {0} kg in total.", [info.weight_kg])
						: __("The items have no weight in kg; enter it."),
				},
			],
			primary_action_label: __("Ship"),
			primary_action(values) {
				dialog.disable_primary_action();
				frappe
					.xcall(`${desk}.ship`, { delivery_note, ...values })
					.then((result) => {
						dialog.hide();
						shipping_integrations.show_ship_result(result, { route });
						after && after(result);
					})
					.finally(() => dialog.enable_primary_action());
			},
		});
		dialog.show();
	});
};

// Shipments whose label job was just queued, so the form keeps watching until the job has run
// (it may not have started when the form loads). Per page session, forgotten after 2 minutes.
const expected_labels = {};
shipping_integrations.expect_label = (shipment) => (expected_labels[shipment] = Date.now());
shipping_integrations.label_expected = (shipment) =>
	Date.now() - (expected_labels[shipment] || 0) < 120000;
shipping_integrations.label_done = (shipment) => delete expected_labels[shipment];

// ERPNext stores parcel weights with one decimal: round up, so a label never understates the weight.
function per_box(total_kg, boxes) {
	return Math.ceil((total_kg / boxes) * 10 - 1e-9) / 10;
}

shipping_integrations.show_ship_result = function (result, { route = true } = {}) {
	const show = () => {
		if (!result.submitted) {
			const problems = (result.problems || [])
				.map((problem) => `<li>${frappe.utils.escape_html(problem)}</li>`)
				.join("");
			frappe.msgprint({
				title: __("Shipment saved as draft"),
				indicator: "orange",
				message: `${frappe.utils.escape_html(result.message)}<ul>${problems}</ul>`,
			});
		} else if (!result.queued) {
			frappe.msgprint({
				title: __("No label requested"),
				indicator: "orange",
				message: frappe.utils.escape_html(result.message),
			});
		} else {
			frappe.show_alert({ message: result.message, indicator: "green" });
		}
	};
	if (result.queued) {
		shipping_integrations.expect_label(result.shipment);
	}
	if (route) {
		frappe.set_route("Form", "Shipment", result.shipment).then(show);
	} else {
		show();
	}
};

// Build one print run with the given labels, then offer Open PDF and Mark as printed.
shipping_integrations.print_labels = function (method, args, { after } = {}) {
	return frappe.xcall(method, args).then((result) => {
		const run = frappe.utils.get_form_link("Shipping Print Run", result.run, true);
		if (!result.ok) {
			frappe.msgprint({
				title: __("Labels can't be printed"),
				indicator: "red",
				message: `${frappe.utils
					.escape_html(result.message)
					.replace(/\n/g, "<br>")}<br><br>${run}`,
			});
			after && after(result);
			return;
		}
		const dialog = new frappe.ui.Dialog({
			title: __("Labels ready"),
			fields: [
				{
					fieldtype: "HTML",
					fieldname: "info",
					options: `<p>${__("{0} label(s) in print run {1}.", [
						result.labels || "",
						run,
					])}</p>
						<p class="text-muted">${__(
							"Open the PDF and print it at 100% scale (no fit to page). Then confirm that every label came out correctly."
						)}</p>`,
				},
			],
			secondary_action_label: __("Open PDF"),
			secondary_action: () => window.open(result.file_url, "_blank"),
			primary_action_label: __("Mark as printed"),
			primary_action: () =>
				frappe
					.xcall("shipping_integrations.shipping.services.print_runs.mark_run_printed", {
						run: result.run,
					})
					.then(() => {
						dialog.hide();
						frappe.show_alert({
							message: __("Marked as printed"),
							indicator: "green",
						});
						after && after(result);
					}),
		});
		dialog.show();
	});
};

// Open a parcel's stored label again and count it as a reprint (story 08). It never asks the carrier
// for a new label. The tab is opened right away, before the call, so popup blockers allow it.
shipping_integrations.reprint_label = function (parcel, { after } = {}) {
	const tab = window.open("", "_blank");
	return frappe
		.xcall("shipping_integrations.shipping.services.voiding.reprint", { parcel })
		.then((result) => {
			if (result.ok) {
				if (tab) {
					tab.location = result.file_url;
				} else {
					window.open(result.file_url, "_blank");
				}
			} else {
				tab && tab.close();
				frappe.msgprint({
					title: __("Label can't be reprinted"),
					indicator: "red",
					message: frappe.utils.escape_html(result.message),
				});
			}
			after && after(result);
		})
		.catch((error) => {
			tab && tab.close();
			throw error;
		});
};
