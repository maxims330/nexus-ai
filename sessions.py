"""Server-issued session tokens.

Raw tokens are returned only once. All internal state uses SHA-256 hashes.
Rate limiting and revocation are supported.
"""

from __future__ import annotations

import hashlib
import secrets
import contextlib
import sqlite3
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class SessionManager:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # Simple in-memory rate limit: ip -> list of timestamps
        self._issue_times: dict[str, list[float]] = {}
        self._init()

    def _prune_rate_limit_state(self, now: float) -> None:
        """Drop IP buckets that have gone quiet; the map is otherwise unbounded."""
        with self._lock:
            for ip in list(self._issue_times.keys()):
                kept = [t for t in self._issue_times[ip] if now - t < 60]
                if kept:
                    self._issue_times[ip] = kept
                else:
                    self._issue_times.pop(ip, None)

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS issued_sessions (
                        token_hash TEXT PRIMARY KEY,
                        created_at TEXT NOT NULL,
                        last_used TEXT,
                        revoked INTEGER NOT NULL DEFAULT 0
                    )
                """)
                conn.commit()

    def issue_token(self, client_ip: str = "unknown") -> str:
        """Issue a token. Rate-limited per IP (max 10 per minute)."""
        now = time.time()
        with self._lock:
            times = self._issue_times.setdefault(client_ip, [])
            times[:] = [t for t in times if now - t < 60]
            if len(times) >= 10:
                raise RuntimeError("Rate limit exceeded for session issuance")
            times.append(now)

        self._prune_rate_limit_state(now)
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        created = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                conn.execute(
                    "INSERT INTO issued_sessions (token_hash, created_at) VALUES (?, ?)",
                    (token_hash, created),
                )
                conn.commit()
        return token  # raw token returned only here

    def validate(self, token: str) -> Optional[str]:
        """Validate raw token. Returns the hash if valid and not revoked, else None.

        Accepts only str. A JSON body can put a list/dict where a token belongs;
        calling .encode() on it used to raise inside the request handler.
        """
        if not isinstance(token, str) or len(token) < 32:
            return None
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                row = conn.execute(
                    "SELECT revoked FROM issued_sessions WHERE token_hash = ?",
                    (token_hash,),
                ).fetchone()
                if not row or row["revoked"]:
                    return None
                conn.execute(
                    "UPDATE issued_sessions SET last_used = ? WHERE token_hash = ?",
                    (datetime.now(timezone.utc).isoformat(), token_hash),
                )
                conn.commit()
        return token_hash

    def revoke(self, token: str) -> bool:
        if not isinstance(token, str) or not token:
            return False
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            with contextlib.closing(self._conn()) as conn, conn:
                cur = conn.execute(
                    "UPDATE issued_sessions SET revoked = 1 WHERE token_hash = ?",
                    (token_hash,),
                )
                conn.commit()
                return cur.rowcount > 0


_session_manager = None
_sm_lock = threading.Lock()


def get_session_manager(db_path: Path) -> SessionManager:
    """Return a process-wide SessionManager so rate limits persist across requests."""
    global _session_manager
    with _sm_lock:
        if _session_manager is None or _session_manager.db_path != Path(db_path):
            _session_manager = SessionManager(db_path)
        return _session_manager
