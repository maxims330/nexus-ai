"""Rollback zmian NEXUS DEV.

Zasada: przed zastosowaniem zmiany zapisywany jest snapshot treści każdego
dotkniętego pliku. Rollback przywraca dokładnie ten stan. Plik, który nie
istniał wcześniej, jest usuwany.

Snapshot jest utrwalany w bazie, więc rollback działa również po restarcie
procesu.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any

from nexus_dev.sandbox import ControlledWorkspace


class RollbackStore:
    """Trwały zapis snapshotów i operacji rollback."""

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
                    CREATE TABLE IF NOT EXISTS dev_rollback (
                        change_id TEXT PRIMARY KEY,
                        result_json TEXT NOT NULL,
                        created_at REAL NOT NULL
                    )
                    """
                )
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS dev_snapshots (
                        change_id TEXT PRIMARY KEY,
                        snapshot_json TEXT NOT NULL,
                        applied_paths_json TEXT NOT NULL,
                        created_at REAL NOT NULL
                    )
                    """
                )
                conn.commit()
            finally:
                conn.close()

    def save_snapshot(
        self, change_id: str, snapshot: dict[str, str | None], applied_paths: list[str]
    ) -> None:
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO dev_snapshots
                        (change_id, snapshot_json, applied_paths_json, created_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(change_id) DO UPDATE SET
                        snapshot_json=excluded.snapshot_json,
                        applied_paths_json=excluded.applied_paths_json,
                        created_at=excluded.created_at
                    """,
                    (
                        change_id,
                        json.dumps(snapshot, ensure_ascii=False),
                        json.dumps(applied_paths, ensure_ascii=False),
                        time.time(),
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def load_snapshot(self, change_id: str) -> tuple[dict[str, str | None], list[str]] | None:
        with self._lock:
            conn = self._conn()
            try:
                row = conn.execute(
                    "SELECT snapshot_json, applied_paths_json FROM dev_snapshots "
                    "WHERE change_id = ?",
                    (change_id,),
                ).fetchone()
            finally:
                conn.close()
        if not row:
            return None
        return (
            json.loads(row["snapshot_json"] or "{}"),
            json.loads(row["applied_paths_json"] or "[]"),
        )


class RollbackManager:
    """Wykonuje rollback zmian w kontrolowanym katalogu roboczym."""

    def __init__(self, store: RollbackStore) -> None:
        self.store = store

    def rollback(self, change_id: str, workspace: ControlledWorkspace) -> dict[str, Any]:
        """Przywróć stan sprzed zmiany. Zwraca raport faktycznie wykonanej pracy."""
        loaded = self.store.load_snapshot(change_id)
        if loaded is None:
            return {
                "rolled_back": False,
                "change_id": change_id,
                "error": "Brak zapisanego snapshotu dla tej zmiany",
                "restored": [],
            }
        snapshot, applied_paths = loaded
        try:
            restored = workspace.restore(snapshot)
        except Exception as exc:
            return {
                "rolled_back": False,
                "change_id": change_id,
                "error": "Rollback nie powiódł się: {}".format(type(exc).__name__),
                "restored": [],
            }
        return {
            "rolled_back": True,
            "change_id": change_id,
            "restored": restored,
            "applied_paths": applied_paths,
            "note": "Przywrócono treść plików ze snapshotu sprzed zmiany.",
        }
