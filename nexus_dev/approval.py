"""System zatwierdzania zmian NEXUS DEV.

Wymagania bezpieczeństwa, które ten moduł egzekwuje:

* token zatwierdzenia jest wymagany do zastosowania jakiejkolwiek zmiany,
* token jest jednorazowy — zużycie następuje atomowo, przed wykonaniem,
* zmiana treści unieważnia wcześniejszą zgodę (porównanie odcisku SHA-256),
* odrzuconej zmiany nie można ponownie zatwierdzić,
* token ma ograniczony czas życia.

Stan trzymany jest w SQLite (przetrwa restart procesu), z blokadą
threading.Lock i transakcjami BEGIN IMMEDIATE.
"""

from __future__ import annotations

import hashlib
import json
import secrets
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

from nexus_dev.errors import ApprovalInvalid, ContentChanged

DEFAULT_TTL_SECONDS = 30 * 60
MAX_REJECTION_HISTORY = 500


def fingerprint(files: dict[str, str]) -> str:
    """Odcisk SHA-256 treści zmiany. Zmiana treści zmienia odcisk."""
    digest = hashlib.sha256()
    for path in sorted(files):
        digest.update(path.encode("utf-8"))
        digest.update(b"\x00")
        digest.update((files[path] or "").encode("utf-8"))
        digest.update(b"\x00")
    return digest.hexdigest()


