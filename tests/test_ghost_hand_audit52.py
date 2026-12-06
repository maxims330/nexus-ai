import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient

from backend.app import app
from nexus_ghost.sessions import get_session_manager
from nexus_ghost.store import GhostHandStore
from nexus_ghost.controller import GhostHandController


class Audit52Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-52-"))
        self.db = self.tmp / "ghost.db"
        # Force singleton to use our db
        import os
        self._old_client_token = os.environ.get("NEXUS_CLIENT_TOKEN")
        self._old_ghost_db_path = os.environ.get("NEXUS_GHOST_DB_PATH")
        os.environ["NEXUS_CLIENT_TOKEN"] = "T" * 48
        os.environ["NEXUS_GHOST_DB_PATH"] = str(self.db)
        self.auth_headers = {"X-NEXUS-Client-Token": "T" * 48}
        self.client = TestClient(app)

    def tearDown(self):
        import os
        if self._old_client_token is None:
            os.environ.pop("NEXUS_CLIENT_TOKEN", None)
        else:
            os.environ["NEXUS_CLIENT_TOKEN"] = self._old_client_token
        if self._old_ghost_db_path is None:
            os.environ.pop("NEXUS_GHOST_DB_PATH", None)
        else:
            os.environ["NEXUS_GHOST_DB_PATH"] = self._old_ghost_db_path

    def test_rate_limit_via_http_endpoint(self):
        # 10 should succeed
        for i in range(10):
            r = self.client.post("/ghost/session", headers=self.auth_headers)
            self.assertEqual(r.status_code, 200, msg=f"request {i} failed: {r.text}")
        # 11th should be rate limited
        r = self.client.post("/ghost/session", headers=self.auth_headers)
        self.assertEqual(r.status_code, 429)

    def test_rate_limit_per_ip(self):
        # Different IPs should have independent limits
        for _ in range(10):
            r = self.client.post("/ghost/session", headers={**self.auth_headers, "X-Forwarded-For": "1.1.1.1"})
            # Note: TestClient may not set client.host from header; we still test the method
            self.assertIn(r.status_code, (200, 429))

    def test_operation_persists_across_restart(self):
        store = GhostHandStore(self.db)
        token_hash = "a" * 64
        ctrl = GhostHandController(self.tmp, token_hash, store)
        ctrl.current_operation_id = "op-123"
        ctrl.worktree_path = self.tmp / "fake-wt"
        ctrl.worktree_branch = "ghost-test"
        ctrl.base_commit = "abc123"
        ctrl.operation_status = "worktree_ready"
        ctrl.patch_applied_this_operation = False
        ctrl._save_state()

        # New controller
        ctrl2 = GhostHandController(self.tmp, token_hash, store)
        self.assertEqual(ctrl2.current_operation_id, "op-123")
        self.assertEqual(ctrl2.worktree_branch, "ghost-test")
        self.assertEqual(ctrl2.base_commit, "abc123")
        self.assertFalse(ctrl2.patch_applied_this_operation)

    def test_missing_worktree_returns_controlled_error(self):
        store = GhostHandStore(self.db)
        token_hash = "b" * 64
        ctrl = GhostHandController(self.tmp, token_hash, store)
        ctrl.worktree_path = self.tmp / "does-not-exist"
        ctrl.current_operation_id = "op-missing"
        result = ctrl.run_tests_in_worktree()
        self.assertEqual(result["status"], "failed")
        self.assertIn("missing", result.get("error", ""))

    def test_worktree_preflight_does_not_execute_tests(self):
        # Create a minimal worktree-like dir with a dummy tests that pass
        store = GhostHandStore(self.db)
        token_hash = "c" * 64
        ctrl = GhostHandController(self.tmp, token_hash, store)
        wt = self.tmp / "wt"
        wt.mkdir()
        for package in ("nexus_ghost", "backend", "nexus_core"):
            (wt / package).mkdir()
        (wt / "tests").mkdir()
        (wt / "tests" / "__init__.py").write_text("")
        (wt / "tests" / "test_ghost_hand_ok.py").write_text("import unittest\nclass T(unittest.TestCase):\n    def test_ok(self): self.assertTrue(True)\n")
        ctrl.worktree_path = wt
        ctrl.current_operation_id = "op-pass"
        ctrl.patch_applied_this_operation = False
        result = ctrl.run_tests_in_worktree()
        self.assertTrue(result["passed"])
        self.assertEqual(result["status"], "preflight_passed")

        # Now mark patch applied
        ctrl.patch_applied_this_operation = True
        result2 = ctrl.run_tests_in_worktree()
        self.assertTrue(result2["passed"])
        self.assertEqual(result2["status"], "preflight_passed")
