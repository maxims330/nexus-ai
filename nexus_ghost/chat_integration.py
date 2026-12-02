"""Chat integration for Ghost Hand.

Detects repair intent and returns structured progress that can be shown in the conversation.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from nexus_ghost.controller import GhostHandController


def handle_possible_repair(
    message: str,
    controller: GhostHandController,
    logs: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Return a Ghost Hand response if the message is a repair request, else None."""
    if not controller.is_repair_request(message):
        return None
    diag = controller.collect_diagnostics(logs=logs)
    plan = controller.analyze_and_plan(message, diag)
    return {
        "ghost_hand": True,
        "status": "plan_ready",
        "message": (
            "Wykryto prośbę o naprawę. Przygotowałem plan diagnostyczny.\n"
            "Aby kontynuować, potwierdź plan (podaj plan_id)."
        ),
        "plan_id": plan["plan_id"],
        "plan": plan,
        "diagnostics_summary": {
            "logs_present": diag.get("logs_provided"),
            "current_branch": diag.get("current_branch"),
            "git_status": (diag.get("git_status") or "")[:200],
        },
    }
