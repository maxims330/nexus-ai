"""SQLite-backed persistent store for Ghost Hand state."""
from __future__ import annotations

import contextlib
import json, sqlite3, threading
from pathlib import Path


class GhostHandStore:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init_db()

    def _conn(self):
        # timeout: czekaj na blokade zamiast rzucac "database is locked" od razu.
        # WAL: czytelnicy nie blokuja pisarza (kilka procesow / gunicorn workers).
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=15.0)
        conn.row_factory = sqlite3.Row
        try:
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA busy_timeout=15000")
            conn.execute("PRAGMA synchronous=NORMAL")
        except sqlite3.DatabaseError:
            pass
        return conn

    def _init_db(self):
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                conn.execute("""CREATE TABLE IF NOT EXISTS sessions (
                    session_id TEXT PRIMARY KEY, attempts INTEGER NOT NULL DEFAULT 0,
                    pending_plan_json TEXT, confirmed_plan_id TEXT,
                    history_json TEXT NOT NULL DEFAULT '[]', operation_json TEXT,
                    created_at TEXT NOT NULL DEFAULT (datetime('now')),
                    updated_at TEXT DEFAULT (datetime('now')))""")
                # Add columns for databases created by an older build.
                for ddl in (
                    "ALTER TABLE sessions ADD COLUMN created_at TEXT",
                ):
                    try:
                        conn.execute(ddl)
                    except sqlite3.OperationalError:
                        pass
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_sessions_updated_at ON sessions(updated_at)"
                )
                conn.commit()

    def load(self, session_id):
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                row = conn.execute("SELECT * FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
                if not row:
                    return {"attempts": 0, "pending_plan": None, "confirmed_plan_id": None, "history": []}
                return {"attempts": row["attempts"],
                        "pending_plan": json.loads(row["pending_plan_json"]) if row["pending_plan_json"] else None,
                        "confirmed_plan_id": row["confirmed_plan_id"],
                        "history": json.loads(row["history_json"] or "[]"),
                        "operation": json.loads(row["operation_json"]) if row["operation_json"] else None}

    def save(self, session_id, attempts, pending_plan, confirmed_plan_id, history, operation=None):
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                conn.execute("""INSERT INTO sessions (session_id, attempts, pending_plan_json, confirmed_plan_id, history_json, operation_json)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(session_id) DO UPDATE SET attempts=excluded.attempts,
                    pending_plan_json=excluded.pending_plan_json, confirmed_plan_id=excluded.confirmed_plan_id,
                    history_json=excluded.history_json, operation_json=excluded.operation_json,
                    updated_at=datetime('now')""",
                    (session_id, attempts, json.dumps(pending_plan) if pending_plan else None,
                     confirmed_plan_id, json.dumps(history[-50:]), json.dumps(operation) if operation else None))
                conn.commit()

    def atomic_confirm_plan(self, session_id, plan_id):
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT pending_plan_json, confirmed_plan_id FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
                if not row or not row["pending_plan_json"]:
                    conn.rollback(); return False
                plan = json.loads(row["pending_plan_json"])
                if (plan.get("plan_id") != plan_id or plan.get("session_id") != session_id
                        or plan.get("confirmed") or plan.get("consumed")):
                    conn.rollback(); return False
                plan["confirmed"] = True; plan["status"] = "confirmed"
                conn.execute("UPDATE sessions SET confirmed_plan_id = ?, pending_plan_json = ?, updated_at = datetime('now') WHERE session_id = ?",
                             (plan_id, json.dumps(plan), session_id))
                conn.commit(); return True

    def atomic_consume_confirmation(self, session_id, plan_id):
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute("SELECT pending_plan_json, confirmed_plan_id FROM sessions WHERE session_id = ?", (session_id,)).fetchone()
                if not row or not row["pending_plan_json"] or row["confirmed_plan_id"] != plan_id:
                    conn.rollback(); return False
                plan = json.loads(row["pending_plan_json"])
                if (plan.get("plan_id") != plan_id or plan.get("session_id") != session_id
                        or not plan.get("confirmed") or plan.get("consumed")):
                    conn.rollback(); return False
                plan["consumed"] = True; plan["status"] = "consumed"
                conn.execute("UPDATE sessions SET pending_plan_json = ?, updated_at = datetime('now') WHERE session_id = ?",
                             (json.dumps(plan), session_id))
                conn.commit(); return True

    # Sessions with no activity for this long are candidates for pruning.
    SESSION_TTL_SECONDS = 60 * 60 * 24 * 7  # 7 days

    def prune_stale_sessions(self, ttl_seconds=None):
        """Delete only idle, inactive sessions.

        Never touches a row that still has a pending/confirmed plan, a
        non-finished operation, or work in the last `ttl_seconds`. This is the
        guard that keeps rotation from killing a session the user is using.
        """
        ttl = self.SESSION_TTL_SECONDS if ttl_seconds is None else int(ttl_seconds)
        cutoff = "-{} seconds".format(max(0, ttl))
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                rows = conn.execute(
                    "SELECT session_id, pending_plan_json, operation_json "
                    "FROM sessions WHERE updated_at IS NOT NULL "
                    "AND updated_at < datetime('now', ?)",
                    (cutoff,),
                ).fetchall()
                removed = 0
                for row in rows:
                    if row["pending_plan_json"]:
                        plan = json.loads(row["pending_plan_json"])
                        if not plan.get("consumed"):
                            continue  # awaiting confirmation -> keep
                    if row["operation_json"]:
                        op = json.loads(row["operation_json"])
                        if op.get("status") not in (None, "none", "rolled_back", "published"):
                            continue  # operation in flight -> keep
                    conn.execute(
                        "DELETE FROM sessions WHERE session_id = ?",
                        (row["session_id"],),
                    )
                    removed += 1
                conn.commit()
                return removed

    def delete(self, session_id):
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,)); conn.commit()
