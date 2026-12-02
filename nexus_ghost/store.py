"""SQLite-backed persistent store for Ghost Hand state.

Survives process restarts. Thread-safe via connection-per-call or lock.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path
from typing import Any, Dict, Optional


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

    def _init_db(self) -> None:
        with self._lock:
            with self._conn() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS sessions (
                        session_id TEXT PRIMARY KEY,
                        attempts INTEGER NOT NULL DEFAULT 0,
                        pending_plan_json TEXT,
                        confirmed_plan_id TEXT,
                        history_json TEXT NOT NULL DEFAULT '[]',
                        updated_at TEXT DEFAULT (datetime('now'))
                    )
                """)
                conn.commit()

    def load(self, session_id: str) -> Dict[str, Any]:
        with self._lock:
            with self._conn() as conn:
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
                return {
                    "attempts": row["attempts"],
                    "pending_plan": json.loads(row["pending_plan_json"]) if row["pending_plan_json"] else None,
                    "confirmed_plan_id": row["confirmed_plan_id"],
                    "history": json.loads(row["history_json"] or "[]"),
                }

    def save(
        self,
        session_id: str,
        attempts: int,
        pending_plan: Optional[Dict],
        confirmed_plan_id: Optional[str],
        history: list,
    ) -> None:
        with self._lock:
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT INTO sessions (session_id, attempts, pending_plan_json, confirmed_plan_id, history_json)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET
                        attempts = excluded.attempts,
                        pending_plan_json = excluded.pending_plan_json,
                        confirmed_plan_id = excluded.confirmed_plan_id,
                        history_json = excluded.history_json,
                        updated_at = datetime('now')
                    """,
                    (
                        session_id,
                        attempts,
                        json.dumps(pending_plan) if pending_plan else None,
                        confirmed_plan_id,
                        json.dumps(history[-50:]),  # keep last 50 entries
                    ),
                )
                conn.commit()

    def delete(self, session_id: str) -> None:
        with self._lock:
            with self._conn() as conn:
                conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
                conn.commit()
