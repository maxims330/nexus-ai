"""Persistent Ghost Hand session manager with SQLite backing.

Controllers are recreated from store on demand. State survives restarts.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Optional

from nexus_ghost.controller import GhostHandController
from nexus_ghost.store import GhostHandStore


class GhostHandManager:
    """Thread-safe access to session controllers backed by SQLite."""

    def __init__(self, workspace: Path, db_path: Optional[Path] = None):
        self.workspace = Path(workspace).resolve()
        import os
        env_path = os.environ.get("NEXUS_GHOST_DB_PATH")
        self.db_path = db_path or (Path(env_path) if env_path else self.workspace / "scripts" / "reports" / "ghost_hand.db")
        self.store = GhostHandStore(self.db_path)
        self._lock = threading.Lock()
        # Optional in-process cache; store is source of truth
        self._cache: dict[str, GhostHandController] = {}

    def get(self, session_id: str) -> GhostHandController:
        if not session_id or session_id == "default":
            raise ValueError("session_id is required and must not be 'default'")
        with self._lock:
            if session_id not in self._cache:
                self._cache[session_id] = GhostHandController(
                    self.workspace, session_id, self.store
                )
            return self._cache[session_id]

    def drop_cache(self, session_id: str) -> None:
        with self._lock:
            self._cache.pop(session_id, None)


# Process-wide singleton
_manager: Optional[GhostHandManager] = None
_manager_lock = threading.Lock()


def get_manager(workspace: Path) -> GhostHandManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = GhostHandManager(workspace)
        return _manager
