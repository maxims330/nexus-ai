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

    def test_detached_head_resolves_only_to_allowlisted_containing_branch(self):
        responses = iter([
            "HEAD",
            "  origin/feature/nexus-models-ghost-hand",
        ])
        self.ctrl._run_git = lambda args: next(responses)
        self.assertEqual(
            self.ctrl._check_base_branch(),
            "feature/nexus-models-ghost-hand",
        )

    def test_detached_head_without_allowlisted_branch_is_rejected(self):
        responses = iter(["HEAD", "  origin/main"])
        self.ctrl._run_git = lambda args: next(responses)
        with self.assertRaises(GhostHandError):
            self.ctrl._check_base_branch()

    def test_detached_head_with_ambiguous_allowed_branches_is_rejected(self):
        responses = iter([
            "HEAD",
            "  origin/feature/nexus-models-ghost-hand\n  origin/feature/nexus-ui-redesign-phase1",
        ])
        self.ctrl._run_git = lambda args: next(responses)
        with self.assertRaises(GhostHandError):
            self.ctrl._check_base_branch()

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

    def test_chat_integration_ignores_confirmation_word_in_normal_sentence(self):
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan("napraw błąd", diag)
        result = handle_ghost_hand_message(
            f"Przygotuj audyt potwierdzonego problemu, plan_id: {plan['plan_id']}",
            self.ctrl,
        )
        self.assertIsNone(result)
        self.assertEqual(self.ctrl.pending_plan["plan_id"], plan["plan_id"])
        self.assertFalse(self.ctrl.pending_plan.get("consumed", False))

    def test_chat_integration_requires_explicit_confirmation_syntax(self):
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan("napraw błąd", diag)
        result = handle_ghost_hand_message(
            f"potwierdź plan_id: {plan['plan_id']}", self.ctrl
        )
        # The confirmation is recognized; worktree setup may fail in this test
        # because this fixture is not a Git worktree. The key invariant is that
        # unrelated prose above never enters this execution path.
        self.assertIsNotNone(result)
        self.assertEqual(result.get("plan_id"), plan["plan_id"])

    def test_chat_integration_ignores_normal(self):
        result = handle_ghost_hand_message("Jak działa historia?", self.ctrl)
        self.assertIsNone(result)

    def test_report_after_operations(self):
        self.ctrl.collect_diagnostics()
        report = self.ctrl.report()
        self.assertGreaterEqual(len(report["operations"]), 1)
        self.assertIn("attempts_used", report)

    def test_detects_feature_requests(self):
        self.assertTrue(self.ctrl.is_feature_request("NEXUS, dodaj funkcję eksportu rozmów"))
        self.assertTrue(self.ctrl.is_feature_request("Zaimplementuj moduł automatycznej naprawy"))
        self.assertFalse(self.ctrl.is_feature_request("Dodaj mleko do listy zakupów"))

    def test_classifies_feature_plan_and_keeps_confirmation_gate(self):
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan(
            "NEXUS, dodaj funkcję eksportu rozmów", diag, request_type="feature"
        )
        self.assertEqual(plan["request_type"], "feature")
        self.assertTrue(plan["requires_confirmation"])
        self.assertIn("Implement the requested feature", plan["proposed_changes"][1])

    def test_chat_integration_detects_feature_request(self):
        result = handle_ghost_hand_message("NEXUS, dodaj funkcję eksportu rozmów", self.ctrl)
        self.assertIsNotNone(result)
        self.assertTrue(result["ghost_hand"])
        self.assertEqual(result["status"], "awaiting_confirmation")
        self.assertEqual(result["request_type"], "feature")
        self.assertIn("PLAN IMPLEMENTACJI FUNKCJI", result["message"])
        self.assertEqual(self.ctrl.pending_plan["request_type"], "feature")
        self.assertFalse(self.ctrl.is_confirmed_for(result["plan_id"]))
