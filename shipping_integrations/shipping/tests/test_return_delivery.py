"""Return label delivery to the customer (story 13) on the test site, with the scripted return adapter."""

import dataclasses
import json
from datetime import date, timedelta
from unittest.mock import patch

import frappe
from frappe.utils import add_days, add_to_date, now_datetime, today

from shipping_integrations import install
from shipping_integrations.shipping.core.events import DeliverLater
from shipping_integrations.shipping.services import events, labels, return_delivery, returns
from shipping_integrations.shipping.tests.test_labels import NO_SHIPPING_ROLE, SCRIPT, SHIPPING_USER, full
from shipping_integrations.shipping.tests.test_returns import ReturnAdapter, ReturnTestCase, _code_pdf
from shipping_integrations.shipping.tests.utils import ensure_outgoing_email_account, set_settings

TEMPLATE = install.RETURN_EMAIL_TEMPLATE
HANDLER = "shipping_integrations.shipping.services.return_delivery.on_return_label_created"


def with_code(expires_on=None):
	"""A scripted label outcome: a return code (with its own PDF) besides the label."""

	def create(request):
		result = full(request)
		label = dataclasses.replace(
			result.parcels[0], return_code="3SCODE01", return_code_label=_code_pdf(), expires_on=expires_on
		)
		return dataclasses.replace(result, parcels=(label,))

	return create


class ReturnEmailTestCase(ReturnTestCase):
	def setUp(self):
		super().setUp()
		ensure_outgoing_email_account()
		install.ensure_return_email_template()
		set_settings(return_email_template=TEMPLATE, return_email_sender=None)
		frappe.cache.delete_keys("si_log_once::return_email")

	def labelled_return(self, mode=returns.ON_REQUEST, create=None) -> str:
		original = self.labelled()
		name = returns.create_return(original, mode=mode)
		if create:
			SCRIPT.create = [create]
		labels.process_labels(name)
		self.assert_status(name, labels.S.LABELLED)
		return name

	def parcel(self, name):
		return self.parcels(name)[0]

	def original(self, name) -> str:
		return frappe.db.get_value("Shipment", name, "si_return_against")

	def queued(self, name) -> list:
		rows = frappe.get_all(
			"Email Queue",
			filters={"reference_doctype": "Shipment", "reference_name": name},
			fields=["name", "attachments", "message", "communication", "sender"],
			order_by="creation asc",
		)
		for row in rows:
			row.recipients = frappe.get_all(
				"Email Queue Recipient", filters={"parent": row.name}, pluck="recipient"
			)
		return rows

	def payload(self, name) -> dict:
		return {"type": "return_label_created", "shipment": name, "parcel": self.parcel(name).name}


