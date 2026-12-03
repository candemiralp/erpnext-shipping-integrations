import frappe
from frappe.tests.utils import FrappeTestCase

from shipping_integrations.setup.custom_fields import CUSTOM_FIELDS
from shipping_integrations.shipping.core.enums import LabelStatus, ParcelStatus, ServiceLevel
from shipping_integrations.shipping.services import addresses, shipments
from shipping_integrations.shipping.tests.test_requests import RequestTestCase
from shipping_integrations.shipping.tests.utils import (
	customer_address,
	make_shipment,
	make_user,
	set_settings,
)

SHIPPING_USER = "si-shipping-user@example.com"
SHIPPING_MANAGER = "si-shipping-manager@example.com"
NO_SHIPPING_ROLE = "si-stock-user@example.com"


def warnings() -> list:
	return [message for message in frappe.get_message_log() if message.get("indicator") == "orange"]


class TestShipmentHooks(RequestTestCase):
	def setUp(self):
		super().setUp()
		frappe.clear_messages()

	def test_draft_with_problems_is_saved_with_one_combined_warning(self):
		bad = customer_address("_Test NL bad", "Kerkstraat", "1234", "Amsterdam", "Netherlands")
		doc = self.shipment(delivery_address_name=bad, si_options="x")
		doc.name = None
		doc.insert(ignore_permissions=True)

		self.assertTrue(frappe.db.exists("Shipment", doc.name))
		(warning,) = warnings()
		self.assertEqual(len(warning.message), 3, warning.message)
		self.assertIn(f"Delivery address {bad}: postcode '1234' is invalid for NL", warning.message)
		self.assertIn(doc.name, warning.title)

	def test_valid_draft_has_no_warning(self):
		doc = self.shipment()
		doc.name = None
		doc.insert(ignore_permissions=True)
		self.assertEqual(warnings(), [])

	def test_without_carrier_account_nothing_is_checked(self):
		make_shipment(delivery_address_name=self.nl, delivery_contact_name=self.contact)
		self.assertEqual(warnings(), [])

	def test_submit_shows_every_problem_and_fails(self):
		bad = customer_address("_Test NL bad", "Kerkstraat", "1234", "Amsterdam", "Netherlands")
		doc = self.shipment(delivery_address_name=bad, si_options='["AGE_CHECK_18"]')
		doc.name = None
		doc.insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError) as caught:
			doc.submit()
		message = str(caught.exception)
		self.assertIn("Fill street and house number", message)
		self.assertIn("postcode '1234' is invalid for NL", message)
		self.assertEqual(frappe.db.get_value("Shipment", doc.name, "docstatus"), 0)

	def test_submit_sets_the_reference(self):
		doc = self.shipment()
		doc.name = None
		doc.insert(ignore_permissions=True)
		doc.submit()
		self.assertEqual(
			frappe.db.get_value("Shipment", doc.name, ["si_reference", "docstatus"]), (doc.name, 1)
		)
		self.assertEqual(doc.si_label_status, LabelStatus.NOT_REQUESTED.value)

	def test_defaults_from_settings_only_when_enabled(self):
		set_settings(enabled=0, default_account=self.account)
		self.assertEqual(shipments.get_defaults(), {})
		set_settings(enabled=1, default_service_level="SIGNATURE")
		self.assertEqual(
			shipments.get_defaults(), {"si_carrier_account": self.account, "si_service_level": "SIGNATURE"}
		)

	def test_defaults_need_shipment_create(self):
		make_user(NO_SHIPPING_ROLE, "Blogger")
		frappe.set_user(NO_SHIPPING_ROLE)
		self.addCleanup(frappe.set_user, "Administrator")
		with self.assertRaises(frappe.PermissionError):
			shipments.get_defaults()


