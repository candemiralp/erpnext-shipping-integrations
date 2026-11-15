"""Print runs (story 07) on the test site: merging, size checks, failures, audit and permissions."""

from io import BytesIO
from unittest.mock import patch

import frappe
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject, NumberObject

from shipping_integrations.shipping.services import labels, print_runs
from shipping_integrations.shipping.tests.test_requests import RequestTestCase
from shipping_integrations.shipping.tests.utils import (
	OTHER_COMPANY,
	company_address,
	ensure_company,
	make_account,
	make_user,
)

RUN = "Shipping Print Run"
SHIPPING_USER = "si-print-user@example.com"
OTHER_USER = "si-print-user-2@example.com"
SHIPPING_MANAGER = "si-print-manager@example.com"
A6 = (297.64, 419.53)  # points: the measured PostNL label (ADR-011)


def pdf(
	width: float = A6[0], height: float = A6[1], *, pages: int = 1, rotate: int = 0, title: str = ""
) -> bytes:
	"""A label PDF. `title` makes the bytes unique: Frappe stores identical content only once."""
	writer = PdfWriter()
	writer.add_metadata({"/Title": title or frappe.generate_hash()})
	for _page in range(pages):
		page = writer.add_blank_page(width=width, height=height)
		if rotate:
			page[NameObject("/Rotate")] = NumberObject(rotate)
	buffer = BytesIO()
	writer.write(buffer)
	return buffer.getvalue()


