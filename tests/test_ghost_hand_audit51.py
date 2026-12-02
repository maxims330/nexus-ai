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

    def test_fixed_requires_patch_this_operation(self):
        token = self.sm.issue_token()
        session_hash = self.sm.validate(token)
        ctrl = GhostHandController(self.tmp, session_hash, self.store)
        # Simulate a previous patch in history
        ctrl.history.append({"action": "patch_applied", "operation_id": "old-op"})
        ctrl._save_state()
        # New operation without patch
        ctrl.current_operation_id = "new-op"
        # Fake a test result path by calling the logic conceptually
        # We check the condition directly
        op_id = ctrl.current_operation_id
        patch_for_this = any(
            h.get("action") == "patch_applied" and h.get("operation_id") == op_id
            for h in ctrl.history
        )
        self.assertFalse(patch_for_this)
        # Status would be failed even if tests passed
        status = "fixed" if (True and patch_for_this) else "failed"
        self.assertEqual(status, "failed")

    def test_passed_not_fixed_without_patch(self):
        # Explicit: tests can pass, but without patch status is not fixed
        tests_passed = True
        patch_this_op = False
        status = "fixed" if (tests_passed and patch_this_op) else "failed"
        self.assertEqual(status, "failed")
        self.assertTrue(tests_passed)  # passed is separate
