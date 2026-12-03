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
from nexus_ghost.patch_generator import generate_patch_for_plan, describe_limitation


async def handle_ghost_hand_message(
    message: str,
    controller: GhostHandController,
    logs: Optional[str] = None,
    core=None,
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
                    # core is optional; pass if the caller provides it
                    patch = await generate_patch_for_plan(
                        controller.pending_plan or {},
                        (controller.pending_plan or {}).get("diagnostics", {}),
                        core=core,
                    )
                    if patch:
                        applied = controller.apply_patch_in_worktree(patch, plan_id)
                        if applied:
                            test_result = controller.run_tests_in_worktree()
                            status = test_result.get("status", "failed")
                            msg = f"Plan {plan_id} potwierdzony. Patch zastosowany. Status testów: {status}."
                        else:
                            status = "failed"
                            msg = f"Plan {plan_id} potwierdzony, ale nie udało się zastosować wygenerowanego patcha."
                    else:
                        status = "patch_required"
                        msg = (
                            f"Plan {plan_id} potwierdzony. Środowisko izolowane zostało przygotowane "
                            f"(worktree: {wt}).\n" + describe_limitation()
                        )
                    return {
                        "ghost_hand": True,
                        "status": status,
                        "message": msg,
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


def handle_ghost_hand_message_sync(message, controller, logs=None):
    """Sync wrapper for tests. Production code should await the async version."""
    import asyncio
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(
            handle_ghost_hand_message(message, controller, logs)
        )
    finally:
        loop.close()
