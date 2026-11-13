import unittest

from shipping_integrations.shipping.core.address import (
	normalize_postcode,
	split_street,
	street_parts,
	to_domain_address,
)
from shipping_integrations.shipping.core.errors import CapabilityError, ShippingValidationError

SPLITS = [
	# (line, country, street, number, addition)
	("Damrak 1", "NL", "Damrak", "1", None),
	("Kerkstraat 12a", "NL", "Kerkstraat", "12", "a"),
	("Kerkstraat 12A", "NL", "Kerkstraat", "12", "A"),
	("Kerkstraat 12 A", "NL", "Kerkstraat", "12", "A"),
	("Kerkstraat 12 a", "NL", "Kerkstraat", "12", "a"),
	("Kerkstraat 12-3", "NL", "Kerkstraat", "12", "-3"),
	("Kerkstraat 12 - 3", "NL", "Kerkstraat", "12", "-3"),
	("Kerkstraat 12/3", "NL", "Kerkstraat", "12", "/3"),
	("Kerkstraat 12 bis", "NL", "Kerkstraat", "12", "bis"),
	("Kerkstraat 12bis", "NL", "Kerkstraat", "12", "bis"),
	("Kerkstraat 12 hs", "NL", "Kerkstraat", "12", "hs"),
	("Kerkstraat 12-II", "NL", "Kerkstraat", "12", "-II"),
	("Kerkstraat 12-hs", "NL", "Kerkstraat", "12", "-hs"),
	("2e Hugo de Grootstraat 7 III", "NL", "2e Hugo de Grootstraat", "7", "III"),
	("Kerkstraat, 12", "NL", "Kerkstraat", "12", None),
	("Kerkstraat 12,", "NL", "Kerkstraat", "12", None),
	("Kerkstraat 12, a", "NL", "Kerkstraat", "12", "a"),
	("  Kerkstraat    12   a  ", "NL", "Kerkstraat", "12", "a"),
	("Kerkstraat\t12", "NL", "Kerkstraat", "12", None),
	("KERKSTRAAT 12 B", "NL", "KERKSTRAAT", "12", "B"),
	("kerkstraat 12b", "NL", "kerkstraat", "12", "b"),
	("Straat van de 5e Mei 4", "NL", "Straat van de 5e Mei", "4", None),
	("Lange Voorhout 3a", "NL", "Lange Voorhout", "3", "a"),
	("1e Constantijn Huygensstraat 12", "NL", "1e Constantijn Huygensstraat", "12", None),
	("Plein 1944 12", "NL", "Plein 1944", "12", None),
	("Plein 1940-1945 3", "NL", "Plein 1940-1945", "3", None),
	("Burgemeester van Walsumweg 1001", "NL", "Burgemeester van Walsumweg", "1001", None),
	("Rue Royale 12 bus 3", "BE", "Rue Royale", "12", "bus 3"),
	("Rue Royale 12 boîte 3", "BE", "Rue Royale", "12", "bus 3"),
	("Rue Royale 12 boite 3", "BE", "Rue Royale", "12", "bus 3"),
	("Rue Royale 12 bte 3", "BE", "Rue Royale", "12", "bus 3"),
	("Rue Royale 12 BUS 3A", "BE", "Rue Royale", "12", "bus 3A"),
	("Kerkstraat 12 bus3", "BE", "Kerkstraat", "12", "bus 3"),
	("Rue Royale, 12, bus 3", "BE", "Rue Royale", "12", "bus 3"),
	("Avenue Louise 12A", "BE", "Avenue Louise", "12", "A"),
	("Rue de l'Église 5", "BE", "Rue de l'Église", "5", None),
	("Platz der 17. Juni 2", "DE", "Platz der 17. Juni", "2", None),
	("Straße des 17. Juni 135", "DE", "Straße des 17. Juni", "135", None),
	("Hauptstraße 5a", "DE", "Hauptstraße", "5", "a"),
	("Hauptstr. 5", "DE", "Hauptstr.", "5", None),
	("Hauptstr.5", "DE", "Hauptstr.", "5", None),
	("Am Markt 1-3", "DE", "Am Markt", "1", "-3"),
	("Kaiser-Wilhelm-Straße 12 B", "DE", "Kaiser-Wilhelm-Straße", "12", "B"),
	("Bahnhofstraße 1/2", "DE", "Bahnhofstraße", "1", "/2"),
	("Hauptstraße 5", "de", "Hauptstraße", "5", None),
]

FAILURES = [
	("Kerkstraat", "NL"),  # no number
	("12", "NL"),  # number only
	("", "NL"),
	("   ", "NL"),
	("12 Kerkstraat", "NL"),  # number first
	("Kerkstraat 12 achter", "NL"),  # unknown trailing text
	("Kerkstraat 12 a 3", "NL"),  # ambiguous: 12a-3 or street "Kerkstraat 12 a"?
	("Kerkstraat 12 3", "NL"),  # ambiguous: 12-3?
	("Kerkstraat 12 bus 3", "NL"),  # "bus" is Belgian only
	("Rue Royale 12 b 3", "BE"),  # ambiguous
	("Kerkstraat 12A-3", "NL"),
	("Kerkstraat 123456", "NL"),  # not a house number
	("12 34", "NL"),  # no street name
	("Kerkstraat 12.", "NL"),
	("Postfach", "DE"),
]


