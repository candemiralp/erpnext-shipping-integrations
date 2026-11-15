"""Print runs (story 07): labels merged into one PDF for the thermal printer, with an audit trail of
what was printed, when and by whom. Pages are copied as they are; nothing is scaled (ADR-011).

Public API: `print_parcels` (other screens), `create_run`, `add_unprinted`, `build`, `mark_printed`,
`read_label`, `remove_voided` (story 08).
"""

from io import BytesIO

import frappe
from frappe import _
from frappe.query_builder import DocType
from frappe.utils import cint, escape_html, format_datetime, now_datetime
from pypdf import PdfReader, PdfWriter

from ..core.enums import LabelFormat
from .log import write_log

RUN = "Shipping Print Run"
OPEN = ("Draft", "Ready")  # a parcel can be in one open run only
INLINE_LIMIT = 20  # larger runs are built in a background job
SIZE_TOLERANCE_MM = 3
# Width × height in mm, portrait. A6 is what PostNL delivers (ADR-011), not 100 × 150.
LABEL_SIZES_MM = {LabelFormat.PDF_A6_PORTRAIT: (105, 148)}
_POINTS_PER_MM = 72 / 25.4


class LabelProblem(Exception):
	"""One parcel's label can't go into the merged PDF."""


def job_id(run: str) -> str:
	return f"si_print_run::{run}"


# --- Public API


def print_parcels(parcels: list[str], *, reprint: bool = False) -> dict:
	"""One merged PDF for `parcels`: the open run with exactly these parcels, else a new one, built
	now. Returns `{ok, run, file_url, message}`; a failed build is kept as a Failed run. `reprint`
	allows parcels that were printed before (story 08)."""
	parcels = list(dict.fromkeys(parcels))
	if not parcels:
		frappe.throw(_("Select at least one parcel to print."))
	run = _open_run_with(parcels)
	if not run:
		busy = in_open_runs(parcels)
		if busy:
			frappe.throw(
				_("Parcel {0} is already in print run {1}. Print or delete that run first.").format(
					*next(iter(busy.items()))
				)
			)
		run = create_run(parcels, reprint=reprint).name
	return build(run)


def create_run(parcels: list[str], *, include_return_labels: bool = True, reprint: bool = False):
	"""A Draft run for `parcels` (in this order, each outbound parcel followed by its return labels).
	`reprint` allows parcels that were printed before; the run marks them as reprints."""
	company = _company_of(parcels)
	return frappe.get_doc(
		{
			"doctype": RUN,
			"company": company,
			"include_return_labels": cint(include_return_labels),
			"reprint": cint(reprint),
			"parcels": [{"parcel": parcel} for parcel in _with_returns(parcels, include_return_labels)],
		}
	).insert()


def add_unprinted(run: str) -> int:
	"""Add every unprinted label of the run's company that is in no open run. Returns how many."""
	doc = frappe.get_doc(RUN, run)
	if doc.status != "Draft":
		frappe.throw(_("Parcels can only be added to a Draft print run."))
	before = len(doc.parcels)
	present = {item.parcel for item in doc.parcels}
	new = [parcel for parcel in unprinted_parcels(doc.company) if parcel not in present]
	candidates = _with_returns(new, doc.include_return_labels)
	busy = in_open_runs(candidates, exclude_run=doc.name)
	for parcel in candidates:
		if parcel not in present and parcel not in busy:
			doc.append("parcels", {"parcel": parcel})
			present.add(parcel)
	doc.save()
	return len(doc.parcels) - before


def request_build(run: str) -> dict:
	"""Build now, or in a background job when the run has more than `INLINE_LIMIT` labels."""
	count = frappe.db.count("Shipping Print Run Item", {"parent": run, "parenttype": RUN})
	if count <= INLINE_LIMIT:
		return build(run)
	frappe.enqueue(
		"shipping_integrations.shipping.services.print_runs.build",
		queue="default",
		job_id=job_id(run),
		deduplicate=True,
		enqueue_after_commit=True,
		run=run,
	)
	return {"ok": True, "queued": True, "run": run, "message": _("The PDF is built in the background.")}


