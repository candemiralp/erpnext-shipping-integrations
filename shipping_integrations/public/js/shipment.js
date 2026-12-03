// Copyright (c) 2026, Can Demiralp and contributors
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
		show_label_status(frm);
		watch_label_job(frm);
		if (frm.doc.docstatus === 1) {
			show_labels(frm);
			add_tracking(frm);
		}
		if (frm.doc.docstatus !== 1 || !frm.has_perm("write")) {
			return;
		}
		const status = frm.doc.si_label_status || "NOT_REQUESTED";
		const is_current = shipping_integrations.refresh_guard(frm);
		add_void_buttons(frm, status);
		add_return_buttons(frm, status, is_current);
		add_return_email_buttons(frm, status, is_current);
		const call = (method, args = {}) =>
			frappe
				.xcall(`shipping_integrations.shipping.services.labels.${method}`, {
					shipment: frm.doc.name,
					...args,
				})
				.then(() => {
					if (method === "create_label" || method === "resolve") {
						shipping_integrations.expect_label(frm.doc.name);
					}
					frm.reload_doc();
				});

		if (
			["NOT_REQUESTED", "FAILED"].includes(status) &&
			!shipping_integrations.label_expected(frm.doc.name)
		) {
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

// --- Tracking (story 09)

function add_tracking(frm) {
	if (!frm.doc.si_status) {
		return; // no parcel has a status yet
	}
	shipping_integrations.show_tracking(frm, "si_tracking_timeline", { shipment: frm.doc.name });
	const shipping_role =
		frappe.user.has_role("Shipping User") || frappe.user.has_role("Shipping Manager");
	if (frm.doc.si_label_status === "LABELLED" && shipping_role) {
		frm.add_custom_button(__("Refresh tracking"), () =>
			shipping_integrations.refresh_tracking(
				{ shipment: frm.doc.name },
				{ after: () => frm.reload_doc() }
			)
		);
	}
}

// --- Returns (story 12)

const RETURNS = "shipping_integrations.shipping.services.returns";

function add_return_buttons(frm, status, is_current) {
	const shipping_role =
		frappe.user.has_role("Shipping User") || frappe.user.has_role("Shipping Manager");
	if (status !== "LABELLED" || frm.doc.si_is_return || !shipping_role) {
		return;
	}
	const group = __("Return");
	frm.add_custom_button(__("Create return"), () => return_dialog(frm), group);
	frappe.xcall(`${RETURNS}.get_return_state`, { shipment: frm.doc.name }).then((state) => {
		if (!state.retry || !is_current()) {
			return;
		}
		frm.add_custom_button(
			__("Retry return label"),
			() =>
				frappe
					.xcall(`${RETURNS}.retry_return_label`, { shipment: frm.doc.name })
					.then((name) => {
						frappe.show_alert({
							message: __("Return {0}: label requested", [name]),
							indicator: "green",
						});
						frm.reload_doc();
					}),
			group
		);
	});
}

function return_dialog(frm) {
	const first = (frm.doc.shipment_parcel || [])[0] || {};
	const dialog = new frappe.ui.Dialog({
		title: __("Create return"),
		fields: [
			{
				fieldname: "weight",
				fieldtype: "Float",
				label: __("Weight (kg)"),
				default: first.weight,
				reqd: 1,
			},
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason") },
		],
		primary_action_label: __("Create return"),
		primary_action({ weight, reason }) {
			dialog.hide();
			const parcels = [
				{
					weight,
					length: first.length,
					width: first.width,
					height: first.height,
					count: 1,
				},
			];
			frappe
				.xcall(`${RETURNS}.create_return_from_desk`, {
					shipment: frm.doc.name,
					parcels,
					reason,
				})
				.then((result) => {
					if (result.ok) {
						frappe.set_route("Form", "Shipment", result.shipment);
					} else {
						register_return_dialog(frm, result.message, parcels, reason);
					}
				});
		},
	});
	dialog.show();
}

function register_return_dialog(frm, message, parcels, reason) {
	const dialog = new frappe.ui.Dialog({
		title: __("Register the customer's return"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${frappe.utils.escape_html(message)}</p>`,
			},
			{
				fieldname: "carrier_code",
				fieldtype: "Data",
				label: __("Carrier"),
				description: __("Carrier code, e.g. postnl or dhl"),
				reqd: 1,
			},
			{
				fieldname: "tracking_number",
				fieldtype: "Data",
				label: __("Tracking Number"),
				reqd: 1,
			},
		],
		primary_action_label: __("Register"),
		primary_action({ carrier_code, tracking_number }) {
			dialog.hide();
			frappe
				.xcall(`${RETURNS}.register_customer_return_from_desk`, {
					shipment: frm.doc.name,
					carrier_code,
					tracking_numbers: [tracking_number],
					parcels,
					reason,
				})
				.then((name) => frappe.set_route("Form", "Shipment", name));
		},
	});
	dialog.show();
}

// --- Return label email (story 13)

const RETURN_DELIVERY = "shipping_integrations.shipping.services.return_delivery";

function add_return_email_buttons(frm, status, is_current) {
	const shipping_role =
		frappe.user.has_role("Shipping User") || frappe.user.has_role("Shipping Manager");
	if (status !== "LABELLED" || !frm.doc.si_is_return || !shipping_role) {
		return;
	}
	frappe
		.xcall(`${RETURN_DELIVERY}.get_return_email_state`, { shipment: frm.doc.name })
		.then((state) => {
			if (!is_current()) {
				return;
			}
			if (state.problem) {
				frm.dashboard.add_comment(frappe.utils.escape_html(state.problem), "yellow", true);
				return;
			}
			const group = __("Return");
			if (state.sent_at) {
				frm.add_custom_button(
					__("Resend return label"),
					() => return_email_dialog(frm, state, true),
					group
				);
			} else {
				const label =
					state.mode === "In the box" ? __("Send return label") : __("Retry email");
				frm.add_custom_button(label, () => return_email_dialog(frm, state, false), group);
			}
		});
}

function return_email_dialog(frm, state, resend) {
	const fields = [
		{
			fieldname: "to",
			fieldtype: "Data",
			options: "Email",
			label: __("To"),
			default: state.recipient,
			reqd: 1,
		},
	];
	if (resend) {
		fields.unshift({
			fieldtype: "HTML",
			options: `<p>${frappe.utils.escape_html(
				__("The return label was sent to {0} on {1}. Send it again?", [
					state.sent_to,
					frappe.datetime.str_to_user(state.sent_at),
				])
			)}</p>`,
		});
	}
	const dialog = new frappe.ui.Dialog({
		title: resend ? __("Resend return label") : __("Send return label"),
		fields,
		primary_action_label: resend ? __("Send again") : __("Send"),
		primary_action({ to }) {
			dialog.hide();
			frappe
				.xcall(`${RETURN_DELIVERY}.send_return_label_from_desk`, {
					shipment: frm.doc.name,
					to,
					resend: resend ? 1 : 0,
				})
				.then((result) => {
					if (result.ok) {
						frappe.show_alert({
							message: __("Return label sent to {0}", [result.recipient]),
							indicator: "green",
						});
					} else {
						frappe.msgprint({
							title: __("Email not sent"),
							message: frappe.utils.escape_html(result.message),
							indicator: "red",
						});
					}
					frm.reload_doc();
				});
		},
	});
	dialog.show();
}

// --- Void and duplicate (story 08)

const VOIDING = "shipping_integrations.shipping.services.voiding";

function add_void_buttons(frm, status) {
	const shipping_role =
		frappe.user.has_role("Shipping User") || frappe.user.has_role("Shipping Manager");
	if (status === "LABELLED" && shipping_role) {
		frm.add_custom_button(__("Void labels"), () => void_dialog(frm), __("Label"));
	}
	if (status === "VOIDED" && frappe.model.can_create("Shipment")) {
		frm.add_custom_button(__("Duplicate for new label"), () =>
			frappe.confirm(
				__(
					"This cancels {0} and creates a draft copy with the same Delivery Notes, addresses and parcels. The copy gets new tracking numbers. Continue?",
					[frm.doc.name]
				),
				() =>
					frappe
						.xcall(`${VOIDING}.duplicate`, { shipment: frm.doc.name })
						.then((name) => frappe.set_route("Form", "Shipment", name))
			)
		).addClass("btn-primary");
	}
}

function void_dialog(frm) {
	const dialog = new frappe.ui.Dialog({
		title: __("Void labels"),
		fields: [
			{
				fieldtype: "HTML",
				options: `<p>${__(
					"Only for labels that won't be used. A parcel the carrier has already scanned can't be voided; create a return instead."
				)}</p>`,
			},
			{ fieldname: "reason", fieldtype: "Small Text", label: __("Reason"), reqd: 1 },
		],
		primary_action_label: __("Void labels"),
		primary_action({ reason }) {
			dialog.hide();
			frappe.xcall(`${VOIDING}.void`, { shipment: frm.doc.name, reason }).then((result) => {
				if (result.failed.length) {
					const lines = result.failed.map(
						(row) =>
							`${frappe.utils.escape_html(
								row.tracking_number || row.parcel
							)}: ${frappe.utils.escape_html(row.error)}`
					);
					frappe.msgprint({
						title: __("Some labels were not voided"),
						indicator: "orange",
						message: `${__("Press Void labels again to retry these:")}<br>${lines.join(
							"<br>"
						)}`,
					});
				} else if (result.local.length) {
					frappe.msgprint({
						title: __("Labels voided"),
						indicator: "orange",
						message: __(
							"The carrier can't void labels, so they were voided here only. Destroy the printed labels: {0}",
							[frappe.utils.escape_html(result.local.join(", "))]
						),
					});
				} else {
					frappe.show_alert({ message: __("Labels voided"), indicator: "green" });
				}
				frm.reload_doc();
			});
		},
	});
	dialog.show();
}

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

// --- Labels on the Shipment (story 06a)

const LABEL_STATUS = {
	REQUESTED: ["blue", __("Creating label…")],
	FAILED: ["red", __("Label failed")],
	UNKNOWN: ["orange", __("It is not known yet whether the carrier created the label")],
	VOIDED: ["red", __("Labels voided. Use Duplicate for new label to ship again")],
};

function show_label_status(frm) {
	// Just requested, but the job hasn't started: show it as running already.
	const status =
		frm.doc.si_label_status === "NOT_REQUESTED" &&
		shipping_integrations.label_expected(frm.doc.name)
			? "REQUESTED"
			: frm.doc.si_label_status;
	const [color, title] = LABEL_STATUS[status] || [];
	if (!color || frm.doc.docstatus !== 1) {
		frm.set_intro("");
		return;
	}
	const reason = frm.doc.si_label_error ? `: ${frm.doc.si_label_error}` : "";
	frm.set_intro(frappe.utils.escape_html(title + reason), color);
}

// Realtime `doc_update` reloads the form when the label job changes the Shipment, but only with a
// working socket connection. This poll does it regardless: while REQUESTED, and right after a label
// was requested but the job hasn't started (every 3 s, at most 2 minutes). It compares `modified`,
// so a quick FAILED → REQUESTED → FAILED retry isn't missed.
function watch_label_job(frm) {
	clearInterval(frm.__si_label_watch);
	const name = frm.doc.name;
	const expected = shipping_integrations.label_expected(name);
	if (frm.doc.si_label_status !== "REQUESTED" && !expected) {
		return;
	}
	if (["LABELLED", "UNKNOWN"].includes(frm.doc.si_label_status)) {
		shipping_integrations.label_done(name);
		return;
	}
	const modified = frm.doc.modified;
	let tries = 0;
	frm.__si_label_watch = setInterval(() => {
		const [view, doctype, docname] = frappe.get_route();
		if (++tries > 40 || view !== "Form" || doctype !== "Shipment" || docname !== name) {
			clearInterval(frm.__si_label_watch);
			shipping_integrations.label_done(name);
			return;
		}
		frappe.db
			.get_value("Shipment", name, ["si_label_status", "modified"])
			.then(({ message }) => {
				if (!message || message.modified === modified) {
					return;
				}
				clearInterval(frm.__si_label_watch);
				if (message.si_label_status !== "REQUESTED") {
					shipping_integrations.label_done(name);
				}
				frm.reload_doc();
			});
	}, 3000);
}

function show_labels(frm) {
	const name = frm.doc.name;
	frappe
		.xcall(`${shipping_integrations.DESK}.get_shipment_labels`, { shipment: name })
		.then((parcels) => {
			if (!parcels.length || frm.doc.name !== name) {
				return;
			}
			const section = frm.dashboard.add_section(labels_html(parcels), __("Labels"));
			section.on("click", "[data-si-reprint]", (event) => {
				event.preventDefault();
				shipping_integrations.reprint_label(event.currentTarget.dataset.siReprint, {
					after: () => frm.reload_doc(),
				});
			});
			const printable = parcels.filter((p) => p.label_file && !p.voided && !p.printed_at);
			if (printable.length && frappe.model.can_create("Shipping Print Run")) {
				frm.add_custom_button(
					printable.length === parcels.length
						? __("Print labels")
						: __("Print unprinted labels"),
					() =>
						shipping_integrations.print_labels(
							`${shipping_integrations.DESK}.print_shipment_labels`,
							{ shipments: [name] },
							{ after: () => frm.reload_doc() }
						)
				).addClass("btn-primary");
			}
		});
}

const LINK = "text-decoration: underline"; // the desk theme draws table links like plain text

function labels_html(parcels) {
	const escape = frappe.utils.escape_html;
	const rows = parcels.map((p) => {
		const tracking = p.tracking_url
			? `<a href="${escape(
					p.tracking_url
			  )}" target="_blank" rel="noopener" style="${LINK}">${escape(
					p.tracking_number || ""
			  )}</a>`
			: escape(p.tracking_number || "");
		let label = p.label_file
			? `<a href="${escape(p.label_file)}" target="_blank" style="${LINK}">${__(
					"Open label"
			  )}</a>`
			: `<span class="text-muted">${__("No label")}</span>`;
		if (p.label_file && !p.voided && p.printed_at) {
			label += ` · <a href="#" data-si-reprint="${escape(p.name)}" style="${LINK}">${__(
				"Reprint"
			)}</a>`;
		}
		const printed = p.voided
			? `<span class="indicator-pill red">${__("Voided")}</span>`
			: p.printed_at
			? escape(
					__("Printed {0} by {1}", [
						frappe.datetime.str_to_user(p.printed_at),
						p.printed_by_name || p.printed_by,
					])
			  )
			: `<span class="indicator-pill orange">${__("Not printed")}</span>`;
		return `<tr>
			<td>${escape(String(p.parcel_index))}</td>
			<td>${tracking}</td>
			<td>${escape(p.status || "")}</td>
			<td>${printed}</td>
			<td>${label}</td>
			<td><a href="/app/shipping-parcel/${encodeURIComponent(p.name)}" style="${LINK}">${escape(
			p.name
		)}</a></td>
		</tr>`;
	});
	return `<table class="table table-sm" style="margin: 0">
		<thead><tr>
			<th>#</th><th>${__("Tracking Number")}</th><th>${__("Status")}</th>
			<th>${__("Printed")}</th><th>${__("Label")}</th><th>${__("Parcel")}</th>
		</tr></thead>
		<tbody>${rows.join("")}</tbody>
	</table>`;
}
