import unittest
from pathlib import Path

from nexus_ghost.controller import GhostHandController, GhostHandError
from nexus_ghost.chat_integration import handle_possible_repair


class GhostHandTests(unittest.TestCase):
    def setUp(self):
        self.ctrl = GhostHandController(Path("."))

    def test_detects_polish_repair_request(self):
        self.assertTrue(self.ctrl.is_repair_request("NEXUS, napraw błąd w czacie"))
        self.assertTrue(self.ctrl.is_repair_request("napraw to"))

    def test_ignores_normal_message(self):
        self.assertFalse(self.ctrl.is_repair_request("Cześć, jak się masz?"))

    def test_collect_diagnostics_returns_real_data(self):
        diag = self.ctrl.collect_diagnostics(logs="Traceback example")
        self.assertTrue(diag["logs_provided"])
        self.assertIn("git_status", diag)

    def test_analyze_requires_confirmation(self):
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan("napraw błąd", diag)
        self.assertTrue(plan["requires_confirmation"])
        self.assertIsNotNone(self.ctrl.pending_confirmation)

    def test_apply_without_confirmation_raises(self):
        with self.assertRaises(GhostHandError):
            self.ctrl.apply_patch_in_worktree("dummy patch")

    def test_chat_integration_detects_repair(self):
        result = handle_possible_repair("NEXUS, napraw błąd", self.ctrl)
        self.assertIsNotNone(result)
        self.assertTrue(result["ghost_hand"])
        self.assertEqual(result["status"], "plan_ready")

    def test_chat_integration_ignores_normal(self):
        result = handle_possible_repair("Jak działa historia?", self.ctrl)
        self.assertIsNone(result)

    def test_report_after_operations(self):
        self.ctrl.collect_diagnostics()
        report = self.ctrl.report()
        self.assertGreaterEqual(len(report["operations"]), 1)
        self.assertIn("Main", report["note"])