def build(run: str) -> dict:
	"""Validate every label and merge them into the run's private PDF. A problem makes the run
	Failed with each parcel named; nothing is thrown, so that state is kept."""
	doc = frappe.get_doc(RUN, run)
	if doc.status == "Printed":
		frappe.throw(
			_("Print run {0} is already printed. To print again, create a run with Reprint ticked.").format(
				doc.name
			)
		)
	if not doc.parcels:
		frappe.throw(_("Add parcels to print run {0} first.").format(doc.name))

	names = [item.parcel for item in doc.parcels]
	formats = _label_formats(names)
	voided = set(
		frappe.get_all("Shipping Parcel", filters={"name": ("in", names), "voided": 1}, pluck="name")
	)
	writer = PdfWriter()
	problems = []
	for item in doc.parcels:
		try:
			if item.parcel in voided:
				raise LabelProblem(_("its label is voided"))
			reader = read_label(item.parcel)
			_check_size(reader, formats.get(item.parcel))
		except LabelProblem as exc:
			problems.append(
				_("Parcel {0} ({1}): {2}").format(item.parcel, item.tracking_number or "-", str(exc))
			)
			continue
		writer.append(reader, import_outline=False)  # pages copied as they are

	if problems:
		return _fail(doc, problems)

	buffer = BytesIO()
	writer.write(buffer)
	file_url = _replace_merged_file(doc, buffer.getvalue())
	doc.db_set({"status": "Ready", "label_count": len(doc.parcels), "merged_file": file_url}, notify=True)
	return {"ok": True, "run": doc.name, "file_url": file_url, "message": _("The PDF is ready.")}


def mark_printed(run: str) -> None:
	"""The user confirms the run came out of the printer: every parcel records when and by whom."""
	doc = frappe.get_doc(RUN, run)
	if doc.status != "Ready":
		frappe.throw(_("Only a Ready print run can be marked as printed."))
	when, user = now_datetime(), frappe.session.user
	for item in doc.parcels:
		count = cint(frappe.db.get_value("Shipping Parcel", item.parcel, "print_count"))
		frappe.db.set_value(
			"Shipping Parcel",
			item.parcel,
			{"printed_at": when, "printed_by": user, "print_count": count + 1},
		)
		if item.reprint:
			frappe.get_doc("Shipping Parcel", item.parcel).add_comment(
				"Comment",
				escape_html(
					_("Reprinted in print run {0} by {1} at {2}").format(
						doc.name, user, format_datetime(when)
					)
				),
			)
	doc.db_set({"status": "Printed", "printed_at": when, "printed_by": user}, notify=True)


def remove_voided(parcels: list[str]) -> None:
	"""Take voided `parcels` out of every open run. A Ready run goes back to Draft: its merged PDF
	still holds the voided labels."""
	for parcel, run in in_open_runs(parcels).items():
		doc = frappe.get_doc(RUN, run)
		frappe.db.delete("Shipping Print Run Item", {"parent": run, "parenttype": RUN, "parcel": parcel})
		doc.db_set("status", "Draft", notify=True)
		doc.add_comment(
			"Comment",
			escape_html(
				_(
					"Parcel {0} was removed: its label was voided. Build the PDF again before printing."
				).format(parcel)
			),
		)


def read_label(parcel: str) -> PdfReader:
	"""The parcel's stored label PDF; `LabelProblem` names what is wrong with it."""
	url = frappe.db.get_value("Shipping Parcel", parcel, "label_file")
	if not url:
		raise LabelProblem(_("it has no label file"))
	name = frappe.db.get_value(
		"File", {"file_url": url, "attached_to_doctype": "Shipping Parcel", "attached_to_name": parcel}
	) or frappe.db.get_value("File", {"file_url": url})
	if not name:
		raise LabelProblem(_("its label file {0} is missing").format(url))
	try:
		content = frappe.get_doc("File", name).get_content()  # Frappe validates the path
	except (OSError, frappe.ValidationError):
		raise LabelProblem(_("its label file {0} can't be read").format(url)) from None
	if isinstance(content, str):  # get_content decodes files that happen to be valid UTF-8
		content = content.encode()
	try:
		reader = PdfReader(BytesIO(content))
		pages = len(reader.pages)
	except Exception as exc:  # pypdf raises many types for a broken file; each becomes a named problem
		raise LabelProblem(_("its label is not a readable PDF ({0})").format(type(exc).__name__)) from None
	if not pages:
		raise LabelProblem(_("its label PDF has no pages"))
	return reader


# --- Queries