class TestSend(ReturnEmailTestCase):
	def test_sends_the_label_to_the_customer_once(self):
		name = self.labelled_return()

		recipient = return_delivery.send_return_label(name)

		self.assertEqual(recipient, "jan@example.com")
		doc = self.get(name)
		self.assertEqual(doc.si_return_email_to, "jan@example.com")
		self.assertLess(abs((doc.si_return_email_sent_at - now_datetime()).total_seconds()), 60)
		(queued,) = self.queued(name)
		self.assertEqual(queued.recipients, ["jan@example.com"])
		self.assertIn(self.original(name), queued.message)
		# The Communication puts the email on the Shipment's timeline.
		communication = frappe.get_doc("Communication", queued.communication)
		self.assertEqual(
			(communication.reference_doctype, communication.reference_name, communication.recipients),
			("Shipment", name, "jan@example.com"),
		)
		self.assertEqual(communication.sent_or_received, "Sent")

		with self.assertRaisesRegex(frappe.ValidationError, "already sent to jan@example.com"):
			return_delivery.send_return_label(name)
		self.assertEqual(len(self.queued(name)), 1)

	def test_resend_needs_the_flag_and_is_commented(self):
		name = self.labelled_return()
		return_delivery.send_return_label(name)

		return_delivery.send_return_label(name, to="other@example.com", resend=True)

		self.assertEqual(len(self.queued(name)), 2)
		self.assertEqual(self.get(name).si_return_email_to, "other@example.com")
		self.assertIn("sent again to other@example.com by Administrator", self.comments(name))
		self.assertIn("first sent to jan@example.com", self.comments(name))

	def test_recipient_resolution(self):
		name = self.labelled_return()
		original = self.original(name)
		doc = self.get(name)
		contact, address = frappe.db.get_value(
			"Shipment", original, ["delivery_contact_name", "delivery_address_name"]
		)
		frappe.db.set_value("Address", address, "email_id", "address@example.com")

		self.assertEqual(return_delivery._default_recipient(doc), "jan@example.com")  # the Contact
		frappe.db.set_value("Shipment", original, "delivery_contact_email", "shipment@example.com")
		self.assertEqual(return_delivery._default_recipient(doc), "shipment@example.com")
		frappe.db.set_value("Shipment", original, "delivery_contact_email", None)
		frappe.db.set_value("Contact", contact, "email_id", None)
		self.assertEqual(return_delivery._default_recipient(doc), "address@example.com")

		self.assertEqual(
			return_delivery.send_return_label(name, to=" given@example.com "), "given@example.com"
		)

	def test_missing_or_invalid_address_sends_nothing(self):
		name = self.labelled_return()
		original = self.original(name)
		contact = frappe.db.get_value("Shipment", original, "delivery_contact_name")
		frappe.db.set_value("Contact", contact, "email_id", None)

		with self.assertRaisesRegex(frappe.ValidationError, "has no email address"):
			return_delivery.send_return_label(name)
		for bad in ("not-an-email", "a@example.com, b@example.com", "a@example.com;b@example.com"):
			with self.subTest(to=bad), self.assertRaisesRegex(frappe.ValidationError, "not a valid email"):
				return_delivery.send_return_label(name, to=bad)

		self.assertEqual(self.queued(name), [])
		self.assertIsNone(self.get(name).si_return_email_sent_at)

	def test_attachments_are_private_file_contents_not_links(self):
		name = self.labelled_return()
		parcel = self.parcel(name)
		return_delivery.send_return_label(name)

		(queued,) = self.queued(name)
		file = frappe.get_doc("File", {"file_url": parcel.label_file})
		self.assertEqual(json.loads(queued.attachments), [{"fid": file.name}])
		self.assertEqual(file.is_private, 1)
		self.assertTrue(file.get_content().startswith(b"%PDF"))  # Frappe embeds this content when sending
		self.assertNotIn("/files/", queued.message)
		self.assertNotIn(parcel.label_file, queued.message)

	def test_a_return_code_is_sent_without_the_full_label(self):
		name = self.labelled_return(create=with_code())
		parcel = self.parcel(name)
		return_delivery.send_return_label(name)

		(queued,) = self.queued(name)
		code_file = frappe.db.get_value("File", {"file_url": parcel.return_code_file})
		self.assertEqual(json.loads(queued.attachments), [{"fid": code_file}])
		self.assertIn("3SCODE01", queued.message)

	def test_template_context_is_minimal(self):
		name = self.labelled_return(create=with_code(expires_on=date(2099, 12, 20)))
		doc = self.get(name)
		context = return_delivery._context(doc, return_delivery._parcels(name))
		self.assertEqual(set(context), set(return_delivery.CONTEXT_KEYS))
		self.assertEqual(
			(context["customer_name"], context["original_shipment"], context["return_code"]),
			("Jan Jansen", self.original(name), "3SCODE01"),
		)

		frappe.get_doc(
			{
				"doctype": "Email Template",
				"name": "_Test Leaky Return",
				"subject": "Return",
				"response": "[{{ value_of_goods }}|{{ description_of_content }}|{{ doc }}]"
				"{{ customer_name }}",
			}
		).insert(ignore_permissions=True)
		set_settings(return_email_template="_Test Leaky Return")
		return_delivery.send_return_label(name)
		# Frappe's Jinja leaves unknown names as they are: the order's data never gets in.
		message = self.queued(name)[0].message
		self.assertIn("{{ value_of_goods }}|{{ description_of_content }}|{{ doc }}]Jan Jansen", message)
		self.assertNotIn("Books", message)

	def test_expired_label_is_refused(self):
		name = self.labelled_return()
		frappe.db.set_value(
			"Shipping Parcel", self.parcel(name).name, "return_expires_on", add_days(today(), -1)
		)

		with self.assertRaisesRegex(frappe.ValidationError, "Void this return and create a new return label"):
			return_delivery.send_return_label(name)
		self.assertEqual(self.queued(name), [])
		self.assertIn("expired", return_delivery.get_return_email_state(name)["problem"])

		frappe.db.set_value("Shipping Parcel", self.parcel(name).name, "return_expires_on", today())
		return_delivery.send_return_label(name)  # its last day still counts

	def test_without_a_template(self):
		name = self.labelled_return()
		set_settings(return_email_template=None)
		with self.assertRaisesRegex(frappe.ValidationError, "Return Email Template"):
			return_delivery.send_return_label(name)

	def test_queue_failure_is_recorded_and_can_be_retried(self):
		name = self.labelled_return()

		with (
			patch("frappe.sendmail", side_effect=RuntimeError("queue down")),
			self.assertRaises(return_delivery.ReturnEmailError),
		):
			return_delivery.send_return_label(name)

		self.assertIsNone(self.get(name).si_return_email_sent_at)
		self.assertIn("could not be emailed to jan@example.com: queue down", self.comments(name))
		self.assertTrue(
			frappe.db.exists(
				"Shipping Log", {"operation": "return_email", "reference_name": name, "outcome": "Failure"}
			)
		)
		self.assertFalse(
			frappe.db.exists("Communication", {"reference_doctype": "Shipment", "reference_name": name})
		)

		# The handler keeps it (comment and log) instead of retrying; Retry email sends it.
		with patch("frappe.sendmail", side_effect=RuntimeError("queue down")):
			return_delivery.on_return_label_created(self.payload(name))
		self.assertEqual(return_delivery.send_return_label_from_desk(name)["ok"], True)
		self.assertEqual(len(self.queued(name)), 1)

	def test_sender_from_settings(self):
		account = frappe.get_doc(
			{
				"doctype": "Email Account",
				"email_account_name": "_Test Returns",
				"email_id": "returns@example.com",
				"enable_outgoing": 0,
				"smtp_server": "localhost",
				"no_smtp_authentication": 1,
			}
		).insert(ignore_permissions=True)
		name = self.labelled_return()
		set_settings(return_email_sender=account.name)

		with self.assertRaises(return_delivery.ReturnEmailError):
			return_delivery.send_return_label(name)  # an account that can't send is a queue failure

		frappe.db.set_value("Email Account", account.name, "enable_outgoing", 1)
		return_delivery.send_return_label(name)
		self.assertIn("returns@example.com", self.queued(name)[0].sender)


