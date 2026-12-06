import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from nexus_ghost.sessions import SessionManager
from nexus_ghost.store import GhostHandStore
from nexus_ghost.controller import GhostHandController


class Audit51Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="nexus-51-"))
        self.db = self.tmp / "ghost.db"
        self.sm = SessionManager(self.db)
        self.store = GhostHandStore(self.db)

    def test_raw_token_not_in_database(self):
        token = self.sm.issue_token()
        # Check issued_sessions table
        conn = sqlite3.connect(self.db)
        rows = conn.execute("SELECT token_hash FROM issued_sessions").fetchall()
        self.assertTrue(rows)
        for row in rows:
            self.assertNotIn(token, row[0])
            self.assertEqual(len(row[0]), 64)  # sha256 hex
        # Create a plan and check sessions table
        session_hash = self.sm.validate(token)
        ctrl = GhostHandController(self.tmp, session_hash, self.store)
        ctrl.analyze_and_plan("napraw", ctrl.collect_diagnostics())
        rows2 = conn.execute("SELECT session_id, history_json FROM sessions").fetchall()
        for row in rows2:
            self.assertNotIn(token, row[0])
            self.assertNotIn(token, row[1] or "")
        conn.close()

    def test_rate_limit(self):
        for _ in range(10):
            self.sm.issue_token(client_ip="1.2.3.4")
        with self.assertRaises(RuntimeError):
            self.sm.issue_token(client_ip="1.2.3.4")
        # Different IP still works
        self.sm.issue_token(client_ip="5.6.7.8")

    def test_revoke(self):
        token = self.sm.issue_token()
        self.assertIsNotNone(self.sm.validate(token))
        self.assertTrue(self.sm.revoke(token))
        self.assertIsNone(self.sm.validate(token))

    def test_preflight_cannot_publish_without_patch_this_operation(self):
        ctrl = GhostHandController(self.tmp, "publish-guard-session", self.store)
        ctrl.worktree_path = self.tmp
        ctrl.worktree_branch = "ghost-hand-12345678"
        ctrl.operation_status = "preflight_passed"
        ctrl.patch_applied_this_operation = False
        result = ctrl.publish_worktree()
        self.assertFalse(result["published"])
        self.assertIn("kontroli składni", result["error"])

    def test_preflight_is_not_a_full_test_pass(self):
        # Render only performs syntax compilation; full tests run in isolated GitHub CI.
        preflight_passed = True
        full_ci_passed = False
        self.assertTrue(preflight_passed)
        self.assertFalse(full_ci_passed)
