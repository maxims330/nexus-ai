import os
import subprocess
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from pathlib import Path

from nexus_ghost.sessions import SessionManager
from nexus_ghost.store import GhostHandStore
from nexus_ghost.controller import GhostHandController
from nexus_ghost.manager import GhostHandManager


class SecurityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-sec-"))
        self.db = self.tmp / "ghost.db"
        self.sm = SessionManager(self.db)
        self.store = GhostHandStore(self.db)

    def test_issue_and_validate_token(self):
        token = self.sm.issue_token()
        self.assertGreaterEqual(len(token), 32)
        self.assertTrue(self.sm.validate(token))
        self.assertFalse(self.sm.validate("short"))
        self.assertFalse(self.sm.validate("default"))
        self.assertFalse(self.sm.validate(""))

    def test_cannot_guess_or_hijack(self):
        token = self.sm.issue_token()
        self.assertFalse(self.sm.validate(token + "x"))
        replacement = "A" if token[-1] != "A" else "B"
        self.assertFalse(self.sm.validate(token[:-1] + replacement))

    def test_atomic_confirm_single_use(self):
        session = self.sm.issue_token()
        ctrl = GhostHandController(self.tmp, session, self.store)
        plan = ctrl.analyze_and_plan("napraw", ctrl.collect_diagnostics())
        self.assertTrue(ctrl.confirm_plan(plan["plan_id"]))
        # Second confirm of same plan must fail
        self.assertFalse(ctrl.confirm_plan(plan["plan_id"]))

    def test_concurrent_confirm_only_one_succeeds(self):
        session = self.sm.issue_token()
        ctrl = GhostHandController(self.tmp, session, self.store)
        plan = ctrl.analyze_and_plan("napraw", ctrl.collect_diagnostics())
        # Simulate two controllers on same store
        c2 = GhostHandController(self.tmp, session, self.store)
        results = []
        import threading
        def try_confirm():
            results.append(c2.confirm_plan(plan["plan_id"]))
        t1 = threading.Thread(target=try_confirm)
        t2 = threading.Thread(target=lambda: results.append(ctrl.confirm_plan(plan["plan_id"])))
        t1.start(); t2.start()
        t1.join(); t2.join()
        self.assertEqual(sum(results), 1)  # only one success

    def test_persistence_after_restart(self):
        session = self.sm.issue_token()
        c1 = GhostHandController(self.tmp, session, self.store)
        plan = c1.analyze_and_plan("napraw", c1.collect_diagnostics())
        c1.confirm_plan(plan["plan_id"])
        # New manager / controller
        store2 = GhostHandStore(self.db)
        c2 = GhostHandController(self.tmp, session, store2)
        self.assertEqual(c2.confirmed_plan_id, plan["plan_id"])

    def test_worktree_preflight_compiles_without_running_tests(self):
        wt = self.tmp / "worktree"
        (wt / "tests").mkdir(parents=True)
        (wt / "tests" / "test_ghost_hand_safe.py").write_text(
            "import unittest\\nclass T(unittest.TestCase):\\n    def test_ok(self): self.assertTrue(True)\\n"
        )
        ctrl = GhostHandController(self.tmp, "isolated-test-session", self.store)
        ctrl.worktree_path = wt
        seen = {}
        commands = []

        def fake_run(args, **kwargs):
            commands.append(list(args))
            seen.update(kwargs.get("env") or {})
            return SimpleNamespace(returncode=0, stdout="", stderr="")

        secret_env = {
            "NEXUS_GITHUB_TOKEN": "github-secret",
            "NEXUS_CLIENT_TOKEN": "client-secret",
            "OPENROUTER_API_KEY": "provider-secret",
            "GROQ_API_KEY": "groq-secret",
        }
        with patch.dict(os.environ, secret_env):
            with patch("nexus_ghost.controller.subprocess.run", side_effect=fake_run):
                result = ctrl.run_tests_in_worktree()

        self.assertTrue(result["passed"])
        self.assertEqual(result["status"], "preflight_passed")
        self.assertEqual(len(commands), 1)
        self.assertIn("compileall", commands[0])
        self.assertNotIn("unittest", commands[0])
        for key in secret_env:
            self.assertNotIn(key, seen)
        self.assertNotIn("PYTHONPATH", seen)

    def test_publish_rejects_symlink_escaping_worktree(self):
        repo = self.tmp / "publish-worktree"
        repo.mkdir()
        subprocess.run(["git", "init", "-b", "ghost-hand-12345678"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Test"], cwd=repo, check=True)
        (repo / "nexus_ui").mkdir()
        outside = self.tmp / "outside.txt"
        outside.write_text("outside", encoding="utf-8")
        (repo / "nexus_ui" / "escape").symlink_to(outside)
        ctrl = GhostHandController(self.tmp, "publish-symlink-session", self.store)
        ctrl.worktree_path = repo
        ctrl.worktree_branch = "ghost-hand-12345678"
        ctrl.operation_status = "preflight_passed"
        ctrl.patch_applied_this_operation = True
        with patch.dict(os.environ, {
            "NEXUS_GITHUB_TOKEN": "test-token",
            "NEXUS_GITHUB_REPOSITORY": "maxims330/nexus-ai",
        }):
            result = ctrl.publish_worktree()
        self.assertFalse(result["published"])
        self.assertIn("dowiązanie symboliczne", result["error"])
    def test_manager_uses_env_path(self):
        import os
        os.environ["NEXUS_GHOST_DB_PATH"] = str(self.db)
        mgr = GhostHandManager(self.tmp)
        self.assertEqual(mgr.db_path, self.db)
        os.environ.pop("NEXUS_GHOST_DB_PATH", None)
