import unittest

from nexus_ghost.diagnostics import is_diagnostic_intent, redact, run_diagnostics


class GhostDiagnosticsTests(unittest.TestCase):
    def test_intent_detection(self):
        self.assertTrue(is_diagnostic_intent("Zrób raport diagnostyczny NEXUS"))
        self.assertFalse(is_diagnostic_intent("Jaka jest stolica Polski?"))

    def test_redaction(self):
        text = redact("Authorization Bearer gsk_secret123 value")
        self.assertIn("[REDACTED]", text)
        self.assertNotIn("gsk_secret123", text)

    def test_run_diagnostics_is_read_only_report(self):
        report = run_diagnostics(client_notes="token=gsk_abc")
        self.assertIn("diagnostics-only", report.stage)
        self.assertTrue(report.findings)
        blob = report.as_chat_reply()
        self.assertIn("tylko do odczytu", blob)
        self.assertNotIn("gsk_abc", blob)


if __name__ == "__main__":
    unittest.main()
