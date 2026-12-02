"""Server-issued session tokens for Ghost Hand.

Tokens are cryptographically random, high-entropy, and validated server-side.
No user accounts exist yet — this only protects Ghost Hand state isolation.
"""

from __future__ import annotations

import hashlib
import secrets
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional


class SessionManager:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._lock:
            with self._conn() as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS issued_sessions (
                        token_hash TEXT PRIMARY KEY,
                        created_at TEXT NOT NULL,
                        last_used TEXT
                    )
                """)
                conn.commit()

    def issue_token(self) -> str:
        """Generate a high-entropy opaque token and store its hash."""
        token = secrets.token_urlsafe(32)  # ~256 bits
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        now = datetime.now(timezone.utc).isoformat()
        with self._lock:
            with self._conn() as conn:
                conn.execute(
                    "INSERT INTO issued_sessions (token_hash, created_at) VALUES (?, ?)",
                    (token_hash, now),
                )
                conn.commit()
        return token

    def validate(self, token: str) -> bool:
        if not token or len(token) < 32:
            return False
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            with self._conn() as conn:
                row = conn.execute(
                    "SELECT 1 FROM issued_sessions WHERE token_hash = ?",
                    (token_hash,),
                ).fetchone()
                if row:
                    conn.execute(
                        "UPDATE issued_sessions SET last_used = ? WHERE token_hash = ?",
                        (datetime.now(timezone.utc).isoformat(), token_hash),
                    )
                    conn.commit()
                    return True
        return False

    def revoke(self, token: str) -> None:
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        with self._lock:
            with self._conn() as conn:
                conn.execute("DELETE FROM issued_sessions WHERE token_hash = ?", (token_hash,))
                conn.commit()