def unprinted_parcels(company: str) -> list[str]:
	"""Outbound parcels of `company` with a label, not voided and never printed, oldest first."""
	parcel, shipment, account = DocType("Shipping Parcel"), DocType("Shipment"), DocType("Carrier Account")
	return (
		frappe.qb.from_(parcel)
		.join(shipment)
		.on(shipment.name == parcel.shipment)
		.join(account)
		.on(account.name == shipment.si_carrier_account)
		.select(parcel.name)
		.where(
			(account.company == company)
			& (parcel.voided == 0)
			& (parcel.is_return == 0)
			& parcel.label_file.isnotnull()
			& (parcel.label_file != "")
			& parcel.printed_at.isnull()
		)
		.orderby(shipment.creation)
		.orderby(parcel.parcel_index)
		.run(pluck=True)
	)


def in_open_runs(parcels: list[str], *, exclude_run: str | None = None) -> dict[str, str]:
	"""`{parcel: run}` for the parcels that are in an open (Draft or Ready) run."""
	if not parcels:
		return {}
	item, run = DocType("Shipping Print Run Item"), DocType(RUN)
	query = (
		frappe.qb.from_(item)
		.join(run)
		.on(run.name == item.parent)
		.select(item.parcel, run.name)
		.where((item.parenttype == RUN) & item.parcel.isin(parcels) & run.status.isin(OPEN))
	)
	if exclude_run:
		query = query.where(run.name != exclude_run)
	return dict(query.run())


def parcel_companies(parcels: list[str]) -> dict[str, str]:
	"""`{parcel: company}`: the company of the parcel's Shipment's Carrier Account."""
	if not parcels:
		return {}
	parcel, shipment, account = DocType("Shipping Parcel"), DocType("Shipment"), DocType("Carrier Account")
	return dict(
		frappe.qb.from_(parcel)
		.join(shipment)
		.on(shipment.name == parcel.shipment)
		.join(account)
		.on(account.name == shipment.si_carrier_account)
		.select(parcel.name, account.company)
		.where(parcel.name.isin(parcels))
		.run()
	)


# --- Internals


def _open_run_with(parcels: list[str]) -> str | None:
	"""An open run whose parcels are exactly `parcels`, to print again without a new run."""
	runs = set(in_open_runs(parcels).values())
	for run in sorted(runs):
		items = frappe.get_all(
			"Shipping Print Run Item", filters={"parent": run, "parenttype": RUN}, pluck="parcel"
		)
		if set(items) == set(parcels):
			return run
	return None


def _company_of(parcels: list[str]) -> str:
	companies = set(parcel_companies(parcels).values())
	if len(companies) != 1:
		frappe.throw(_("A print run holds the parcels of one company; select parcels of one company."))
	return companies.pop()


def _with_returns(parcels: list[str], include: bool) -> list[str]:
	"""`parcels` in order, each Shipment's last parcel followed by the labels of its return Shipments
	(in-the-box returns, story 12) when `include` is set."""
	if not (include and parcels):
		return list(parcels)
	shipment_of = dict(
		frappe.get_all(
			"Shipping Parcel", filters={"name": ("in", parcels)}, fields=["name", "shipment"], as_list=True
		)
	)
	returns = frappe.get_all(
		"Shipment",
		filters={
			"si_return_against": ("in", list(set(shipment_of.values()))),
			"si_return_mode": "In the box",  # on-request returns go to the customer (story 13)
			"docstatus": 1,
		},
		fields=["name", "si_return_against"],
	)
	return_parcels: dict[str, list[str]] = {}
	for row in returns:
		return_parcels.setdefault(row.si_return_against, []).extend(
			frappe.get_all(
				"Shipping Parcel",
				filters={
					"shipment": row.name,
					"voided": 0,
					"label_file": ("is", "set"),
					"printed_at": ("is", "not set"),
				},
				order_by="parcel_index asc",
				pluck="name",
			)
		)

	ordered = []
	for position, parcel in enumerate(parcels):
		ordered.append(parcel)
		shipment = shipment_of.get(parcel)
		last_of_shipment = all(shipment_of.get(later) != shipment for later in parcels[position + 1 :])
		if last_of_shipment:
			ordered += [p for p in return_parcels.get(shipment, []) if p not in parcels]
	return list(dict.fromkeys(ordered))


def _label_formats(parcels: list[str]) -> dict[str, str]:
	parcel, shipment, account = DocType("Shipping Parcel"), DocType("Shipment"), DocType("Carrier Account")
	return dict(
		frappe.qb.from_(parcel)
		.join(shipment)
		.on(shipment.name == parcel.shipment)
		.join(account)
		.on(account.name == shipment.si_carrier_account)
		.select(parcel.name, account.label_format)
		.where(parcel.name.isin(parcels))
		.run()
	)


