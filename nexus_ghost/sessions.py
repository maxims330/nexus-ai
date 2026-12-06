"""Expiring server-side Ghost Hand session tokens.

This module is storage-agnostic but does not choose a production database path.
The caller must supply a durable database location before exposing session routes.
Only token hashes are persisted.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Optional


ABSOLUTE_TTL_SECONDS = 12 * 60 * 60
IDLE_TTL_SECONDS = 30 * 60
ISSUE_LIMIT_PER_MINUTE = 10
MAX_TRACKED_CLIENTS = 4096


class SessionManager:
    def __init__(
        self,
        db_path: Path,
        *,
        absolute_ttl_seconds: int = ABSOLUTE_TTL_SECONDS,
        idle_ttl_seconds: int = IDLE_TTL_SECONDS,
    ):
        if absolute_ttl_seconds <= 0 or idle_ttl_seconds <= 0:
            raise ValueError("Session TTL values must be positive")
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.absolute_ttl_seconds = int(absolute_ttl_seconds)
        self.idle_ttl_seconds = int(idle_ttl_seconds)
        self._lock = threading.Lock()
        self._issue_times: dict[str, list[float]] = {}
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._lock:
            with self._conn() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS issued_sessions_v2 (
                        token_hash TEXT PRIMARY KEY,
                        created_at REAL NOT NULL,
                        last_used_at REAL NOT NULL,
                        expires_at REAL NOT NULL,
                        revoked INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_ghost_sessions_expiry "
                    "ON issued_sessions_v2(expires_at)"
                )
                conn.commit()

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def issue_token(self, client_ip: str = "unknown") -> str:
        now = time.time()
        client = (client_ip or "unknown")[:128]
        with self._lock:
            if len(self._issue_times) >= MAX_TRACKED_CLIENTS:
                self._issue_times = {
                    key: values for key, values in self._issue_times.items()
                    if values and now - values[-1] < 60
                }
            times = self._issue_times.setdefault(client, [])
            times[:] = [stamp for stamp in times if now - stamp < 60]
            if len(times) >= ISSUE_LIMIT_PER_MINUTE:
                raise RuntimeError("Rate limit exceeded for session issuance")
            times.append(now)

            token = secrets.token_urlsafe(32)
            with self._conn() as conn:
                conn.execute(
                    """
                    INSERT INTO issued_sessions_v2
                        (token_hash, created_at, last_used_at, expires_at, revoked)
                    VALUES (?, ?, ?, ?, 0)
                    """,
                    (
                        self._hash(token),
                        now,
                        now,
                        now + self.absolute_ttl_seconds,
                    ),
                )
                conn.commit()
        return token

    def validate(self, token: str) -> Optional[str]:
        if not isinstance(token, str) or len(token) < 32 or len(token) > 256:
            return None
        token_hash = self._hash(token)
        now = time.time()
        with self._lock:
            with self._conn() as conn:
                row = conn.execute(
                    """
                    SELECT created_at, last_used_at, expires_at, revoked
                    FROM issued_sessions_v2 WHERE token_hash = ?
                    """,
                    (token_hash,),
                ).fetchone()
                if not row or row["revoked"]:
                    return None
                absolute_expired = now >= float(row["expires_at"])
                idle_expired = now - float(row["last_used_at"]) >= self.idle_ttl_seconds
                if absolute_expired or idle_expired:
                    conn.execute(
                        "DELETE FROM issued_sessions_v2 WHERE token_hash = ?",
                        (token_hash,),
                    )
                    conn.commit()
                    return None
                conn.execute(
                    "UPDATE issued_sessions_v2 SET last_used_at = ? WHERE token_hash = ?",
                    (now, token_hash),
                )
                conn.commit()
        return token_hash

    def revoke(self, token: str) -> bool:
        if not isinstance(token, str) or len(token) < 32 or len(token) > 256:
            return False
        with self._lock:
            with self._conn() as conn:
                cur = conn.execute(
                    "UPDATE issued_sessions_v2 SET revoked = 1 WHERE token_hash = ?",
                    (self._hash(token),),
                )
                conn.commit()
                return cur.rowcount > 0

    def cleanup_expired(self) -> int:
        now = time.time()
        idle_cutoff = now - self.idle_ttl_seconds
        with self._lock:
            with self._conn() as conn:
                cur = conn.execute(
                    """
                    DELETE FROM issued_sessions_v2
                    WHERE expires_at <= ? OR last_used_at <= ?
                    """,
                    (now, idle_cutoff),
                )
                conn.commit()
                return cur.rowcount


_session_manager = None
_sm_lock = threading.Lock()


def get_session_manager(db_path: Path) -> SessionManager:
    """Return a process-wide manager; caller owns durability of db_path."""
    global _session_manager
    resolved = Path(db_path)
    with _sm_lock:
        if _session_manager is None or _session_manager.db_path != resolved:
            _session_manager = SessionManager(resolved)
        return _session_manager
