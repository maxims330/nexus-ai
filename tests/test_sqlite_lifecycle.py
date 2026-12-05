import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus_ghost.sessions import SessionManager
from nexus_ghost.store import GhostHandStore


class SQLiteLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="nexus-sqlite-lifecycle-"))

    def _assert_connections_closed(self, connections):
        self.assertTrue(connections)
        for connection in connections:
            with self.assertRaises(sqlite3.ProgrammingError):
                connection.execute("SELECT 1")

    def test_ghost_store_closes_every_connection(self):
        original_connect = sqlite3.connect
        connections = []

        def tracked_connect(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            connections.append(connection)
            return connection

        with patch("nexus_ghost.store.sqlite3.connect", side_effect=tracked_connect):
            store = GhostHandStore(self.root / "store.db")
            store.load("session-a")
            store.save("session-a", 0, None, None, [])

        self._assert_connections_closed(connections)

    def test_session_manager_closes_every_connection(self):
        original_connect = sqlite3.connect
        connections = []

        def tracked_connect(*args, **kwargs):
            connection = original_connect(*args, **kwargs)
            connections.append(connection)
            return connection

        with patch("nexus_ghost.sessions.sqlite3.connect", side_effect=tracked_connect):
            manager = SessionManager(self.root / "sessions.db")
            token = manager.issue_token("192.0.2.10")
            self.assertIsNotNone(manager.validate(token))

        self._assert_connections_closed(connections)

    def test_corrupted_persisted_json_does_not_crash_session_load(self):
        store = GhostHandStore(self.root / "corrupt.db")
        with store._connection() as connection:
            connection.execute(
                """
                INSERT INTO sessions
                    (session_id, attempts, pending_plan_json, confirmed_plan_id, history_json, operation_json)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                ("broken-session", 2, "{broken", "plan-id", "{broken", "{broken"),
            )

        state = store.load("broken-session")
        self.assertEqual(state["attempts"], 2)
        self.assertIsNone(state["pending_plan"])
        self.assertEqual(state["history"], [])
        self.assertIsNone(state["operation"])
        self.assertFalse(store.atomic_confirm_plan("broken-session", "plan-id"))
        self.assertFalse(store.atomic_consume_confirmation("broken-session", "plan-id"))

    def test_non_string_session_tokens_are_rejected_safely(self):
        manager = SessionManager(self.root / "tokens.db")
        self.assertIsNone(manager.validate([]))
        self.assertFalse(manager.revoke([]))

    def test_rate_limit_prunes_expired_ip_entries(self):
        manager = SessionManager(self.root / "rate.db")
        now = time.time()
        manager._issue_times = {
            "expired": [now - 120],
            "active": [now - 10],
        }
        manager.issue_token("new-ip")
        self.assertNotIn("expired", manager._issue_times)
        self.assertEqual(manager._issue_times["active"], [now - 10])
        self.assertIn("new-ip", manager._issue_times)


if __name__ == "__main__":
    unittest.main()
