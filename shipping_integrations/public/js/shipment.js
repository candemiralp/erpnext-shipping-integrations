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
		show_label_status(frm);
		watch_label_job(frm);
		if (frm.doc.docstatus === 1) {
			show_labels(frm);
		}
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
			frm.dashboard.add_section(labels_html(parcels), __("Labels"));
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
		const label = p.label_file
			? `<a href="${escape(p.label_file)}" target="_blank" style="${LINK}">${__(
					"Open label"
			  )}</a>`
			: `<span class="text-muted">${__("No label")}</span>`;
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