class TestReturnCodeDelay(ReturnEmailTestCase):
	def setUp(self):
		super().setUp()
		delayed = dataclasses.replace(ReturnAdapter.capabilities, return_code_delay=timedelta(minutes=10))
		patcher = patch.object(ReturnAdapter, "capabilities", delayed)
		patcher.start()
		self.addCleanup(patcher.stop)

	def test_the_code_waits_for_the_carrier(self):
		name = self.labelled_return(create=with_code())
		code_file = frappe.db.get_value("File", {"file_url": self.parcel(name).return_code_file})
		created = frappe.db.get_value("File", code_file, "creation")

		with self.assertRaisesRegex(frappe.ValidationError, "allows sharing the return code from"):
			return_delivery.send_return_label(name)
		with self.assertRaises(DeliverLater) as caught:
			return_delivery.on_return_label_created(self.payload(name))
		self.assertEqual(caught.exception.at, add_to_date(created, minutes=10))
		self.assertEqual(self.queued(name), [])

		frappe.db.set_value("File", code_file, "creation", add_to_date(now_datetime(), minutes=-11))
		return_delivery.on_return_label_created(self.payload(name))
		self.assertEqual(len(self.queued(name)), 1)

	def test_a_label_without_a_code_is_not_delayed(self):
		name = self.labelled_return()
		return_delivery.on_return_label_created(self.payload(name))
		self.assertEqual(len(self.queued(name)), 1)


class TestAutomaticSend(ReturnEmailTestCase):
	def setUp(self):
		super().setUp()
		patcher = patch.object(events, "_commit")
		patcher.start()
		self.addCleanup(patcher.stop)

	def test_on_request_return_is_emailed_through_the_outbox(self):
		name = self.labelled_return()
		event = events.emit("return_label_created", name, self.parcel(name).name)

		events.dispatch(event)

		delivery = frappe.get_all(
			"Shipping Event Delivery", filters={"event": event}, fields=["handler", "status", "attempts"]
		)
		self.assertEqual(
			[(row.handler, row.status, row.attempts) for row in delivery], [(HANDLER, "Done", 0)]
		)
		self.assertEqual(len(self.queued(name)), 1)
		self.assertEqual(self.get(name).si_return_email_to, "jan@example.com")

		# Another parcel's event (or a redelivery) finds it sent.
		return_delivery.on_return_label_created(self.payload(name))
		self.assertEqual(len(self.queued(name)), 1)

	def test_in_the_box_return_is_not_emailed_automatically(self):
		name = self.labelled_return(mode=returns.IN_THE_BOX)

		return_delivery.on_return_label_created(self.payload(name))
		self.assertEqual(self.queued(name), [])

		# The customer lost it: sent by hand.
		self.assertEqual(return_delivery.send_return_label(name), "jan@example.com")
		self.assertEqual(len(self.queued(name)), 1)

	def test_problems_a_person_must_fix_are_commented(self):
		name = self.labelled_return()
		contact = frappe.db.get_value("Shipment", self.original(name), "delivery_contact_name")
		frappe.db.set_value("Contact", contact, "email_id", None)

		return_delivery.on_return_label_created(self.payload(name))

		self.assertEqual(self.queued(name), [])
		self.assertIn(
			"The return label was not emailed: The customer has no email address", self.comments(name)
		)

	def test_other_errors_are_retried_by_the_outbox(self):
		name = self.labelled_return()
		event = events.emit("return_label_created", name, self.parcel(name).name)

		with patch.object(return_delivery, "_context", side_effect=RuntimeError("bug")):
			events.dispatch(event)

		(delivery,) = frappe.get_all(
			"Shipping Event Delivery", filters={"event": event}, fields=["status", "attempts"]
		)
		self.assertEqual((delivery.status, delivery.attempts), ("Failed", 1))
		self.assertIsNone(self.get(name).si_return_email_sent_at)


