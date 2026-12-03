// Copyright (c) 2026, Can Demiralp and contributors
// For license information, please see license.txt

frappe.ui.form.on("Shipping Settings", {
	refresh(frm) {
		render_health(frm);
	},
});

// Health (story 14): per Carrier Account, when the carrier last answered a poll, sent a webhook
// and gave us a label. Read-only.
function render_health(frm) {
	const wrapper = frm.get_field("health").$wrapper;
	wrapper.html(`<p class="text-muted">${__("Loading...")}</p>`);
	frappe
		.xcall("shipping_integrations.shipping.services.monitoring.get_health")
		.then((rows) => {
			if (!rows.length) {
				wrapper.html(`<p class="text-muted">${__("No Carrier Accounts yet.")}</p>`);
				return;
			}
			const header = [
				__("Carrier Account"),
				__("Last successful poll"),
				__("Last webhook"),
				__("Last label created"),
			]
				.map((label) => `<th>${label}</th>`)
				.join("");
			wrapper.html(`<table class="table table-bordered table-sm">
				<thead><tr>${header}</tr></thead>
				<tbody>${rows.map(health_row).join("")}</tbody>
			</table>`);
		})
		.catch(() => wrapper.html(""));
}

function health_row(row) {
	const esc = frappe.utils.escape_html;
	const url = `/app/carrier-account/${encodeURIComponent(row.account)}`;
	const about = [row.carrier, row.environment, row.enabled ? "" : __("disabled")]
		.filter(Boolean)
		.map(esc)
		.join(" · ");
	const webhook = row.webhooks ? when(row.last_webhook_at) : __("Not available");
	return `<tr>
		<td><a href="${url}">${esc(row.account)}</a><div class="text-muted small">${about}</div></td>
		<td>${when(row.last_poll_at)}</td>
		<td>${webhook}</td>
		<td>${when(row.last_label_at)}</td>
	</tr>`;
}

function when(value) {
	if (!value) return __("Never");
	return `${frappe.datetime.str_to_user(value)} (${frappe.datetime.comment_when(value)})`;
}
