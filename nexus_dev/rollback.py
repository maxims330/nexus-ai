"""Rollback zmian NEXUS DEV.

Zasada: przed zastosowaniem zmiany zapisywany jest snapshot treści każdego
dotkniętego pliku. Rollback przywraca dokładnie ten stan. Plik, który nie
istniał wcześniej, jest usuwany.

Stan jest utrwalany w SQLite, więc rollback działa również po restarcie
procesu. Zapisywany jest także identyfikator workspace konkretnej zmiany —
dzięki temu po restarcie silnik odnajduje właściwy katalog zamiast go
odtwarzać.

KONTRAKT RollbackStore:
    save_snapshot(change_id, snapshot, applied_paths, workspace_root=None)
    load_snapshot(change_id) -> (snapshot, applied_paths) | None
    list_snapshots() -> list[dict]  # zmiany z zapisanym workspace
    forget_snapshot(change_id) -> None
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
                        workspace_root TEXT,
                        created_at REAL NOT NULL
                    )
                    """
                )
                # Migracja: dodaj kolumnę, jeśli baza powstała przed zmianą.
                columns = {
                    row["name"]
                    for row in conn.execute("PRAGMA table_info(dev_snapshots)")
                }
                if "workspace_root" not in columns:
                    conn.execute(
                        "ALTER TABLE dev_snapshots ADD COLUMN workspace_root TEXT"
                    )
                conn.commit()
            finally:
                conn.close()

    def save_snapshot(
        self,
        change_id: str,
        snapshot: dict[str, str | None],
        applied_paths: list[str],
        workspace_root: str | None = None,
    ) -> None:
        """Zapisz snapshot zmiany wraz z identyfikatorem jej workspace.

        Rzuca wyjątek przy błędzie bazy — nie jest on po cichu ignorowany,
        bo brak zapisu snapshotu oznaczałby nieodwracalną zmianę.
        """
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    """
                    INSERT INTO dev_snapshots
                        (change_id, snapshot_json, applied_paths_json,
                         workspace_root, created_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(change_id) DO UPDATE SET
                        snapshot_json=excluded.snapshot_json,
                        applied_paths_json=excluded.applied_paths_json,
                        workspace_root=excluded.workspace_root,
                        created_at=excluded.created_at
                    """,
                    (
                        change_id,
                        json.dumps(snapshot, ensure_ascii=False),
                        json.dumps(applied_paths, ensure_ascii=False),
                        workspace_root,
                        time.time(),
                    ),
                )
                conn.commit()
            finally:
                conn.close()

    def load_snapshot(self, change_id: str) -> tuple[dict[str, str | None], list[str]] | None:
        """Zwróć (snapshot, applied_paths) albo None, gdy brak wpisu.

        Błąd odczytu bazy rzuca wyjątek — nie jest traktowany jak pusty
        magazyn, bo to maskowałoby awarię i mogło doprowadzić do fałszywego
        raportu o braku stanu.
        """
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

    def list_snapshots(self) -> list[dict]:
        """Zwróć zapisane zmiany wraz z ich workspace — do odtworzenia stanu.

        Używane wyłącznie wewnętrznie przez silnik przy starcie. Ścieżka
        workspace nigdy nie trafia do odpowiedzi API.
        """
        with self._lock:
            conn = self._conn()
            try:
                rows = conn.execute(
                    "SELECT change_id, applied_paths_json, workspace_root "
                    "FROM dev_snapshots WHERE workspace_root IS NOT NULL"
                ).fetchall()
            finally:
                conn.close()
        out = []
        for row in rows:
            out.append(
                {
                    "change_id": row["change_id"],
                    "applied_paths": json.loads(row["applied_paths_json"] or "[]"),
                    "workspace_root": row["workspace_root"],
                }
            )
        return out

    def forget_snapshot(self, change_id: str) -> None:
        """Usuń wpis po udanym rollbacku, aby nie odtwarzać go po restarcie."""
        with self._lock:
            conn = self._conn()
            try:
                conn.execute("BEGIN IMMEDIATE")
                conn.execute(
                    "DELETE FROM dev_snapshots WHERE change_id = ?", (change_id,)
                )
                conn.commit()
            finally:
                conn.close()


class RollbackManager:
    """Wykonuje rollback zmian w kontrolowanym katalogu roboczym."""

    def __init__(self, store: RollbackStore) -> None:
        self.store = store

    def rollback(self, change_id: str, workspace: ControlledWorkspace) -> dict[str, Any]:
        """Przywróć stan sprzed zmiany. Zwraca raport faktycznie wykonanej pracy.

        Snapshot jest usuwany dopiero po potwierdzonym przywróceniu stanu —
        metoda sama go nie usuwa; robi to `DevEngine.rollback()` po sukcesie.
        Dzięki temu nieudany rollback pozostawia snapshot dostępny.
        """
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

        # Częściowe przywrócenie nie jest pełnym sukcesem.
        expected = [p for p in snapshot.keys()]
        missing = [p for p in expected if p not in restored]
        if missing:
            return {
                "rolled_back": False,
                "change_id": change_id,
                "error": (
                    "Rollback częściowy: nie przywrócono {} z {} plików".format(
                        len(missing), len(expected)
                    )
                ),
                "restored": restored,
                "missing": missing,
            }

        return {
            "rolled_back": True,
            "change_id": change_id,
            "restored": restored,
            "applied_paths": applied_paths,
            "note": "Przywrócono treść plików ze snapshotu sprzed zmiany.",
        }
