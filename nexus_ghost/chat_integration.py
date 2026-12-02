"""Chat integration for Ghost Hand.

Detects repair intent in user messages and returns a progress-oriented response
without replacing the normal chat path.
"""

from __future__ import annotations

from typing import Any, Dict

from nexus_ghost.controller import GhostHandController


def handle_possible_repair(message: str, controller: GhostHandController) -> Dict[str, Any] | None:
    """Return a Ghost Hand response if the message is a repair request, else None."""
    if not controller.is_repair_request(message):
        return None
    diag = controller.collect_diagnostics()
    plan = controller.analyze_and_plan(message, diag)
    return {
        "ghost_hand": True,
        "status": "plan_ready",
        "message": "Wykryto prośbę o naprawę. Przygotowałem plan diagnostyczny. "
                   "Potwierdź, jeśli mam kontynuować w izolowanym worktree.",
        "plan": plan,
        "diagnostics_summary": {
            "logs_present": diag.get("logs_provided"),
            "git_status": diag.get("git_status", "")[:200],
        },
    }