class TestSplitStreet(unittest.TestCase):
	def test_splits(self):
		self.assertGreaterEqual(len(SPLITS) + len(FAILURES), 40)
		for line, country, *expected in SPLITS:
			with self.subTest(line=line, country=country):
				self.assertEqual(split_street(line, country), tuple(expected))

	def test_uncertain_lines_raise(self):
		for line, country in FAILURES:
			with (
				self.subTest(line=line, country=country),
				self.assertRaisesRegex(ShippingValidationError, "Fill street and house number"),
			):
				split_street(line, country)

	def test_unsupported_country(self):
		for country in ("FR", "LU", "", None):
			with (
				self.subTest(country=country),
				self.assertRaisesRegex(CapabilityError, "is not supported yet"),
			):
				split_street("Rue de Rivoli 10", country)


class TestPostcode(unittest.TestCase):
	def test_valid_and_normalised(self):
		for postcode, country, expected in (
			("1012LG", "NL", "1012LG"),
			("1012 LG", "NL", "1012LG"),
			("1012 lg", "NL", "1012LG"),
			(" 1012  lg ", "NL", "1012LG"),
			("1000", "BE", "1000"),
			(" 9000 ", "BE", "9000"),
			("10115", "DE", "10115"),
			("01067", "de", "01067"),
		):
			with self.subTest(postcode=postcode, country=country):
				self.assertEqual(normalize_postcode(postcode, country), expected)

	def test_invalid(self):
		for postcode, country in (
			("1012", "NL"),
			("1012LGA", "NL"),
			("101LG", "NL"),
			("1012-LG", "NL"),
			("B-1000", "BE"),
			("100", "BE"),
			("10000", "BE"),
			("1011", "DE"),
			("D-10115", "DE"),
			("", "NL"),
			(None, "DE"),
			("75001", "FR"),
		):
			with self.subTest(postcode=postcode, country=country):
				self.assertIsNone(normalize_postcode(postcode, country))


def address(**overrides) -> dict:
	return {
		"name": "ADDR-0012",
		"address_line1": "Kerkstraat 12a",
		"address_line2": None,
		"city": "Amsterdam",
		"pincode": "1012 lg",
		"si_street": None,
		"si_house_number": None,
		"si_house_number_addition": None,
		**overrides,
	}


CONTACT = {"name": "Jan Jansen", "company": "Acme B.V.", "email": " jan@example.com ", "phone": ""}


class TestToDomainAddress(unittest.TestCase):
	def test_parses_line_1(self):
		result = to_domain_address(address(), CONTACT, country_code="nl")
		self.assertEqual(
			(result.street, result.house_number, result.house_number_addition), ("Kerkstraat", "12", "a")
		)
		self.assertEqual((result.postal_code, result.country), ("1012LG", "NL"))
		self.assertEqual((result.name, result.company), ("Jan Jansen", "Acme B.V."))
		self.assertEqual((result.email, result.phone), ("jan@example.com", None))

	def test_si_fields_win_over_parsing(self):
		result = to_domain_address(
			address(
				address_line1="Unparseable text",
				si_street="Kerkstraat",
				si_house_number="12",
				si_house_number_addition="3hoog",
			),
			CONTACT,
			country_code="NL",
		)
		self.assertEqual(
			(result.street, result.house_number, result.house_number_addition), ("Kerkstraat", "12", "3hoog")
		)

	def test_partially_filled_si_fields(self):
		with self.assertRaises(ShippingValidationError) as caught:
			street_parts(address(si_street="Kerkstraat"), "NL")
		self.assertIn("House Number is required", str(caught.exception))
		with self.assertRaisesRegex(ShippingValidationError, "digits only"):
			street_parts(address(si_street="Kerkstraat", si_house_number="12a"), "NL")
		with self.assertRaisesRegex(ShippingValidationError, "Street is required"):
			street_parts(address(si_house_number="12"), "NL")

	def test_line_2_never_becomes_the_house_number(self):
		with self.assertRaisesRegex(ShippingValidationError, "Fill street and house number"):
			to_domain_address(
				address(address_line1="Kerkstraat", address_line2="12"), CONTACT, country_code="NL"
			)

	def test_every_problem_named_with_role_and_address(self):
		with self.assertRaises(ShippingValidationError) as caught:
			to_domain_address(
				address(address_line1="Kerkstraat", pincode="1234", city=" "),
				{"name": ""},
				country_code="NL",
				role="Delivery",
			)
		violations = caught.exception.violations
		self.assertEqual(len(violations), 4)
		self.assertTrue(all(v.startswith("Delivery address ADDR-0012: ") for v in violations))
		self.assertIn("Delivery address ADDR-0012: postcode '1234' is invalid for NL", violations)

	def test_missing_line_1(self):
		with self.assertRaisesRegex(ShippingValidationError, "address line 1 is required"):
			to_domain_address(address(address_line1=""), CONTACT, country_code="NL")

	def test_unsupported_country(self):
		with self.assertRaisesRegex(
			CapabilityError, "Sender address ADDR-0012: Destination country FR is not supported yet"
		):
			to_domain_address(address(), CONTACT, country_code="FR", role="Sender")
