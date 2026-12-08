import importlib
import sys
import types
import unittest
from unittest.mock import patch

class AuditPdfPhase1Tests(unittest.TestCase):
    def test_default_selected_sections_include_all_registered_sections(self) -> None:
        weasyprint_stub = types.ModuleType("weasyprint")
        weasyprint_stub.CSS = object
        weasyprint_stub.HTML = object
        with patch.dict(sys.modules, {"weasyprint": weasyprint_stub}):
            module = importlib.import_module("scripts.generate_audit_pdfs")

        with patch.dict("os.environ", {}, clear=True):
            selected = module._selected_sections()

        self.assertEqual([section["key"] for section in selected], list(module.SECTION_DEFINITIONS))
        self.assertIn("capabilities", module.SECTION_DEFINITIONS)
        self.assertIn("modules", module.SECTION_DEFINITIONS)
        self.assertIn("endpoints", module.SECTION_DEFINITIONS)
        self.assertIn("optical_path_elements", module.SECTION_DEFINITIONS)
        self.assertIn("light_paths", module.SECTION_DEFINITIONS)
        self.assertIn("policy", module.SECTION_DEFINITIONS)
        self.assertIn("provenance", module.SECTION_DEFINITIONS)

    def test_selected_sections_still_supports_explicit_subset(self) -> None:
        weasyprint_stub = types.ModuleType("weasyprint")
        weasyprint_stub.CSS = object
        weasyprint_stub.HTML = object
        with patch.dict(sys.modules, {"weasyprint": weasyprint_stub}):
            module = importlib.import_module("scripts.generate_audit_pdfs")

        with patch.dict("os.environ", {"AUDIT_PDF_SECTIONS": "objectives,endpoints"}, clear=True):
            selected = module._selected_sections()

        self.assertEqual([section["key"] for section in selected], ["objectives", "endpoints"])


if __name__ == "__main__":
    unittest.main()
