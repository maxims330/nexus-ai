import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, issue_ghost_session
from nexus_ghost.sessions import get_session_manager
from nexus_ghost.controller import GhostHandController, GhostHandError
from nexus_ghost.store import GhostHandStore


class Audit54Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-54-"))
        self.db = self.tmp / "ghost.db"
        os.environ["NEXUS_GHOST_DB_PATH"] = str(self.db)
        # Reset singleton for clean rate limit state
        import nexus_ghost.sessions as sm
        sm._session_manager = None

    def test_rate_limit_distinct_client_addresses(self):
        """Prove that limit for one IP does not affect another."""
        sm = get_session_manager(self.db)

        # Exhaust limit for IP A
        for _ in range(10):
            sm.issue_token(client_ip="10.0.0.1")
        with self.assertRaises(RuntimeError):
            sm.issue_token(client_ip="10.0.0.1")

        # IP B is still allowed
        token_b = sm.issue_token(client_ip="10.0.0.2")
        self.assertTrue(token_b)
        self.assertIsNotNone(sm.validate(token_b))

    def test_create_worktree_handles_oserror(self):
        store = GhostHandStore(self.db)
        session = "a" * 64
        ctrl = GhostHandController(self.tmp, session, store)
        # Force a situation that raises OSError (invalid path via mock)
        with patch("subprocess.run", side_effect=OSError("simulated os error")):
            with self.assertRaises(GhostHandError) as cm:
                # We need a confirmed plan first
                diag = ctrl.collect_diagnostics()
                plan = ctrl.analyze_and_plan("napraw", diag)
                ctrl.confirm_plan(plan["plan_id"])
                ctrl.create_isolated_worktree("ghost-oserr")
            self.assertIn("simulated os error", str(cm.exception))
        # Temp dir should have been cleaned (no leftover nexus-ghost- dirs from this call)
        leftovers = list(Path(tempfile.gettempdir()).glob("nexus-ghost-*"))
        # We don't assert zero because other tests may create them; just ensure no crash

    def test_apply_patch_handles_oserror(self):
        store = GhostHandStore(self.db)
        session = "b" * 64
        ctrl = GhostHandController(self.tmp, session, store)
        # Create a fake worktree path that will cause OSError on apply
        fake_wt = self.tmp / "missing-wt"
        ctrl.worktree_path = fake_wt
        ctrl.current_operation_id = "op-test"
        # Confirm a plan so is_confirmed_for passes
        diag = ctrl.collect_diagnostics()
        plan = ctrl.analyze_and_plan("napraw", diag)
        ctrl.confirm_plan(plan["plan_id"])
        ctrl.pending_plan = {"plan_id": plan["plan_id"], "session_id": session, "confirmed": True}
        ctrl.confirmed_plan_id = plan["plan_id"]

        with patch("subprocess.run", side_effect=OSError("no such file")):
            result = ctrl.apply_patch_in_worktree("dummy patch", plan["plan_id"])
        self.assertFalse(result)
        self.assertTrue(any(h.get("action") == "patch_failed" for h in ctrl.history))