class PrintRunTestCase(RequestTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(SHIPPING_USER, "Shipping User")
		make_user(OTHER_USER, "Shipping User")
		make_user(SHIPPING_MANAGER, "Shipping Manager")

	def setUp(self):
		frappe.db.savepoint("si_print_test")
		self.addCleanup(frappe.db.rollback, save_point="si_print_test")
		super().setUp()
		self.addCleanup(frappe.set_user, "Administrator")
		frappe.db.delete("Shipping Print Run")
		frappe.db.delete("Shipping Parcel")
		self.counter = 0

	def shipment(self, **overrides):
		doc = super().shipment(**overrides)
		doc.name = None
		return doc.insert(ignore_permissions=True).name

	def parcel(self, shipment=None, content=None, **values) -> str:
		"""A Shipping Parcel with a private label file (`content=False`: without a label)."""
		self.counter += 1
		doc = frappe.get_doc(
			{
				"doctype": "Shipping Parcel",
				"shipment": shipment or self.shipment(),
				"parcel_index": values.pop("parcel_index", 1),
				"weight_kg": 1.5,
				"carrier": "fake",
				"tracking_number": f"3SPRT{self.counter:05d}",
				**values,
			}
		).insert(ignore_permissions=True)
		if content is not False:
			doc.db_set("label_file", labels._attach_label(doc, content or pdf()))
		return doc.name

	def new_run(self, parcels, **kwargs):
		return print_runs.create_run(parcels, **kwargs)

	def merged(self, run) -> PdfReader:
		url = frappe.db.get_value(RUN, run, "merged_file")
		file = frappe.get_doc("File", {"file_url": url, "attached_to_name": run})
		with open(file.get_full_path(), "rb") as f:
			return PdfReader(BytesIO(f.read()))


class TestBuild(PrintRunTestCase):
	def test_merges_labels_in_table_order_without_rescaling(self):
		widths = (297.0, 298.0, 299.0)  # all A6 within tolerance, but distinguishable
		parcels = [self.parcel(content=pdf(width=w)) for w in widths]
		run = self.new_run(parcels)

		result = print_runs.build(run.name)

		self.assertTrue(result["ok"], result)
		run.reload()
		self.assertEqual((run.status, run.label_count), ("Ready", 3))
		reader = self.merged(run.name)
		self.assertEqual([round(float(p.mediabox.width), 1) for p in reader.pages], list(widths))
		self.assertEqual(
			[item.tracking_number for item in run.parcels], ["3SPRT00001", "3SPRT00002", "3SPRT00003"]
		)

	def test_merged_file_is_private_and_attached_to_the_run(self):
		run = self.new_run([self.parcel()])
		print_runs.build(run.name)
		files = frappe.get_all(
			"File",
			filters={"attached_to_doctype": RUN, "attached_to_name": run.name},
			fields=["is_private", "attached_to_field", "file_url"],
		)
		self.assertEqual(len(files), 1)
		self.assertEqual((files[0].is_private, files[0].attached_to_field), (1, "merged_file"))
		self.assertTrue(files[0].file_url.startswith("/private/files/"))

	def test_rebuild_replaces_the_file(self):
		run = self.new_run([self.parcel()])
		print_runs.build(run.name)
		print_runs.build(run.name)
		count = frappe.db.count("File", {"attached_to_doctype": RUN, "attached_to_name": run.name})
		self.assertEqual(count, 1)

	def test_multi_page_label_keeps_every_page(self):
		run = self.new_run([self.parcel(content=pdf(pages=2)), self.parcel()])
		print_runs.build(run.name)
		self.assertEqual(len(self.merged(run.name).pages), 3)

	def test_rotated_landscape_page_counts_as_portrait(self):
		run = self.new_run([self.parcel(content=pdf(A6[1], A6[0], rotate=90))])
		self.assertTrue(print_runs.build(run.name)["ok"])

	def test_size_is_checked_per_page(self):
		cases = {
			"A4": pdf(595, 842),
			"100x150": pdf(283.46, 425.2),  # what the story assumed; 5 mm too narrow for A6
			"landscape": pdf(A6[1], A6[0]),
			"second page A4": self._two_sizes(),
		}
		for case, content in cases.items():
			with self.subTest(case=case):
				parcel = self.parcel(content=content)
				run = self.new_run([parcel])
				result = print_runs.build(run.name)
				self.assertFalse(result["ok"])
				self.assertIn(parcel, result["message"])
				self.assertIn("needs 105 × 148 mm", result["message"])
				self.assertEqual(frappe.db.get_value(RUN, run.name, "status"), "Failed")
				frappe.delete_doc(RUN, run.name, ignore_permissions=True)

	def _two_sizes(self) -> bytes:
		writer = PdfWriter()
		writer.add_metadata({"/Title": frappe.generate_hash()})
		writer.add_blank_page(width=A6[0], height=A6[1])
		writer.add_blank_page(width=595, height=842)
		buffer = BytesIO()
		writer.write(buffer)
		return buffer.getvalue()

	def test_corrupt_or_missing_label_fails_the_run_naming_the_parcel(self):
		good = self.parcel()
		corrupt = self.parcel()
		missing = self.parcel()
		self._overwrite(corrupt, b"%PDF-1.4 this is not really a pdf")
		frappe.db.set_value("Shipping Parcel", missing, "label_file", "/private/files/gone.pdf")
		run = self.new_run([good, corrupt, missing])

		result = print_runs.build(run.name)

		self.assertFalse(result["ok"])
		self.assertNotIn(good, result["message"])
		self.assertIn(f"{corrupt} (3SPRT00002): its label is not a readable PDF", result["message"])
		self.assertIn(
			f"{missing} (3SPRT00003): its label file /private/files/gone.pdf is missing", result["message"]
		)
		self.assertEqual(frappe.db.get_value(RUN, run.name, "status"), "Failed")
		comment = frappe.get_all(
			"Comment", filters={"reference_doctype": RUN, "reference_name": run.name}, pluck="content"
		)
		self.assertTrue(any(corrupt in c and missing in c for c in comment))
		self.assertTrue(
			frappe.db.exists(
				"Shipping Log",
				{"operation": "print_run_build", "reference_name": run.name, "outcome": "Failure"},
			)
		)

	def test_a_failed_run_doesnt_affect_other_runs(self):
		bad = self.parcel(content=pdf(595, 842))
		failed, ok = self.new_run([bad]), self.new_run([self.parcel()])
		print_runs.build(failed.name)
		self.assertTrue(print_runs.build(ok.name)["ok"])

	def test_failed_run_builds_again_after_the_fix(self):
		parcel = self.parcel(content=pdf(595, 842))
		run = self.new_run([parcel])
		self.assertFalse(print_runs.build(run.name)["ok"])
		self._overwrite(parcel, pdf())
		self.assertTrue(print_runs.build(run.name)["ok"])
		self.assertEqual(frappe.db.get_value(RUN, run.name, "status"), "Ready")

	def _overwrite(self, parcel, content: bytes):
		url = frappe.db.get_value("Shipping Parcel", parcel, "label_file")
		path = frappe.get_doc("File", {"file_url": url, "attached_to_name": parcel}).get_full_path()
		with open(path, "wb") as f:
			f.write(content)

	def test_large_runs_build_in_the_background(self):
		parcels = [self.parcel() for _ in range(print_runs.INLINE_LIMIT + 1)]
		run = self.new_run(parcels)
		with patch("frappe.enqueue") as enqueue:
			result = print_runs.request_build(run.name)
		self.assertTrue(result["queued"])
		self.assertEqual(enqueue.call_args.kwargs["job_id"], f"si_print_run::{run.name}")
		self.assertEqual(frappe.db.get_value(RUN, run.name, "status"), "Draft")

		small = self.new_run([self.parcel()])
		with patch("frappe.enqueue") as enqueue:
			self.assertTrue(print_runs.request_build(small.name)["ok"])
		enqueue.assert_not_called()

	def test_empty_run_is_refused(self):
		run = frappe.get_doc({"doctype": RUN, "company": "_Test Shipping Company"}).insert()
		with self.assertRaisesRegex(frappe.ValidationError, "Add parcels"):
			print_runs.build(run.name)


class TestRunContents(PrintRunTestCase):
	def test_parcel_in_an_open_run_cant_join_another(self):
		parcel = self.parcel()
		first = self.new_run([parcel])
		with self.assertRaisesRegex(frappe.ValidationError, f"already in open print run {first.name}"):
			self.new_run([parcel])

		print_runs.build(first.name)  # Ready is still open
		with self.assertRaises(frappe.ValidationError):
			self.new_run([parcel])

		print_runs.mark_printed(first.name)  # Printed: closed; printing again is a reprint (story 08)
		self.new_run([parcel], reprint=True)

	def test_deleting_an_open_run_frees_its_parcels(self):
		parcel = self.parcel()
		frappe.delete_doc(RUN, self.new_run([parcel]).name, ignore_permissions=True)
		self.new_run([parcel])

	def test_a_run_rejects_bad_parcels(self):
		cases = {
			"twice": lambda p: [p, p],
			"no label": lambda p: [self.parcel(content=False)],
			"voided": lambda p: [self.parcel(voided=1)],
		}
		for case, parcels in cases.items():
			with self.subTest(case=case), self.assertRaises(frappe.ValidationError):
				frappe.get_doc(
					{
						"doctype": RUN,
						"company": "_Test Shipping Company",
						"parcels": [{"parcel": p} for p in parcels(self.parcel())],
					}
				).insert()

	def test_only_a_draft_run_changes_its_parcels(self):
		run = self.new_run([self.parcel()])
		print_runs.build(run.name)
		run.reload()
		run.append("parcels", {"parcel": self.parcel()})
		with self.assertRaisesRegex(frappe.ValidationError, "Only a Draft"):
			run.save()

	def test_one_company_per_run(self):
		ensure_company(OTHER_COMPANY, "_TSC2")
		other = make_account(
			"_Test Other Company Account",
			company=OTHER_COMPANY,
			sender_address=company_address(OTHER_COMPANY),
		).name
		mine, theirs = self.parcel(), self.parcel(shipment=self.shipment(si_carrier_account=other))
		with self.assertRaisesRegex(frappe.ValidationError, "one company"):
			self.new_run([mine, theirs])
		with self.assertRaisesRegex(frappe.ValidationError, "another company"):
			frappe.get_doc(
				{"doctype": RUN, "company": "_Test Shipping Company", "parcels": [{"parcel": theirs}]}
			).insert()

	def test_add_all_unprinted_labels(self):
		unprinted = [self.parcel(), self.parcel()]
		printed = self.parcel(printed_at=frappe.utils.now_datetime())
		voided = self.parcel(voided=1)
		no_label = self.parcel(content=False)
		busy = self.parcel()
		self.new_run([busy])
		run = frappe.get_doc({"doctype": RUN, "company": "_Test Shipping Company"}).insert()

		self.assertEqual(print_runs.add_unprinted(run.name), 2)
		run.reload()
		names = [item.parcel for item in run.parcels]
		self.assertEqual(names, unprinted)
		for parcel in (printed, voided, no_label, busy):
			self.assertNotIn(parcel, names)
		self.assertEqual(print_runs.add_unprinted(run.name), 0)  # nothing new

	def test_return_labels_follow_their_outbound_shipment(self):
		outbound = self.shipment()
		out1, out2 = self.parcel(outbound), self.parcel(outbound, parcel_index=2)
		returned = self.shipment(si_is_return=1, si_return_against=outbound, si_return_mode="In the box")
		frappe.db.set_value("Shipment", returned, "docstatus", 1)
		ret = self.parcel(returned, is_return=1)
		# An on-request return goes to the customer (story 13), not into the box.
		on_request = self.shipment(si_is_return=1, si_return_against=outbound, si_return_mode="On request")
		frappe.db.set_value("Shipment", on_request, "docstatus", 1)
		self.parcel(on_request, is_return=1)
		other = self.parcel()

		with_returns = self.new_run([out1, out2, other])
		self.assertEqual([i.parcel for i in with_returns.parcels], [out1, out2, ret, other])
		frappe.delete_doc(RUN, with_returns.name, ignore_permissions=True)

		without = self.new_run([out1, out2, other], include_return_labels=False)
		self.assertEqual([i.parcel for i in without.parcels], [out1, out2, other])


class TestMarkPrinted(PrintRunTestCase):
	def test_every_parcel_records_when_and_by_whom(self):
		parcels = [self.parcel(), self.parcel()]
		run = self.new_run(parcels)
		print_runs.build(run.name)
		frappe.set_user(SHIPPING_MANAGER)

		print_runs.mark_printed(run.name)

		run.reload()
		self.assertEqual((run.status, run.printed_by), ("Printed", SHIPPING_MANAGER))
		for parcel in parcels:
			row = frappe.db.get_value(
				"Shipping Parcel", parcel, ["printed_at", "printed_by", "print_count"], as_dict=True
			)
			self.assertEqual((row.printed_by, row.print_count), (SHIPPING_MANAGER, 1))
			self.assertEqual(row.printed_at, run.printed_at)

	def test_only_a_ready_run_is_marked(self):
		run = self.new_run([self.parcel()])
		with self.assertRaisesRegex(frappe.ValidationError, "Only a Ready"):
			print_runs.mark_printed(run.name)
		print_runs.build(run.name)
		print_runs.mark_printed(run.name)
		with self.assertRaises(frappe.ValidationError):
			print_runs.mark_printed(run.name)
		with self.assertRaisesRegex(frappe.ValidationError, "already printed"):
			print_runs.build(run.name)


class TestPrintParcels(PrintRunTestCase):
	def test_creates_builds_and_reuses_the_run(self):
		parcels = [self.parcel(), self.parcel()]
		first = print_runs.print_parcels(parcels)
		self.assertTrue(first["ok"])
		self.assertTrue(first["file_url"].startswith("/private/files/"))

		again = print_runs.print_parcels(list(reversed(parcels)))
		self.assertEqual(again["run"], first["run"])
		self.assertEqual(frappe.db.count(RUN), 1)

	def test_parcel_in_another_open_run_is_refused(self):
		parcel = self.parcel()
		other = self.new_run([parcel, self.parcel()])
		with self.assertRaisesRegex(frappe.ValidationError, other.name):
			print_runs.print_parcels([parcel])

	def test_failure_is_returned_not_thrown(self):
		result = print_runs.print_parcels([self.parcel(content=pdf(595, 842))])
		self.assertFalse(result["ok"])
		self.assertEqual(frappe.db.get_value(RUN, result["run"], "status"), "Failed")


class TestDeskActions(PrintRunTestCase):
	def test_create_print_run_from_shipments(self):
		labelled = self.shipment()
		self.parcel(labelled)
		self.parcel(labelled, parcel_index=2)
		bare = self.shipment()
		busy_shipment = self.shipment()
		self.new_run([self.parcel(busy_shipment)])

		result = print_runs.create_print_run([labelled, bare, busy_shipment])

		run = frappe.get_doc(RUN, result["run"])
		self.assertEqual({item.shipment for item in run.parcels}, {labelled})
		reasons = {row["shipment"]: row["reason"] for row in result["skipped"]}
		self.assertEqual(reasons[bare], "No unprinted labels")
		self.assertIn("is already in print run", reasons[busy_shipment])

	def test_nothing_to_print(self):
		with self.assertRaisesRegex(frappe.ValidationError, "has a label to print"):
			print_runs.create_print_run([self.shipment()])

	def test_permissions(self):
		self.assertTrue(frappe.has_permission(RUN, "create", user=SHIPPING_USER))
		self.assertTrue(frappe.has_permission(RUN, "delete", user=SHIPPING_MANAGER))

		frappe.set_user(OTHER_USER)
		theirs = self.new_run([self.parcel()])
		frappe.set_user(SHIPPING_USER)
		mine = self.new_run([self.parcel()])
		self.assertTrue(frappe.has_permission(RUN, "read", doc=theirs.name))
		self.assertTrue(frappe.has_permission(RUN, "write", doc=mine.name))
		self.assertFalse(frappe.has_permission(RUN, "write", doc=theirs.name))
		for action in (print_runs.build_run, print_runs.add_unprinted_labels, print_runs.mark_run_printed):
			with self.subTest(action=action.__name__), self.assertRaises(frappe.PermissionError):
				action(theirs.name)
		self.assertTrue(print_runs.build_run(mine.name)["ok"])

	def test_only_a_manager_deletes_a_printed_run(self):
		frappe.set_user(SHIPPING_USER)
		run = self.new_run([self.parcel()])
		print_runs.build(run.name)
		print_runs.mark_printed(run.name)
		with self.assertRaisesRegex(frappe.ValidationError, "only a Shipping Manager"):
			frappe.delete_doc(RUN, run.name)
		frappe.set_user(SHIPPING_MANAGER)
		frappe.delete_doc(RUN, run.name)
		self.assertFalse(frappe.db.exists(RUN, run.name))
