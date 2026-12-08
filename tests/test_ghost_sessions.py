import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus_ghost.sessions import SessionManager


class SessionManagerTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.db = Path(self.temp.name) / "sessions.sqlite3"
        self.manager = SessionManager(
            self.db,
            absolute_ttl_seconds=100,
            idle_ttl_seconds=30,
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_issue_and_validate_persist_only_token_hash(self):
        with patch("nexus_ghost.sessions.time.time", return_value=1000):
            token = self.manager.issue_token("127.0.0.1")
        with patch("nexus_ghost.sessions.time.time", return_value=1001):
            token_hash = self.manager.validate(token)
        self.assertEqual(token_hash, hashlib.sha256(token.encode()).hexdigest())
        with sqlite3.connect(self.db) as conn:
            rows = conn.execute(
                "SELECT token_hash FROM issued_sessions_v2"
            ).fetchall()
        self.assertEqual(rows, [(hashlib.sha256(token.encode()).hexdigest(),)])
        self.assertNotIn(token, str(rows))

    def test_absolute_expiry_is_enforced(self):
        with patch("nexus_ghost.sessions.time.time", return_value=1000):
            token = self.manager.issue_token()
        with patch("nexus_ghost.sessions.time.time", return_value=1100):
            self.assertIsNone(self.manager.validate(token))

    def test_idle_expiry_is_enforced(self):
        with patch("nexus_ghost.sessions.time.time", return_value=1000):
            token = self.manager.issue_token()
        with patch("nexus_ghost.sessions.time.time", return_value=1029):
            self.assertIsNotNone(self.manager.validate(token))
        with patch("nexus_ghost.sessions.time.time", return_value=1060):
            self.assertIsNone(self.manager.validate(token))

    def test_revoke_and_malformed_tokens_fail_closed(self):
        with patch("nexus_ghost.sessions.time.time", return_value=1000):
            token = self.manager.issue_token()
        self.assertTrue(self.manager.revoke(token))
        with patch("nexus_ghost.sessions.time.time", return_value=1001):
            self.assertIsNone(self.manager.validate(token))
        self.assertIsNone(self.manager.validate(""))
        self.assertIsNone(self.manager.validate("short"))

    def test_cleanup_removes_absolute_and_idle_expired_sessions(self):
        with patch("nexus_ghost.sessions.time.time", return_value=1000):
            first = self.manager.issue_token("first")
            second = self.manager.issue_token("second")
        with patch("nexus_ghost.sessions.time.time", return_value=1031):
            self.assertEqual(self.manager.cleanup_expired(), 2)
            self.assertIsNone(self.manager.validate(first))
            self.assertIsNone(self.manager.validate(second))

    def test_session_issuance_is_rate_limited(self):
        with patch("nexus_ghost.sessions.time.time", return_value=1000):
            for _ in range(10):
                self.manager.issue_token("127.0.0.1")
            with self.assertRaises(RuntimeError):
                self.manager.issue_token("127.0.0.1")


if __name__ == "__main__":
    unittest.main()
