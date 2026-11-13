"""The pure layers (overview §2) never import frappe or erpnext."""

import ast
import tempfile
import unittest
from pathlib import Path

SHIPPING = Path(__file__).resolve().parents[2]
PURE_PACKAGES = ("core", "carriers", "http")
FORBIDDEN = ("frappe", "erpnext")


def imported_modules(path: Path) -> list[str]:
	modules = []
	for node in ast.walk(ast.parse(path.read_text(), filename=str(path))):
		if isinstance(node, ast.Import):
			modules += [alias.name for alias in node.names]
		elif isinstance(node, ast.ImportFrom) and node.level == 0:
			modules.append(node.module or "")
	return modules


class TestPureLayers(unittest.TestCase):
	def test_no_frappe_imports(self):
		files = [path for package in PURE_PACKAGES for path in sorted((SHIPPING / package).rglob("*.py"))]
		self.assertTrue(any(path.name == "model.py" for path in files), "scan found the core package")
		for path in files:
			for module in imported_modules(path):
				with self.subTest(file=str(path.relative_to(SHIPPING)), module=module):
					self.assertNotIn(module.split(".")[0], FORBIDDEN)

	def test_detects_a_frappe_import(self):
		with tempfile.TemporaryDirectory() as tmp:
			probe = Path(tmp, "probe.py")
			probe.write_text(
				"import frappe.utils\nfrom erpnext import get_default_company\nfrom . import x\n"
			)
			self.assertEqual(imported_modules(probe), ["frappe.utils", "erpnext"])
