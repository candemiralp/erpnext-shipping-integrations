// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

// The shipping desk (story 06a): ship, open or print each Delivery Note, or many at once.
(() => {
	const STATUS_COLORS = {
		"Not shipped": "orange",
		"Shipment draft": "gray",
		"Awaiting label": "blue",
		"Label unknown": "orange",
		"Label failed": "red",
		"Labelled, not printed": "yellow",
		Printed: "green",
		"Label voided": "gray",
		"Not required": "gray",
	};
	const ACTIONS = {
		"Not shipped": ["ship", __("Ship")],
		"Labelled, not printed": ["print", __("Print")],
	};
	const escape = (value) => frappe.utils.escape_html(value == null ? "" : String(value));

	frappe.query_reports["Delivery Notes to Ship"] = {
		filters: [
			{
				fieldname: "company",
				label: __("Company"),
				fieldtype: "Link",
				options: "Company",
				default: frappe.defaults.get_user_default("Company"),
			},
			{
				fieldname: "from_date",
				label: __("From Date"),
				fieldtype: "Date",
				default: frappe.datetime.add_days(frappe.datetime.get_today(), -30),
			},
			{
				fieldname: "to_date",
				label: __("To Date"),
				fieldtype: "Date",
				default: frappe.datetime.get_today(),
			},
			{
				fieldname: "customer",
				label: __("Customer"),
				fieldtype: "Link",
				options: "Customer",
			},
			{
				fieldname: "status",
				label: __("Status"),
				fieldtype: "Select",
				options: ["To do", "All", ...Object.keys(STATUS_COLORS)].join("\n"),
				default: "To do",
			},
		],

		get_datatable_options(options) {
			return Object.assign(options, { checkboxColumn: true });
		},

		// Called after every render, refreshes included. The datatable keeps ticks by row index across a
		// refresh, so once a row drops out (e.g. Printed under "To do") another note would show as ticked
		// and a bulk action would act on it. A fresh list always starts with nothing ticked.
		after_datatable_render(datatable) {
			datatable.rowmanager.checkAll(false);
		},

		formatter(value, row, column, data, default_formatter) {
			value = default_formatter(value, row, column, data);
			if (!data) {
				return value;
			}
			if (column.fieldname === "status") {
				return `<span class="indicator-pill ${
					STATUS_COLORS[data.status] || "gray"
				}">${escape(__(data.status))}</span>`;
			}
			if (column.fieldname === "tracking_number" && data.tracking_url) {
				return `<a href="${escape(
					data.tracking_url
				)}" target="_blank" rel="noopener">${escape(data.tracking_number)}</a>`;
			}
			if (column.fieldname === "action") {
				const [action, label] =
					ACTIONS[data.status] || (data.shipment ? ["open", __("Open")] : []);
				if (!action) {
					return "";
				}
				return `<button class="btn btn-xs btn-default si-desk-action" data-si-action="${action}"
					data-delivery-note="${escape(data.delivery_note)}" data-shipment="${escape(
					data.shipment
				)}">${escape(label)}</button>`;
			}
			return value;
		},

		onload(report) {
			const desk = shipping_integrations.DESK;
			const refresh = () => report.refresh();
			const refresh_soon = () => {
				refresh();
				setTimeout(refresh, 5000); // the label job runs in the background
			};
			const selected = () => {
				const rows = report.datatable.rowmanager
					.getCheckedRows()
					.map((index) => report.data[Number(index)])
					.filter(Boolean);
				if (!rows.length) {
					frappe.msgprint(__("Select Delivery Notes first."));
				}
				return rows.map((row) => row.delivery_note);
			};

			report.page.add_inner_button(__("Ship selected"), () => {
				const delivery_notes = selected();
				if (!delivery_notes.length) {
					return;
				}
				frappe.xcall(`${desk}.ship_bulk`, { delivery_notes }).then((results) => {
					show_bulk_results(__("Ship selected"), results);
					refresh_soon();
				});
			});
			report.page.add_inner_button(__("Print selected"), () => {
				const delivery_notes = selected();
				if (delivery_notes.length) {
					shipping_integrations.print_labels(
						`${desk}.print_delivery_notes`,
						{ delivery_notes },
						{ after: refresh }
					);
				}
			});
			report.page.add_inner_button(__("No shipment needed"), () => {
				const delivery_notes = selected();
				if (!delivery_notes.length) {
					return;
				}
				frappe
					.xcall(`${desk}.mark_no_shipment_needed`, { delivery_notes, value: 1 })
					.then((results) => {
						show_bulk_results(__("No shipment needed"), results);
						refresh();
					});
			});

			$(report.page.wrapper)
				.off("click.si-desk")
				.on("click.si-desk", ".si-desk-action", (event) => {
					// Not `data-action`: Frappe pages reserve that attribute for their own actions.
					const {
						siAction: action,
						deliveryNote,
						shipment,
					} = event.currentTarget.dataset;
					if (action === "ship") {
						shipping_integrations.ship_dialog(deliveryNote, {
							route: false,
							after: refresh_soon,
						});
					} else if (action === "print") {
						shipping_integrations.print_labels(
							`${desk}.print_delivery_notes`,
							{ delivery_notes: [deliveryNote] },
							{ after: refresh }
						);
					} else if (shipment) {
						frappe.set_route("Form", "Shipment", shipment);
					}
				});
		},
	};

	function show_bulk_results(title, results) {
		const failed = results.filter((result) => !result.ok);
		const done = results.length - failed.length;
		if (!failed.length) {
			frappe.show_alert({ message: __("{0} done", [done]), indicator: "green" });
			return;
		}
		const lines = failed.map(
			(result) =>
				`<li>${escape(result.delivery_note)}: ${escape(result.message)}${
					result.problems && result.problems.length
						? `<ul>${result.problems
								.map((p) => `<li>${escape(p)}</li>`)
								.join("")}</ul>`
						: ""
				}</li>`
		);
		frappe.msgprint({
			title,
			indicator: "orange",
			message: `${__("{0} done, {1} not:", [done, failed.length])}<ul>${lines.join(
				""
			)}</ul>`,
		});
	}
})();