class ApprovalStore:
    """Trwały magazyn zgód na zmiany."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._init()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn

    def _init(self) -> None:
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("PRAGMA journal_mode=WAL")
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dev_approvals (
                        change_id TEXT PRIMARY KEY,
                        token_hash TEXT NOT NULL,
                        fingerprint TEXT NOT NULL,
                        status TEXT NOT NULL,
                        created_at REAL NOT NULL,
                        expires_at REAL NOT NULL,
                        consumed_at REAL,
                        payload_json TEXT NOT NULL
                    )
                    """
                )
                conn.execute(
                    "CREATE INDEX IF NOT EXISTS idx_dev_approvals_status "
                    "ON dev_approvals(status)"
                )
                conn.commit()
            finally:
                conn.close()

    # -- tworzenie -------------------------------------------------------
    def create(self, change_id: str, payload: dict[str, Any], ttl: int = DEFAULT_TTL_SECONDS) -> str:
        """Zarejestruj zmianę oczekującą na zatwierdzenie. Zwraca token (raz)."""
        if not change_id or not isinstance(change_id, str):
            raise ApprovalInvalid("change_id jest wymagane")
        fp = fingerprint(payload.get("files") or {})
        token = secrets.token_urlsafe(32)
        token_hash = hashlib.sha256(token.encode()).hexdigest()
        now = time.time()
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO dev_approvals
                        (change_id, token_hash, fingerprint, status, created_at,
                         expires_at, consumed_at, payload_json)
                    VALUES (?, ?, ?, 'pending', ?, ?, NULL, ?)
                    ON CONFLICT(change_id) DO UPDATE SET
                        token_hash=excluded.token_hash,
                        fingerprint=excluded.fingerprint,
                        status='pending',
                        created_at=excluded.created_at,
                        expires_at=excluded.expires_at,
                        consumed_at=NULL,
                        payload_json=excluded.payload_json
                    """,
                    (
                        change_id,
                        token_hash,
                        fp,
                        now,
                        now + max(1, int(ttl)),
                        json.dumps(payload, ensure_ascii=False),
                    ),
                )
                conn.commit()
            finally:
                conn.close()
        return token

    # -- odczyt ----------------------------------------------------------
    def get(self, change_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            conn = self._conn()
            try:
                row = conn.execute(
                    "SELECT * FROM dev_approvals WHERE change_id = ?", (change_id,)
                ).fetchone()
            finally:
                conn.close()
        if not row:
            return None
        return {
            "change_id": row["change_id"],
            "fingerprint": row["fingerprint"],
            "status": row["status"],
            "created_at": row["created_at"],
            "expires_at": row["expires_at"],
            "consumed_at": row["consumed_at"],
            "payload": json.loads(row["payload_json"] or "{}"),
        }

    def list_pending(self) -> list[dict[str, Any]]:
        with self._lock:
            conn = self._conn()
            try:
                rows = conn.execute(
                    "SELECT change_id, status, created_at, expires_at "
                    "FROM dev_approvals WHERE status = 'pending' ORDER BY created_at DESC"
                ).fetchall()
            finally:
                conn.close()
        return [dict(row) for row in rows]

    def token_hash_for(self, change_id: str) -> Optional[str]:
        """Zwróć odcisk tokenu zatwierdzenia dla zmiany, albo None.

        Używane przez rollback do weryfikacji, czy wywołujący dysponuje tym
        samym tokenem, którym zmiana została zatwierdzona. Zwracamy wyłącznie
        odcisk SHA-256 — surowy token nigdy nie opuszcza magazynu.
        """
        with self._lock:
            conn = self._conn()
            try:
                row = conn.execute(
                    "SELECT token_hash FROM dev_approvals WHERE change_id = ?",
                    (change_id,),
                ).fetchone()
            finally:
                conn.close()
        if not row:
            return None
        return str(row["token_hash"])

    # -- decyzje ---------------------------------------------------------
    def reject(self, change_id: str, token: str, reason: str = "") -> bool:
        """Odrzuć zmianę. Token jest zużywany, ponowne zatwierdzenie niemożliwe."""
        token_hash = hashlib.sha256((token or "").encode()).hexdigest()
        now = time.time()
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM dev_approvals WHERE change_id = ?", (change_id,)
                ).fetchone()
                if not row or row["token_hash"] != token_hash:
                    conn.rollback()
                    raise ApprovalInvalid("Nieprawidłowy token zatwierdzenia")
                if row["status"] != "pending":
                    conn.rollback()
                    raise ApprovalInvalid(
                        "Zmiana nie oczekuje już na decyzję (status: {})".format(row["status"])
                    )
                if now > float(row["expires_at"]):
                    conn.execute(
                        "UPDATE dev_approvals SET status='expired' WHERE change_id=?",
                        (change_id,),
                    )
                    conn.commit()
                    raise ApprovalInvalid("Zgoda wygasła")
                conn.execute(
                    "UPDATE dev_approvals SET status='rejected', consumed_at=? "
                    "WHERE change_id=?",
                    (now, change_id),
                )
                conn.commit()
            finally:
                conn.close()
        self._prune()
        return True

    def consume(self, change_id: str, token: str, files: dict[str, str]) -> dict[str, Any]:
        """Atomowo zużyj zgodę i zwróć zapisany payload.

        Weryfikuje kolejno: istnienie zmiany, token, status, TTL oraz to,
        czy treść zmiany nie zmieniła się od momentu zatwierdzenia.
        """
        token_hash = hashlib.sha256((token or "").encode()).hexdigest()
        now = time.time()
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                row = conn.execute(
                    "SELECT * FROM dev_approvals WHERE change_id = ?", (change_id,)
                ).fetchone()
                if not row:
                    conn.rollback()
                    raise ApprovalInvalid("Nieznana zmiana: " + str(change_id))
                if not secrets.compare_digest(str(row["token_hash"]), token_hash):
                    conn.rollback()
                    raise ApprovalInvalid("Nieprawidłowy token zatwierdzenia")
                if row["status"] != "pending":
                    conn.rollback()
                    raise ApprovalInvalid(
                        "Zmiana nie oczekuje na zatwierdzenie (status: {})".format(row["status"])
                    )
                if now > float(row["expires_at"]):
                    conn.execute(
                        "UPDATE dev_approvals SET status='expired' WHERE change_id=?",
                        (change_id,),
                    )
                    conn.commit()
                    raise ApprovalInvalid("Zgoda wygasła")
                current_fp = fingerprint(files)
                if current_fp != row["fingerprint"]:
                    conn.execute(
                        "UPDATE dev_approvals SET status='stale' WHERE change_id=?",
                        (change_id,),
                    )
                    conn.commit()
                    raise ContentChanged(
                        "Treść zmiany zmieniła się po zatwierdzeniu — zgoda unieważniona"
                    )
                conn.execute(
                    "UPDATE dev_approvals SET status='consumed', consumed_at=? "
                    "WHERE change_id=?",
                    (now, change_id),
                )
                conn.commit()
                payload = json.loads(row["payload_json"] or "{}")
            finally:
                conn.close()
        self._prune()
        return payload

    def mark_applied(self, change_id: str, result: dict[str, Any]) -> None:
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "UPDATE dev_approvals SET status='applied' WHERE change_id=?",
                    (change_id,),
                )
                conn.commit()
            finally:
                conn.close()

    def mark_rolled_back(self, change_id: str) -> None:
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "UPDATE dev_approvals SET status='rolled_back' WHERE change_id=?",
                    (change_id,),
                )
                conn.commit()
            finally:
                conn.close()

    def _prune(self) -> None:
        """Usuń najstarsze zakończone wpisy, aby baza nie rosła bez końca."""
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    DELETE FROM dev_approvals WHERE change_id IN (
                        SELECT change_id FROM dev_approvals
                        WHERE status IN ('applied', 'rejected', 'expired', 'stale', 'rolled_back')
                        ORDER BY created_at DESC
                        LIMIT -1 OFFSET ?
                    )
                    """,
                    (MAX_REJECTION_HISTORY,),
                )
                conn.commit()
            finally:
                conn.close()