class TestAddressCheck(RequestTestCase):
	def test_changing_line_1_clears_a_stale_split(self):
		doc = frappe.get_doc("Address", self.nl)
		addresses.confirm_address(doc.name, "Kerkstraat", "12", "a")
		doc.reload()
		self.assertEqual((doc.si_street, doc.si_address_verified), ("Kerkstraat", 1))

		doc.address_line1 = "Dorpsstraat 3"
		doc.save(ignore_permissions=True)
		self.assertEqual((doc.si_street, doc.si_house_number, doc.si_address_verified), (None, None, 0))

	def test_editing_the_split_by_hand_clears_verified(self):
		addresses.confirm_address(self.nl, "Kerkstraat", "12", "a")
		doc = frappe.get_doc("Address", self.nl)
		doc.si_house_number_addition = "b"
		doc.save(ignore_permissions=True)
		self.assertEqual((doc.si_house_number_addition, doc.si_address_verified), ("b", 0))

	def test_check_parses_or_reports(self):
		self.assertEqual(
			addresses.check_address(self.nl),
			{
				"country": "NL",
				"street": "Kerkstraat",
				"house_number": "12",
				"house_number_addition": "a",
				"postal_code": "1012LG",
				"from_fields": False,
				"problems": [],
			},
		)
		bad = customer_address("_Test NL bad", "Kerkstraat", "1234", "Amsterdam", "Netherlands")
		result = addresses.check_address(bad)
		self.assertEqual(len(result["problems"]), 2)
		# A street name without its number pre-fills the dialog's Street.
		self.assertEqual((result["street"], result["house_number"]), ("Kerkstraat", None))
		paris = customer_address("_Test FR", "Rue de Rivoli 10", "75001", "Paris", "France")
		self.assertEqual(
			addresses.check_address(paris)["problems"], ["Destination country FR is not supported yet"]
		)

	def test_confirm_fixes_an_unsplittable_address(self):
		bad = customer_address("_Test NL bad", "Kerkstraat 12 3 hoog", "1012LG", "Amsterdam", "Netherlands")
		result = addresses.check_address(bad)
		self.assertTrue(result["problems"])
		self.assertIsNone(result["street"])  # with digits in it, which part is the street is unknown
		result = addresses.confirm_address(bad, " Kerkstraat ", "12", "3hg")
		self.assertEqual((result["from_fields"], result["problems"]), (True, []))
		with self.assertRaisesRegex(frappe.ValidationError, "digits only"):
			addresses.confirm_address(bad, "Kerkstraat", "12a")

	def test_button_needs_a_shipping_role_and_address_access(self):
		make_user(NO_SHIPPING_ROLE, "Stock User")
		make_user(SHIPPING_USER, "Shipping User")
		self.addCleanup(frappe.set_user, "Administrator")
		for user in (NO_SHIPPING_ROLE, SHIPPING_USER):
			with self.subTest(user=user):
				frappe.set_user(user)
				with self.assertRaises(frappe.PermissionError):
					addresses.check_address(self.nl)


