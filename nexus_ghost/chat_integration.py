"""Chat integration for Ghost Hand with persistent state.

Supports the full flow:
1. Repair request → plan + plan_id
2. Confirmation message containing the plan_id → execute in worktree + tests + report
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from nexus_ghost.controller import GhostHandController


_CONFIRM_RE = re.compile(r"potwierd[zź]|confirm|tak.*plan|plan_id[:\s]+([a-f0-9]{8,})", re.I)


def handle_ghost_hand_message(
    message: str,
    controller: GhostHandController,
    logs: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """Handle repair or confirmation. Returns response dict or None if not Ghost Hand."""
    text = (message or "").strip()
    lower = text.lower()

    # Confirmation path: look for plan_id and confirmation words
    if any(w in lower for w in ("potwierdź", "potwierdz", "confirm", "tak")):
        match = re.search(r"([a-f0-9]{8,})", text)
        if match:
            plan_id = match.group(1)
            if controller.is_confirmed_for(plan_id) or controller.confirm_plan(plan_id):
                # Already confirmed or just confirmed
                try:
                    branch = f"ghost-hand-{plan_id[:8]}"
                    wt = controller.create_isolated_worktree(branch)
                    # For now we do not auto-generate patches; we run tests on the worktree as-is
                    # and report. A real patch would be applied here if one was prepared.
                    test_result = controller.run_tests_in_worktree()
                    report = controller.report()
                    controller.invalidate_confirmation()
                    return {
                        "ghost_hand": True,
                        "status": "executed",
                        "message": (
                            f"Plan {plan_id} potwierdzony. Operacje wykonane w izolowanym worktree.\n"
                            f"Testy: {'zaliczone' if test_result.get('passed') else 'niezaliczone'}.\n"
                            f"Próby użyte: {report['attempts_used']}/{report['max_attempts']}."
                        ),
                        "plan_id": plan_id,
                        "report": report,
                        "test_result": test_result,
                    }
                except Exception as exc:
                    controller.history.append({"action": "execute_failed", "error": str(exc)})
                    return {
                        "ghost_hand": True,
                        "status": "execute_failed",
                        "message": f"Nie udało się wykonać planu {plan_id}: {exc}",
                        "plan_id": plan_id,
                    }
            else:
                return {
                    "ghost_hand": True,
                    "status": "confirm_rejected",
                    "message": f"Nie można potwierdzić planu {plan_id}. Plan jest nieaktualny, anulowany lub już wykonany.",
                    "plan_id": plan_id,
                }

    # New repair request
    if controller.is_repair_request(text):
        diag = controller.collect_diagnostics(logs=logs)
        plan = controller.analyze_and_plan(text, diag)
        return {
            "ghost_hand": True,
            "status": "plan_ready",
            "message": (
                "Wykryto prośbę o naprawę. Przygotowałem plan diagnostyczny.\n"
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
