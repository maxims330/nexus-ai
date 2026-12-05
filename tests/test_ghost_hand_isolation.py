import subprocess
import tempfile
import unittest
from pathlib import Path

from nexus_ghost.controller import GhostHandController, GhostHandError
from nexus_ghost.store import GhostHandStore
from nexus_ghost.chat_integration import handle_ghost_hand_message_sync as handle_ghost_hand_message


class GhostHandIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-test-repo-"))
        subprocess.run(["git", "init", "-b", "feature/nexus-models-ghost-hand"], cwd=self.tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=self.tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=self.tmp, check=True, capture_output=True)
        (self.tmp / "README.md").write_text("test\n", encoding="utf-8")
        subprocess.run(["git", "add", "README.md"], cwd=self.tmp, check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.tmp, check=True, capture_output=True)
        self.store = GhostHandStore(self.tmp / "ghost.db")
        self.ctrl = GhostHandController(self.tmp, "iso-session", self.store)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_detect_and_plan(self):
        self.assertTrue(self.ctrl.is_repair_request("NEXUS, napraw błąd"))
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan("napraw błąd", diag)
        self.assertIn("plan_id", plan)
        self.assertFalse(self.ctrl.is_confirmed_for(plan["plan_id"]))

    def test_reject_without_confirmation(self):
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan("napraw", diag)
        self.assertFalse(self.ctrl.confirm_plan("wrong-id"))
        with self.assertRaises(GhostHandError):
            self.ctrl.create_isolated_worktree("ghost-test")

    def test_render_detached_checkout_uses_verified_deploy_metadata(self):
        import os
        from unittest.mock import patch

        head = self.ctrl._run_git(["rev-parse", "HEAD"]).strip()
        subprocess.run(["git", "checkout", "--detach"], cwd=self.tmp, check=True, capture_output=True)
        with patch.dict(os.environ, {
            "RENDER_GIT_BRANCH": "feature/nexus-models-ghost-hand",
            "RENDER_GIT_COMMIT": head,
        }):
            self.assertEqual(
                self.ctrl._check_base_branch(),
                "feature/nexus-models-ghost-hand",
            )

    def test_render_deploy_commit_mismatch_is_rejected(self):
        import os
        from unittest.mock import patch

        subprocess.run(["git", "checkout", "--detach"], cwd=self.tmp, check=True, capture_output=True)
        with patch.dict(os.environ, {
            "RENDER_GIT_BRANCH": "feature/nexus-models-ghost-hand",
            "RENDER_GIT_COMMIT": "0" * 40,
        }):
            with self.assertRaises(GhostHandError):
                self.ctrl._check_base_branch()

    def test_confirm_and_create_worktree(self):
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan("napraw", diag)
        self.assertTrue(self.ctrl.confirm_plan(plan["plan_id"]))
        wt = self.ctrl.create_isolated_worktree("ghost-hand-test")
        self.assertTrue(wt.exists())
        self.assertEqual(self.ctrl.attempts, 1)

    def test_stale_confirmation_rejected(self):
        diag = self.ctrl.collect_diagnostics()
        plan1 = self.ctrl.analyze_and_plan("first", diag)
        self.ctrl.confirm_plan(plan1["plan_id"])
        plan2 = self.ctrl.analyze_and_plan("second", diag)
        self.assertFalse(self.ctrl.is_confirmed_for(plan1["plan_id"]))
        self.assertFalse(self.ctrl.confirm_plan(plan1["plan_id"]))

    def test_attempt_limit(self):
        diag = self.ctrl.collect_diagnostics()
        for i in range(3):
            plan = self.ctrl.analyze_and_plan(f"try {i}", diag)
            self.assertTrue(self.ctrl.confirm_plan(plan["plan_id"]))
            self.ctrl.create_isolated_worktree(f"ghost-{i}")
            self.ctrl.rollback()
        plan = self.ctrl.analyze_and_plan("fourth", diag)
        self.assertTrue(self.ctrl.confirm_plan(plan["plan_id"]))
        with self.assertRaises(GhostHandError):
            self.ctrl.create_isolated_worktree("ghost-fourth")

    def test_chat_integration(self):
        result = handle_ghost_hand_message("NEXUS, napraw błąd", self.ctrl)
        self.assertIsNotNone(result)
        self.assertTrue(result["ghost_hand"])
        self.assertIn("plan_id", result)

    def test_rollback_cleans(self):
        diag = self.ctrl.collect_diagnostics()
        plan = self.ctrl.analyze_and_plan("napraw", diag)
        self.ctrl.confirm_plan(plan["plan_id"])
        wt = self.ctrl.create_isolated_worktree("ghost-rollback")
        self.ctrl.rollback()
        self.assertFalse(wt.exists())
        self.assertIsNone(self.ctrl.worktree_path)
