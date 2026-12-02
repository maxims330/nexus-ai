import unittest
from pathlib import Path

from nexus_ghost.controller import GhostHandController


class GhostHandTests(unittest.TestCase):
    def setUp(self):
        self.ctrl = GhostHandController(Path("."))

    def test_detects_polish_repair_request(self):
        self.assertTrue(self.ctrl.is_repair_request("NEXUS, napraw błąd w czacie"))
        self.assertTrue(self.ctrl.is_repair_request("napraw to"))

    def test_ignores_normal_message(self):
        self.assertFalse(self.ctrl.is_repair_request("Cześć, jak się masz?"))

    def test_analyze_produces_plan(self):
        plan = self.ctrl.analyze("napraw błąd", logs="traceback here")
        self.assertTrue(plan["detected"])
        self.assertIn("steps", plan)
        self.assertTrue(plan["logs_present"])

    def test_report_after_analyze(self):
        self.ctrl.analyze("test")
        report = self.ctrl.report()
        self.assertGreaterEqual(len(report["operations"]), 1)
