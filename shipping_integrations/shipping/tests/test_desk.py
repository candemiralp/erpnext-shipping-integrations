"""Label UX (story 06a): Ship with carrier, labels on the Shipment, printing, the shipping desk."""

import frappe

from shipping_integrations.shipping.services import desk, labels
from shipping_integrations.shipping.tests.test_labels import (
	NO_SHIPPING_ROLE,
	LabelTestCase,
	ensure_shipping_item,
	make_delivery_note,
)
from shipping_integrations.shipping.tests.utils import customer_address, make_user, set_settings


class DeskTestCase(LabelTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		ensure_shipping_item()

	def setUp(self):
		super().setUp()
		self.account = self.accounts["fake_labels"]
		set_settings(default_account=self.account, default_service_level="STANDARD")

	def dn(self, *, weight_kg: float = 2, address=None) -> str:
		return make_delivery_note(address or self.nl, self.contact, weight_kg=weight_kg)

	def ship(self, dn, **kwargs) -> dict:
		kwargs.setdefault("parcels", [{"weight": 2, "count": 1}])
		return desk.ship_delivery_note(dn, account=self.account, **kwargs)

	def unsplittable_address(self) -> str:
		return customer_address("_Test No Number", "Dorpsstraat", "1012 lg", "Amsterdam", "Netherlands")

	def label_jobs(self) -> list:
		return [
			call
			for call in self.enqueue.call_args_list
			if call.args and call.args[0] is labels.process_labels
		]


class TestShipWithCarrier(DeskTestCase):
	def test_ship_submits_and_requests_the_label(self):
		dn = self.dn()
		result = self.ship(dn, parcels=[{"weight": 2, "count": 2}])

		self.assertTrue(result["submitted"] and result["queued"], result)
		self.assertEqual(result["problems"], [])
		doc = self.get(result["shipment"])
		self.assertEqual(doc.docstatus, 1)
		self.assertEqual([row.delivery_note for row in doc.shipment_delivery_note], [dn])
		self.assertEqual([(row.weight, row.count) for row in doc.shipment_parcel], [(2, 2)])
		self.assertEqual(len(self.label_jobs()), 1)

	def test_problems_keep_a_draft_and_are_returned(self):
		dn = self.dn(address=self.unsplittable_address())
		result = self.ship(dn)

		self.assertFalse(result["submitted"] or result["queued"])
		self.assertEqual(self.get(result["shipment"]).docstatus, 0)
		self.assertTrue(any("Can't split" in problem for problem in result["problems"]), result["problems"])
		self.assertEqual(self.label_jobs(), [])
		self.assertEqual(frappe.local.message_log, [])  # problems come back in the result, once

	def test_retry_submits_the_fixed_draft(self):
		address = self.unsplittable_address()
		dn = self.dn(address=address)
		draft = self.ship(dn)["shipment"]
		frappe.db.set_value("Address", address, {"si_street": "Dorpsstraat", "si_house_number": "5"})

		result = self.ship(dn)

		self.assertEqual(result["shipment"], draft)
		self.assertTrue(result["submitted"] and result["queued"])

	def test_a_second_click_never_makes_a_second_shipment(self):
		dn = self.dn()
		first, second = self.ship(dn), self.ship(dn)
		self.assertEqual(first["shipment"], second["shipment"])
		count = frappe.db.count("Shipment Delivery Note", {"delivery_note": dn, "parenttype": "Shipment"})
		self.assertEqual(count, 1)

	def test_refusal_is_reported(self):
		dn = self.dn()
		set_settings(enabled=0)
		result = self.ship(dn)
		self.assertTrue(result["submitted"])
		self.assertFalse(result["queued"])
		self.assertIn("Shipping is disabled", result["message"])

	def test_not_shippable_delivery_notes(self):
		dn = self.dn()
		frappe.db.set_value("Delivery Note", dn, "si_no_shipment_needed", 1)
		with self.assertRaisesRegex(frappe.ValidationError, "No Shipment Needed"):
			self.ship(dn)
		frappe.db.set_value("Delivery Note", dn, {"si_no_shipment_needed": 0, "is_return": 1})
		with self.assertRaisesRegex(frappe.ValidationError, "is a return"):
			self.ship(dn)

	def test_ship_endpoint_turns_boxes_and_weight_into_parcels(self):
		result = desk.ship(self.dn(), account=self.account, service="SIGNATURE", boxes=3, weight=1.5)
		doc = self.get(result["shipment"])
		self.assertEqual([(row.weight, row.count) for row in doc.shipment_parcel], [(1.5, 3)])
		self.assertEqual(doc.si_service_level, "SIGNATURE")

	def test_delivery_note_shipping_info(self):
		dn = self.dn(weight_kg=3.5)
		info = desk.get_delivery_note_shipping(dn)
		self.assertEqual((info["status"], info["can_ship"], info["weight_kg"]), ("Not shipped", True, 3.5))
		self.assertEqual(info["account"], self.account)

		shipment = self.ship(dn)["shipment"]
		info = desk.get_delivery_note_shipping(dn)
		self.assertEqual(
			(info["shipment"], info["status"], info["can_ship"]), (shipment, "Awaiting label", False)
		)

	def test_ship_bulk_isolates_each_delivery_note(self):
		good = self.dn(weight_kg=2)
		weightless = self.dn(weight_kg=0)
		bad_address = self.dn(weight_kg=2, address=self.unsplittable_address())

		results = {row["delivery_note"]: row for row in desk.ship_bulk([good, weightless, bad_address])}

		self.assertTrue(results[good]["ok"])
		self.assertEqual(self.get(results[good]["shipment"]).docstatus, 1)
		self.assertFalse(results[weightless]["ok"])
		self.assertIn("no net weight", results[weightless]["message"])
		self.assertFalse(results[bad_address]["ok"])
		self.assertTrue(results[bad_address]["problems"])
		self.assertFalse(labels._shipment_of_delivery_note(weightless))

	def test_permissions(self):
		dn = self.dn()
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			desk.ship(dn, account=self.account, boxes=1, weight=1)
		with self.assertRaises(frappe.PermissionError):
			desk.mark_no_shipment_needed([dn])


class TestShipmentLabels(DeskTestCase):
	def labelled(self, dn=None, *, count=2) -> str:
		shipment = self.ship(dn or self.dn(), parcels=[{"weight": 1, "count": count}])["shipment"]
		labels.process_labels(shipment)
		return shipment

	def test_labels_in_parcel_order(self):
		shipment = self.labelled()
		rows = desk.get_shipment_labels(shipment)
		self.assertEqual([row.parcel_index for row in rows], [1, 2])
		self.assertTrue(all(row.label_file and not row.printed_at for row in rows))

	def test_print_unprinted_labels_and_mark_them(self):
		shipment = self.labelled()
		result = desk.print_shipment_labels([shipment])
		self.assertTrue(result["ok"], result)
		self.assertEqual(result["labels"], 2)

		from shipping_integrations.shipping.services import print_runs

		print_runs.mark_printed(result["run"])
		with self.assertRaisesRegex(frappe.ValidationError, "Nothing to print"):
			desk.print_shipment_labels([shipment])

	def test_print_delivery_notes_uses_their_shipments(self):
		dns = [self.dn(), self.dn()]
		for dn in dns:
			self.labelled(dn, count=1)
		result = desk.print_delivery_notes(dns)
		self.assertEqual(result["labels"], 2)

	def test_labels_need_shipment_access(self):
		shipment = self.labelled()
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			desk.get_shipment_labels(shipment)

	def test_shipment_connections_list_its_parcels(self):
		data = frappe.get_meta("Shipment").get_dashboard_data()
		self.assertEqual(data.fieldname, "shipment")
		self.assertIn("Shipping Parcel", [item for group in data.transactions for item in group["items"]])


class TestShippingDesk(DeskTestCase):
	def statuses(self, **filters) -> dict:
		return {row["delivery_note"]: row["status"] for row in desk.desk_rows({"status": "All", **filters})}

	def test_every_status(self):
		not_shipped = self.dn()
		draft = self.dn(address=self.unsplittable_address())
		self.ship(draft)
		awaiting = self.dn()
		self.ship(awaiting)
		states = {}
		for status in ("FAILED", "UNKNOWN"):
			states[status] = self.dn()
			shipment = self.ship(states[status])["shipment"]
			frappe.db.set_value("Shipment", shipment, "si_label_status", status)
		not_printed = self.dn()
		labels.process_labels(self.ship(not_printed)["shipment"])
		printed = self.dn()
		labels.process_labels(self.ship(printed)["shipment"])
		frappe.db.set_value(
			"Shipping Parcel",
			{"shipment": labels._shipment_of_delivery_note(printed)},
			"printed_at",
			frappe.utils.now_datetime(),
		)
		not_required = self.dn()
		desk.mark_no_shipment_needed([not_required])

		statuses = self.statuses()

		expected = {
			not_shipped: desk.NOT_SHIPPED,
			draft: desk.DRAFT,
			awaiting: desk.AWAITING,
			states["FAILED"]: desk.FAILED,
			states["UNKNOWN"]: desk.UNKNOWN,
			not_printed: desk.NOT_PRINTED,
			printed: desk.PRINTED,
			not_required: desk.NOT_REQUIRED,
		}
		for dn, status in expected.items():
			with self.subTest(status=status):
				self.assertEqual(statuses.get(dn), status)

		to_do = {row["delivery_note"] for row in desk.desk_rows({})}
		self.assertNotIn(printed, to_do)
		self.assertNotIn(not_required, to_do)
		self.assertIn(not_shipped, to_do)
		self.assertEqual(set(self.statuses(status=desk.FAILED)), {states["FAILED"]})

	def test_rows_carry_tracking_and_country(self):
		dn = self.dn()
		shipment = self.ship(dn)["shipment"]
		labels.process_labels(shipment)
		(row,) = [row for row in desk.desk_rows({"status": "All"}) if row["delivery_note"] == dn]
		self.assertEqual(row["shipment"], shipment)
		self.assertTrue(row["tracking_number"])
		self.assertEqual(row["country"], "Netherlands")
		self.assertEqual(row["parcels"], 1)

	def test_date_filter(self):
		dn = self.dn()
		self.assertIn(dn, self.statuses())
		self.assertNotIn(dn, self.statuses(from_date="2000-01-01", to_date="2000-01-31"))

	def test_report_runs(self):
		from shipping_integrations.shipping.report.delivery_notes_to_ship import delivery_notes_to_ship

		dn = self.dn()
		columns, rows = delivery_notes_to_ship.execute({"status": "All"})
		self.assertIn("status", [column["fieldname"] for column in columns])
		self.assertIn(dn, [row["delivery_note"] for row in rows])


class TestNoShipmentNeeded(DeskTestCase):
	def test_mark_and_unmark(self):
		dn = self.dn()
		# Shipping Users also need read access to Delivery Notes (ADR-006), e.g. through Stock User.
		frappe.set_user(make_user("si-desk-user@example.com", "Shipping User", "Stock User"))
		self.assertTrue(desk.mark_no_shipment_needed([dn])[0]["ok"])
		self.assertEqual(frappe.db.get_value("Delivery Note", dn, "si_no_shipment_needed"), 1)
		desk.mark_no_shipment_needed([dn], value=0)
		self.assertEqual(frappe.db.get_value("Delivery Note", dn, "si_no_shipment_needed"), 0)

	def test_a_shipped_delivery_note_cant_be_marked(self):
		dn = self.dn()
		shipment = self.ship(dn)["shipment"]
		(result,) = desk.mark_no_shipment_needed([dn])
		self.assertFalse(result["ok"])
		self.assertIn(shipment, result["message"])

	def test_field_is_not_copied(self):
		field = frappe.get_meta("Delivery Note").get_field("si_no_shipment_needed")
		self.assertTrue(field.no_copy and field.allow_on_submit and field.read_only)
