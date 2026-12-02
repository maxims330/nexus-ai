"""Persistent Ghost Hand session manager.

Controllers survive across HTTP requests. State is keyed by session_id.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Dict, Optional

from nexus_ghost.controller import GhostHandController


class GhostHandManager:
    """Thread-safe store of Ghost Hand controllers per session."""

    def __init__(self, workspace: Path):
        self.workspace = Path(workspace).resolve()
        self._lock = threading.Lock()
        self._controllers: Dict[str, GhostHandController] = {}

    def get(self, session_id: str = "default") -> GhostHandController:
        with self._lock:
            if session_id not in self._controllers:
                self._controllers[session_id] = GhostHandController(self.workspace)
            return self._controllers[session_id]

    def reset(self, session_id: str = "default") -> None:
        with self._lock:
            self._controllers.pop(session_id, None)


# Process-wide singleton (safe for single-process FastAPI)
_manager: Optional[GhostHandManager] = None
_manager_lock = threading.Lock()


def get_manager(workspace: Path) -> GhostHandManager:
    global _manager
    with _manager_lock:
        if _manager is None:
            _manager = GhostHandManager(workspace)
        return _manager