class TestDesk(ReturnEmailTestCase):
	def test_state_for_the_form(self):
		name = self.labelled_return()
		state = return_delivery.get_return_email_state(name)
		self.assertEqual(
			(state["mode"], state["sent_at"], state["recipient"], state["problem"]),
			("On request", None, "jan@example.com", None),
		)
		return_delivery.send_return_label(name)
		state = return_delivery.get_return_email_state(name)
		self.assertEqual((state["sent_to"], state["problem"]), ("jan@example.com", None))

		original = self.original(name)
		self.assertIn("is not a return", return_delivery.get_return_email_state(original)["problem"])

	def test_needs_a_shipping_role(self):
		name = self.labelled_return()
		frappe.set_user(NO_SHIPPING_ROLE)
		with self.assertRaises(frappe.PermissionError):
			return_delivery.send_return_label_from_desk(name)

		frappe.set_user(SHIPPING_USER)
		self.assertEqual(
			return_delivery.send_return_label_from_desk(name), {"ok": True, "recipient": "jan@example.com"}
		)
		with self.assertRaisesRegex(frappe.ValidationError, "already sent"):
			return_delivery.send_return_label_from_desk(name)
		result = return_delivery.send_return_label_from_desk(name, to="other@example.com", resend=1)
		self.assertEqual(result, {"ok": True, "recipient": "other@example.com"})
		self.assertIn(f"by {SHIPPING_USER}", self.comments(name))

	def test_queue_failure_is_returned_not_raised(self):
		name = self.labelled_return()
		with patch("frappe.sendmail", side_effect=RuntimeError("queue down")):
			result = return_delivery.send_return_label_from_desk(name)
		self.assertFalse(result["ok"])
		self.assertIn("queue down", result["message"])
		self.assertIn("could not be emailed", self.comments(name))


class TestTemplateSeed(ReturnEmailTestCase):
	def test_created_once_and_never_overwritten(self):
		frappe.db.delete("Email Template", TEMPLATE)
		set_settings(return_email_template=None)

		install.ensure_return_email_template()

		template = frappe.get_doc("Email Template", TEMPLATE)
		self.assertIn("{{ return_code }}", template.response)
		self.assertEqual(frappe.db.get_single_value("Shipping Settings", "return_email_template"), TEMPLATE)

		frappe.db.set_value("Email Template", TEMPLATE, "subject", "Changed by the user")
		set_settings(return_email_template=None)  # cleared on purpose
		install.ensure_return_email_template()
		self.assertEqual(frappe.db.get_value("Email Template", TEMPLATE, "subject"), "Changed by the user")
		self.assertFalse(frappe.db.get_single_value("Shipping Settings", "return_email_template"))

	def test_fresh_install_can_save_the_settings_defaults(self):
		# Fresh install: before_install, then Frappe's init_singles saves Shipping Settings with
		# its defaults, before after_install. The default template must exist by then.
		frappe.db.delete("Email Template", TEMPLATE)
		frappe.db.delete("Singles", {"doctype": "Shipping Settings"})
		frappe.clear_document_cache("Shipping Settings", "Shipping Settings")
		frappe.db.value_cache.clear()  # the link check reads names through this cache

		install.before_install()
		doc = frappe.new_doc("Shipping Settings")
		doc.flags.ignore_mandatory = True
		doc.flags.ignore_validate = True
		doc.save()  # as frappe.installer.init_singles does

		self.assertEqual(frappe.db.get_single_value("Shipping Settings", "return_email_template"), TEMPLATE)
