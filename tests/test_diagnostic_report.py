"""Executable unittest checks for the diagnostic report wiring.

These tests intentionally use unittest because the APK workflow runs
`python -m unittest discover -s tests -v`, not pytest.
"""
import ast
import unittest
from pathlib import Path

from nexus_ui.diagnostics import redact_diagnostic_text

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / "nexus_ui" / "runtime_fixes.py"
ENTRY = ROOT / "main.py"


class DiagnosticReportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime_source = RUNTIME.read_text(encoding="utf-8")
        cls.entry_source = ENTRY.read_text(encoding="utf-8")
        cls.runtime_tree = ast.parse(cls.runtime_source)
        cls.entry_tree = ast.parse(cls.entry_source)

    def test_runtime_module_parses_and_defines_report_methods(self):
        methods = {
            node.name
            for node in ast.walk(self.runtime_tree)
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
        }
        self.assertIn("write_device_diagnostic_report", methods)
        self.assertIn("_write_diagnostic_report_from_menu", methods)

    def test_both_report_methods_are_bound_to_nexus_app(self):
        bound_names = set()
        for node in ast.walk(self.entry_tree):
            if not isinstance(node, ast.For):
                continue
            if not isinstance(node.target, ast.Name) or node.target.id != "_name":
                continue
            if not isinstance(node.iter, (ast.Tuple, ast.List)):
                continue
            bound_names.update(
                item.value for item in node.iter.elts
                if isinstance(item, ast.Constant) and isinstance(item.value, str)
            )
        self.assertIn("write_device_diagnostic_report", bound_names)
        self.assertIn("_write_diagnostic_report_from_menu", bound_names)

    def test_menu_uses_result_aware_handler(self):
        self.assertIn("Raport diagnostyczny", self.runtime_source)
        self.assertIn("self._write_diagnostic_report_from_menu()", self.runtime_source)
        self.assertIn("Nie udało się zapisać raportu", self.runtime_source)

    def test_report_requires_private_app_data_directory(self):
        self.assertIn('getattr(self, "user_data_dir", None)', self.runtime_source)
        self.assertIn("private app data directory is unavailable", self.runtime_source)

    def test_report_contains_only_configuration_presence_not_token_value(self):
        self.assertIn("Client token present:", self.runtime_source)
        self.assertIn('"yes" if str(getattr(self, "settings", {}).get("client_token"', self.runtime_source)
        diagnostics_source = (ROOT / "nexus_ui" / "diagnostics.py").read_text(encoding="utf-8")
        self.assertIn("redact_diagnostic_text", self.runtime_source)
        self.assertIn("[REDACTED]", diagnostics_source)

    def test_diagnostic_redaction_handles_json_headers_and_environment_values(self):
        dirty = (
            '{"api_key": "openrouter-secret-value", '
            '"Authorization": "Bearer sk-secret-token-123456789", '
            '"NEXUS_CLIENT_TOKEN": "client-secret-value"} '
            'GROQ_API_KEY=groq-secret-value'
        )
        safe = redact_diagnostic_text(dirty)
        for secret in (
            "openrouter-secret-value",
            "sk-secret-token-123456789",
            "client-secret-value",
            "groq-secret-value",
        ):
            self.assertNotIn(secret, safe)
        self.assertGreaterEqual(safe.count("[REDACTED]"), 4)


if __name__ == "__main__":
    unittest.main()
