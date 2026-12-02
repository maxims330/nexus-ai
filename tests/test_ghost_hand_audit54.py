import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from nexus_ghost.sessions import get_session_manager
from nexus_ghost.controller import GhostHandController, GhostHandError
from nexus_ghost.store import GhostHandStore


class Audit54Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-54-"))
        self.db = self.tmp / "ghost.db"
        os.environ["NEXUS_GHOST_DB_PATH"] = str(self.db)
        import nexus_ghost.sessions as sm
        sm._session_manager = None

    def _make_repo(self) -> Path:
        repo = self.tmp / "repo"
        repo.mkdir()
        subprocess.run(["git", "init", "-b", "feature/nexus-models-ghost-hand"], cwd=repo, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=repo, check=True)
        (repo / "README.md").write_text("hello\n")
        subprocess.run(["git", "add", "README.md"], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=repo, check=True)
        return repo

    def test_rate_limit_distinct_client_addresses(self):
        sm = get_session_manager(self.db)
        for _ in range(10):
            sm.issue_token(client_ip="10.0.0.1")
        with self.assertRaises(RuntimeError):
            sm.issue_token(client_ip="10.0.0.1")
        token_b = sm.issue_token(client_ip="10.0.0.2")
        self.assertTrue(token_b)
        self.assertIsNotNone(sm.validate(token_b))

    def test_create_worktree_handles_oserror(self):
        repo = self._make_repo()
        store = GhostHandStore(self.db)
        session = "a" * 64
        ctrl = GhostHandController(repo, session, store)

        diag = ctrl.collect_diagnostics()
        plan = ctrl.analyze_and_plan("napraw", diag)
        self.assertTrue(ctrl.confirm_plan(plan["plan_id"]))

        # Only the worktree add call raises OSError
        original_run = subprocess.run

        def selective_run(args, **kwargs):
            if isinstance(args, list) and "worktree" in args and "add" in args:
                raise OSError("simulated worktree os error")
            return original_run(args, **kwargs)

        with patch("subprocess.run", side_effect=selective_run):
            with self.assertRaises(GhostHandError) as cm:
                ctrl.create_isolated_worktree("ghost-oserr")
            self.assertIn("simulated worktree os error", str(cm.exception))

        # The temp dir created inside create_isolated_worktree should have been cleaned
        # We cannot easily capture the exact path, but we verify no unhandled exception
        # and that history records the failure.
        self.assertTrue(any(h.get("action") == "worktree_failed" for h in ctrl.history))

    def test_apply_patch_handles_oserror(self):
        repo = self._make_repo()
        store = GhostHandStore(self.db)
        session = "b" * 64
        ctrl = GhostHandController(repo, session, store)

        diag = ctrl.collect_diagnostics()
        plan = ctrl.analyze_and_plan("napraw", diag)
        self.assertTrue(ctrl.confirm_plan(plan["plan_id"]))
        wt = ctrl.create_isolated_worktree("ghost-apply")
        self.assertTrue(wt.exists())

        call_count = {"n": 0}
        original_run = subprocess.run

        def selective_run(args, **kwargs):
            if isinstance(args, list) and "apply" in args:
                call_count["n"] += 1
                if "--check" in args:
                    # First call (check) succeeds
                    return MagicMock(returncode=0, stdout="", stderr="")
                else:
                    # Second call (actual apply) raises OSError
                    raise OSError("simulated apply os error")
            return original_run(args, **kwargs)

        with patch("subprocess.run", side_effect=selective_run):
            result = ctrl.apply_patch_in_worktree("dummy patch text", plan["plan_id"])

        self.assertFalse(result)
        self.assertTrue(any(h.get("action") == "patch_failed" for h in ctrl.history))
        self.assertGreaterEqual(call_count["n"], 1)
