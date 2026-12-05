"""SQLite-backed persistent store for Ghost Hand state.

Survives process restarts. Thread-safe via connection-per-call or lock.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
import threading
from pathlib import Path
from typing import Any, Dict, Iterator, Optional


class GhostHandStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    @contextmanager
    def _connection(self) -> Iterator[sqlite3.Connection]:
        conn = self._conn()
        try:
            with conn:
                yield conn
        finally:
            conn.close()

    @staticmethod
    def _decode_json(value: Optional[str], default: Any) -> Any:
        if not value:
            return default
        try:
            return json.loads(value)
        except (TypeError, ValueError):
            return default

    def _init_db(self) -> None:
        with self._lock:
            with self._connection() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS sessions (
                        session_id TEXT PRIMARY KEY,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        pending_plan_json TEXT,
                        confirmed_plan_id TEXT,
                        history_json TEXT NOT NULL DEFAULT '[]',
                        operation_json TEXT,
                        updated_at TEXT DEFAULT (datetime('now'))
                    )
                """)
                conn.commit()

    def load(self, session_id: str) -> Dict[str, Any]:
        with self._lock:
            with self._connection() as conn:
                row = conn.execute(
                    "SELECT * FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if not row:
                    return {
                        "attempts": 0,
                        "pending_plan": None,
                        "confirmed_plan_id": None,
                        "history": [],
                    }
                pending_plan = self._decode_json(row["pending_plan_json"], None)
                history = self._decode_json(row["history_json"], [])
                operation = self._decode_json(row["operation_json"], None)
                return {
                    "attempts": row["attempts"],
                    "pending_plan": pending_plan if isinstance(pending_plan, dict) else None,
                    "confirmed_plan_id": row["confirmed_plan_id"],
                    "history": history if isinstance(history, list) else [],
                    "operation": operation if isinstance(operation, dict) else None,
                }

    def save(
        self,
        session_id: str,
        attempts: int,
        pending_plan: Optional[Dict],
        confirmed_plan_id: Optional[str],
        history: list,
        operation: Optional[Dict] = None,
    ) -> None:
        with self._lock:
            with self._connection() as conn:
                conn.execute(
                    """
                    INSERT INTO sessions (session_id, attempts, pending_plan_json, confirmed_plan_id, history_json, operation_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        attempts = excluded.attempts,
                        pending_plan_json = excluded.pending_plan_json,
                        confirmed_plan_id = excluded.confirmed_plan_id,
                        history_json = excluded.history_json,
                        operation_json = excluded.operation_json,
                        updated_at = datetime('now')
                    """,
                    (
                        session_id,
                        attempts,
                        json.dumps(pending_plan) if pending_plan else None,
                        confirmed_plan_id,
                        json.dumps(history[-50:]),  # keep last 50 entries
                        json.dumps(operation) if operation else None,
                    ),
                )
                conn.commit()


    def atomic_confirm_plan(self, session_id: str, plan_id: str) -> bool:
        """Record explicit consent without consuming it before setup succeeds."""
        with self._lock:
            with self._connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT pending_plan_json, confirmed_plan_id FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if not row or not row["pending_plan_json"]:
                    conn.rollback()
                    return False
                plan = self._decode_json(row["pending_plan_json"], None)
                if not isinstance(plan, dict):
                    conn.rollback()
                    return False
                if (plan.get("plan_id") != plan_id or plan.get("session_id") != session_id
                        or plan.get("confirmed") or plan.get("consumed")):
                    conn.rollback()
                    return False
                plan["confirmed"] = True
                plan["status"] = "confirmed"
                conn.execute(
                    """UPDATE sessions SET confirmed_plan_id = ?, pending_plan_json = ?,
                       updated_at = datetime('now') WHERE session_id = ?""",
                    (plan_id, json.dumps(plan), session_id),
                )
                conn.commit()
                return True

    def atomic_consume_confirmation(self, session_id: str, plan_id: str) -> bool:
        """Consume consent only when execution is about to begin."""
        with self._lock:
            with self._connection() as conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT pending_plan_json, confirmed_plan_id FROM sessions WHERE session_id = ?",
                    (session_id,),
                ).fetchone()
                if not row or not row["pending_plan_json"] or row["confirmed_plan_id"] != plan_id:
                    conn.rollback()
                    return False
                plan = self._decode_json(row["pending_plan_json"], None)
                if not isinstance(plan, dict):
                    conn.rollback()
                    return False
                if (plan.get("plan_id") != plan_id or plan.get("session_id") != session_id
                        or not plan.get("confirmed") or plan.get("consumed")):
                    conn.rollback()
                    return False
                plan["consumed"] = True
                plan["status"] = "consumed"
                conn.execute(
                    """UPDATE sessions SET pending_plan_json = ?, updated_at = datetime('now')
                       WHERE session_id = ?""",
                    (json.dumps(plan), session_id),
                )
                conn.commit()
                return True

    def delete(self, session_id: str) -> None:
        with self._lock:
            with self._connection() as conn:
                conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
                conn.commit()