def _check_size(reader: PdfReader, label_format: str | None) -> None:
	try:
		expected = LABEL_SIZES_MM[LabelFormat(label_format)]
	except (KeyError, ValueError):
		raise LabelProblem(_("label format {0} has no known page size").format(label_format)) from None
	width, height = expected
	for number, page in enumerate(reader.pages, start=1):
		w, h = (float(page.cropbox.width) / _POINTS_PER_MM, float(page.cropbox.height) / _POINTS_PER_MM)
		if (page.rotation or 0) % 180 == 90:
			w, h = h, w
		if abs(w - width) > SIZE_TOLERANCE_MM or abs(h - height) > SIZE_TOLERANCE_MM:
			raise LabelProblem(
				_("page {0} is {1} × {2} mm; {3} needs {4} × {5} mm (±{6} mm)").format(
					number, round(w), round(h), label_format, width, height, SIZE_TOLERANCE_MM
				)
			)


def _replace_merged_file(doc, content: bytes) -> str:
	"""The run's private PDF; a rebuild replaces the previous one."""
	for name in frappe.get_all(
		"File",
		filters={
			"attached_to_doctype": RUN,
			"attached_to_name": doc.name,
			"attached_to_field": "merged_file",
		},
		pluck="name",
	):
		frappe.delete_doc("File", name, ignore_permissions=True)
	file = frappe.get_doc(
		{
			"doctype": "File",
			"file_name": f"{doc.name}.pdf",
			"attached_to_doctype": RUN,
			"attached_to_name": doc.name,
			"attached_to_field": "merged_file",
			"is_private": 1,
			"content": content,
		}
	).insert(ignore_permissions=True)
	return file.file_url


def _fail(doc, problems: list[str]) -> dict:
	message = _("Print run {0} failed; fix or remove these parcels and build again:").format(doc.name)
	doc.db_set({"status": "Failed"}, notify=True)
	doc.add_comment("Comment", escape_html("\n".join([message, *problems])).replace("\n", "<br>"))
	write_log(operation="print_run_build", error="\n".join(problems), reference=(RUN, doc.name))
	return {"ok": False, "run": doc.name, "message": "\n".join([message, *problems])}


# --- Desk actions (each checks permission on its target)


@frappe.whitelist()
def create_print_run(shipments: str | list) -> dict:
	"""Shipment list action: one Draft run with the selected Shipments' unprinted labels."""
	names = frappe.parse_json(shipments) if isinstance(shipments, str) else shipments
	frappe.has_permission(RUN, "create", throw=True)
	skipped, parcels, shipment_of = [], [], {}
	for name in names or []:
		if not frappe.has_permission("Shipment", "read", doc=name):
			skipped.append({"shipment": name, "reason": _("No permission")})
			continue
		found = frappe.get_all(
			"Shipping Parcel",
			filters={
				"shipment": name,
				"voided": 0,
				"label_file": ("is", "set"),
				"printed_at": ("is", "not set"),
			},
			order_by="parcel_index asc",
			pluck="name",
		)
		if not found:
			skipped.append({"shipment": name, "reason": _("No unprinted labels")})
		parcels += found
		shipment_of.update(dict.fromkeys(found, name))
	busy = in_open_runs(parcels)
	for parcel, run in busy.items():
		skipped.append(
			{
				"shipment": shipment_of[parcel],
				"reason": _("Parcel {0} is already in print run {1}").format(parcel, run),
			}
		)
	parcels = [parcel for parcel in parcels if parcel not in busy]
	if not parcels:
		frappe.throw(_("None of the selected Shipments has a label to print."))
	return {"run": create_run(parcels).name, "skipped": skipped}


@frappe.whitelist()
def add_unprinted_labels(run: str) -> int:
	frappe.has_permission(RUN, "write", doc=run, throw=True)
	return add_unprinted(run)


@frappe.whitelist()
def build_run(run: str) -> dict:
	frappe.has_permission(RUN, "write", doc=run, throw=True)
	return request_build(run)


@frappe.whitelist()
def mark_run_printed(run: str) -> None:
	frappe.has_permission(RUN, "write", doc=run, throw=True)
	mark_printed(run)
