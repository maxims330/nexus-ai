"""Chat integration for Ghost Hand with persistent, session-bound state.

Statuses used:
- awaiting_confirmation
- confirmed
- patch_required
- testing
- fixed
- fixed_unpublished
- build_queued
- failed
"""

from __future__ import annotations

import re
from typing import Any, Dict, Optional

from nexus_ghost.controller import GhostHandController
from nexus_ghost.patch_generator import generate_patch_for_plan, diagnose_plan, describe_limitation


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
    build_commit = None
    build_branch = None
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
                            msg = f"Plan {plan_id}. Patch zastosowany. Status testów: {status}."
                            if status == "fixed":
                                publication = controller.publish_worktree()
                                if publication.get("published"):
                                    status = "build_queued"
                                    build_commit = publication.get("commit")
                                    build_branch = publication.get("branch")
                                    msg += (
                                        "\nPoprawka została wypchnięta na osobną gałąź "
                                        + publication["branch"]
                                        + ". GitHub Actions automatycznie buduje APK. "
                                        + "Link do pobrania w Chrome (aktywny po zakończeniu builda): "
                                        + publication["release_url"]
                                        + "\nStatus kompilacji: "
                                        + publication["actions_url"]
                                    )
                                else:
                                    status = "fixed_unpublished"
                                    msg += (
                                        "\nTesty przeszły, ale publikacja/build nie wystartowały: "
                                        + str(publication.get("error", "nieznany błąd"))
                                    )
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
                        "build_commit": build_commit,
                        "build_branch": build_branch,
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
        diagnostic_report = await diagnose_plan(plan, diag, core=core)
        # A repair request authorizes work in an isolated branch. Main and production
        # remain untouched; only a tested branch can trigger the APK workflow.
        result = await handle_ghost_hand_message(
            "potwierdź plan_id: " + plan["plan_id"], controller, logs=logs, core=core
        )
        if result:
            result["diagnostics_summary"] = {
                "logs_present": diag.get("logs_provided"),
                "current_branch": diag.get("current_branch"),
                "git_status": (diag.get("git_status") or "")[:200],
                "source_files_included": list((diag.get("source_context") or {}).keys()),
            }
            result["message"] = (
                "RAPORT DIAGNOSTYCZNY\n"
                + diagnostic_report + "\n\n"
                + "Gałąź bazowa: " + str(diag.get("current_branch") or "nieznana") + "\n"
                + "Logi aplikacji: " + ("zebrane" if diag.get("logs_provided") else "brak lokalnych logów") + "\n"
                + "Pliki źródłowe do analizy: " + str(len(diag.get("source_context") or {})) + "\n\n"
                + result.get("message", "")
            )
            return result
        return {
            "ghost_hand": True,
            "status": "failed",
            "message": "Utworzono raport, ale nie udało się uruchomić izolowanej naprawy.",
            "plan_id": plan["plan_id"],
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