class TestPermissions(FrappeTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		make_user(SHIPPING_USER, "Shipping User")
		make_user(SHIPPING_MANAGER, "Shipping Manager")

	def test_shipment(self):
		for ptype in ("read", "write", "create", "submit"):
			for user in (SHIPPING_USER, SHIPPING_MANAGER):
				with self.subTest(user=user, ptype=ptype):
					self.assertTrue(frappe.has_permission("Shipment", ptype, user=user))
		for ptype in ("cancel", "delete"):
			with self.subTest(ptype=ptype):
				self.assertFalse(frappe.has_permission("Shipment", ptype, user=SHIPPING_USER))
				self.assertTrue(frappe.has_permission("Shipment", ptype, user=SHIPPING_MANAGER))
		self.assertFalse(frappe.has_permission("Shipment", "amend", user=SHIPPING_MANAGER))

	def test_shipping_parcel_is_read_only(self):
		for user in (SHIPPING_USER, SHIPPING_MANAGER):
			with self.subTest(user=user):
				self.assertTrue(frappe.has_permission("Shipping Parcel", "read", user=user))
				for ptype in ("write", "create"):
					self.assertFalse(frappe.has_permission("Shipping Parcel", ptype, user=user))
		self.assertTrue(frappe.get_meta("Shipping Parcel").in_create)

	def test_only_the_manager_deletes_shipping_parcels(self):
		self.assertFalse(frappe.has_permission("Shipping Parcel", "delete", user=SHIPPING_USER))
		self.assertTrue(frappe.has_permission("Shipping Parcel", "delete", user=SHIPPING_MANAGER))

	def test_shipping_user_can_pick_but_not_read_carrier_accounts(self):
		self.assertTrue(frappe.has_permission("Carrier Account", "select", user=SHIPPING_USER))
		self.assertFalse(frappe.has_permission("Carrier Account", "read", user=SHIPPING_USER))


class TestShippingParcel(RequestTestCase):
	def parcel(self, **values):
		shipment = make_shipment(delivery_address_name=self.nl, delivery_contact_name=self.contact)
		return frappe.get_doc(
			{
				"doctype": "Shipping Parcel",
				"shipment": shipment.name,
				"parcel_index": 1,
				"weight_kg": 1.5,
				**values,
			}
		).insert(ignore_permissions=True)

	def test_defaults_and_naming(self):
		parcel = self.parcel()
		self.assertTrue(parcel.name.startswith("SP-"))
		self.assertEqual(parcel.status, ParcelStatus.CREATED.value)
		self.assertIsNone(parcel.tracking_key)

	def test_tracking_key_is_unique(self):
		self.assertEqual(self.parcel(carrier="fake", tracking_number="3S123").tracking_key, "fake:3S123")
		with self.assertRaises((frappe.DuplicateEntryError, frappe.UniqueValidationError)):
			self.parcel(carrier="fake", tracking_number="3S123")
		self.parcel(carrier="other", tracking_number="3S123")
		self.parcel()
		self.parcel()  # several parcels without a tracking number

	def test_weight_and_index(self):
		with self.assertRaisesRegex(frappe.ValidationError, "Weight"):
			self.parcel(weight_kg=0)
		with self.assertRaisesRegex(frappe.ValidationError, "Parcel Index"):
			self.parcel(parcel_index=0)

	def test_delete_without_tracking_number(self):
		parcel = self.parcel()
		parcel.delete(ignore_permissions=True)
		self.assertFalse(frappe.db.exists("Shipping Parcel", parcel.name))

	def test_delete_is_refused_while_the_shipment_is_active(self):
		for values in (
			{"carrier": "fake", "tracking_number": "3SDEL1"},
			{"label_file": "/private/files/x.pdf"},
		):
			with self.subTest(values=values):
				parcel = self.parcel(**values)
				with self.assertRaisesRegex(frappe.ValidationError, "after the Shipment is cancelled"):
					parcel.delete(ignore_permissions=True)
				self.assertTrue(frappe.db.exists("Shipping Parcel", parcel.name))

	def test_delete_after_the_shipment_is_cancelled(self):
		parcel = self.parcel(carrier="fake", tracking_number="3SDEL2")
		frappe.db.set_value("Shipment", parcel.shipment, "docstatus", 2)
		parcel.delete(ignore_permissions=True)
		self.assertFalse(frappe.db.exists("Shipping Parcel", parcel.name))


class TestSelectOptions(FrappeTestCase):
	def test_select_options_match_the_enums(self):
		shipment = frappe.get_meta("Shipment")
		for fieldname, enum in (
			("si_service_level", ServiceLevel),
			("si_label_status", LabelStatus),
			("si_status", ParcelStatus),
		):
			with self.subTest(fieldname=fieldname):
				options = [o for o in shipment.get_field(fieldname).options.split("\n") if o]
				self.assertEqual(options, [member.value for member in enum])
		options = frappe.get_meta("Shipping Parcel").get_field("status").options.split("\n")
		self.assertEqual(options, [member.value for member in ParcelStatus])

	def test_every_custom_field_is_prefixed(self):
		for doctype, fields in CUSTOM_FIELDS.items():
			for df in fields:
				with self.subTest(doctype=doctype, fieldname=df["fieldname"]):
					self.assertTrue(df["fieldname"].startswith("si_"))
