"""Server-issued session tokens.

Raw tokens are returned only once. All internal state uses SHA-256 hashes.
Rate limiting and revocation are supported.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
from contextlib import contextmanager
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional


class SessionManager:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # Simple in-memory rate limit: ip -> list of timestamps
        self._issue_times: dict[str, list[float]] = {}
        self._init()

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

    def _init(self) -> None:
        with self._lock:
            with self._connection() as conn:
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
            # Prune expired entries for every IP so one-off addresses cannot
            # grow the in-memory rate-limit map without bound.
            for ip, issued in list(self._issue_times.items()):
                active = [timestamp for timestamp in issued if now - timestamp < 60]
                if active:
                    self._issue_times[ip] = active
                else:
                    self._issue_times.pop(ip, None)
            times = self._issue_times.setdefault(client_ip, [])
            if len(times) >= 10:
                raise RuntimeError("Rate limit exceeded for session issuance")
            times.append(now)

        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        created = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with self._connection() as conn:
                conn.execute(
                    "INSERT INTO issued_sessions (token_hash, created_at) VALUES (?, ?)",
                    (token_hash, created),
                )
                conn.commit()
        return token  # raw token returned only here

    def validate(self, token: str) -> Optional[str]:
        """Validate raw token. Returns the hash if valid and not revoked, else None."""
        if not isinstance(token, str) or len(token) < 32:
            return None
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            with self._connection() as conn:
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
            with self._connection() as conn:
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
