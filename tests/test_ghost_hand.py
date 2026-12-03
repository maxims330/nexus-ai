import tempfile
import unittest
from pathlib import Path

from nexus_ghost.controller import GhostHandController, GhostHandError
from nexus_ghost.store import GhostHandStore
from nexus_ghost.chat_integration import handle_ghost_hand_message_sync as handle_ghost_hand_message


class GhostHandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.store = GhostHandStore(self.tmp / "t.db")
        self.ctrl = GhostHandController(Path("."), "test-session", self.store)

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
        self.assertIsNotNone(self.ctrl.pending_plan)
        self.assertFalse(self.ctrl.is_confirmed_for(plan["plan_id"]))

    def test_apply_without_confirmation_returns_false(self):
        result = self.ctrl.apply_patch_in_worktree("dummy patch", "nonexistent")
        self.assertFalse(result)

    def test_chat_integration_detects_repair(self):
        result = handle_ghost_hand_message("NEXUS, napraw błąd", self.ctrl)
        self.assertIsNotNone(result)
        self.assertTrue(result["ghost_hand"])
        self.assertEqual(result["status"], "awaiting_confirmation")
        self.assertIn("plan_id", result)
        self.assertIn("RAPORT DIAGNOSTYCZNY", result["message"])
        self.assertFalse(self.ctrl.is_confirmed_for(result["plan_id"]))

    def test_chat_integration_ignores_normal(self):
        result = handle_ghost_hand_message("Jak działa historia?", self.ctrl)
        self.assertIsNone(result)

    def test_report_after_operations(self):
        self.ctrl.collect_diagnostics()
        report = self.ctrl.report()
        self.assertGreaterEqual(len(report["operations"]), 1)
        self.assertIn("attempts_used", report)
