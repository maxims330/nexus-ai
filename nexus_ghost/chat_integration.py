"""Chat integration for Ghost Hand with persistent, session-bound state.

Statuses used:
- awaiting_confirmation
- confirmed
- patch_required
- testing
- fixed
- failed
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from nexus_ghost.controller import GhostHandController


def handle_ghost_hand_message(
    message: str,
    controller: GhostHandController,
    logs: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Handle repair or confirmation. Returns response dict or None if not Ghost Hand."""
    text = (message or "").strip()
    lower = text.lower()

    # Confirmation path
    if any(w in lower for w in ("potwierdź", "potwierdz", "confirm", "tak")):
        match = re.search(r"([a-f0-9]{8,})", text)
        if match:
            plan_id = match.group(1)
            if controller.confirm_plan(plan_id):
                try:
                    branch = f"ghost-hand-{plan_id[:8]}"
                    wt = controller.create_isolated_worktree(branch)
                    # No automatic patch is generated.
                    # We report that the environment is ready and a patch is required.
                    return {
                        "ghost_hand": True,
                        "status": "patch_required",
                        "message": (
                            f"Plan {plan_id} potwierdzony. Środowisko izolowane zostało przygotowane "
                            f"(worktree: {wt}).\\n"
                            "Ghost Hand nie generuje automatycznie poprawek kodu. "
                            "Potrzebna jest poprawka (patch), aby kontynuować. "
                            "Gdy poprawka zostanie dostarczona, można ją zastosować i uruchomić testy."
                        ),
                        "plan_id": plan_id,
                        "worktree": str(wt),
                    }
                except Exception as exc:
                    controller.history.append({"action": "execute_failed", "error": str(exc)})
                    controller._save_state()
                    return {
                        "ghost_hand": True,
                        "status": "failed",
                        "message": f"Nie udało się przygotować środowiska dla planu {plan_id}: {exc}",
                        "plan_id": plan_id,
                    }
            else:
                return {
                    "ghost_hand": True,
                    "status": "confirm_rejected",
                    "message": f"Nie można potwierdzić planu {plan_id}. Plan jest nieaktualny, należy do innej sesji, został anulowany lub już wykonany.",
                    "plan_id": plan_id,
                }

    # New repair request
    if controller.is_repair_request(text):
        diag = controller.collect_diagnostics(logs=logs)
        plan = controller.analyze_and_plan(text, diag)
        return {
            "ghost_hand": True,
            "status": "awaiting_confirmation",
            "message": (
                "Wykryto prośbę o naprawę. Przygotowałem plan diagnostyczny.\\n"
                f"Aby kontynuować, napisz: potwierdź plan_id: {plan['plan_id']}"
            ),
            "plan_id": plan["plan_id"],
            "plan": plan,
            "diagnostics_summary": {
                "logs_present": diag.get("logs_provided"),
                "current_branch": diag.get("current_branch"),
                "git_status": (diag.get("git_status") or "")[:200],
            },
        }

    return None
