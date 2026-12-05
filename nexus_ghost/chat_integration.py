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

    # Confirmation requires the exact explicit command. Ordinary phrases such as
    # "potwierdzonego problemu" must never consume a pending repair plan.
    match = re.search(
        r"(?:^|\s)(?:potwierdź|potwierdz|confirm)\s+plan_id\s*[:=]\s*([a-f0-9]{8,})\b",
        text,
        re.IGNORECASE,
    )
    if match:
        plan_id = match.group(1)
        already_confirmed = (
            controller.is_confirmed_for(plan_id)
            and not (controller.pending_plan or {}).get("consumed")
        )
        if controller.confirm_plan(plan_id) or already_confirmed:
            worktree_created = False
            try:
                branch = f"ghost-hand-{plan_id[:8]}"
                wt = controller.create_isolated_worktree(branch)
                worktree_created = True
                if not controller.consume_confirmation(plan_id):
                    raise RuntimeError("Nie udało się bezpiecznie zużyć potwierdzenia planu.")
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
                        msg = f"Plan {plan_id}. Patch zastosowany. Wstępna kontrola składni: {status}. Pełne testy wykona GitHub Actions przed publikacją APK."
                        if status == "preflight_passed":
                            publication = controller.publish_worktree()
                            if publication.get("published"):
                                status = "build_queued"
                                msg += (
                                    "\nWstępna kontrola składni przeszła, a poprawka została wypchnięta na osobną gałąź "
                                    + publication["branch"]
                                    + ". Pełne testy i budowanie APK wykonuje teraz odizolowany GitHub Actions. Release pojawi się wyłącznie po zaliczeniu całego CI. "
                                    + "Link do pobrania w Chrome będzie aktywny po publikacji Release: "
                                    + publication["release_url"]
                                    + "\nStatus CI: "
                                    + publication["actions_url"]
                                )
                            else:
                                status = "fixed_unpublished"
                                msg += (
                                    "\nTesty przeszły, ale publikacja/build nie wystartowały: "
                                    + str(publication.get("error", "nieznany błąd"))
                                )
                        else:
                            controller.rollback()
                            worktree_created = False
                            msg += "\nNieudana poprawka została wycofana z izolowanego środowiska."
                    else:
                        status = "failed"
                        msg = f"Plan {plan_id} potwierdzony, ale kontrola lub zastosowanie patcha nie powiodły się."
                        controller.rollback()
                        worktree_created = False
                else:
                    status = "patch_required"
                    msg = (
                        f"Plan {plan_id}: model nie wygenerował poprawnego patcha. "
                        + describe_limitation()
                    )
                    controller.rollback()
                    worktree_created = False
                return {
                    "ghost_hand": True,
                    "status": status,
                    "message": msg,
                    "plan_id": plan_id,
                    "worktree": str(wt) if worktree_created else None,
                }
            except Exception as exc:
                if worktree_created:
                    try:
                        controller.rollback()
                    except Exception:
                        pass
                controller.history.append({"action": "execute_failed", "error": type(exc).__name__})
                controller._save_state()
                return {
                    "ghost_hand": True,
                    "status": "failed",
                    "message": f"Nie udało się przygotować środowiska dla planu {plan_id} ({type(exc).__name__}).",
                    "plan_id": plan_id,
                }
        else:
            return {
                "ghost_hand": True,
                "status": "confirm_rejected",
                "message": f"Nie można potwierdzić planu {plan_id}. Plan jest nieaktualny, należy do innej sesji, został anulowany lub już wykonany.",
                "plan_id": plan_id,
            }

    # New repair or feature request
    request_type = controller.classify_request(text)
    if request_type:
        diag = controller.collect_diagnostics(logs=logs, request_type=request_type)
        plan = controller.analyze_and_plan(text, diag, request_type=request_type)
        analysis_report = await diagnose_plan(plan, diag, core=core)

        if request_type == "feature":
            heading = "PLAN IMPLEMENTACJI FUNKCJI"
            plan_label = "implementacji"
            context_line = "Zakres: analiza istniejącej architektury, implementacja funkcji i testy regresyjne."
        else:
            heading = "RAPORT DIAGNOSTYCZNY"
            plan_label = "naprawy"
            context_line = (
                "Logi aplikacji: "
                + ("zebrane" if diag.get("logs_provided") else "brak lokalnych logów")
            )

        return {
            "ghost_hand": True,
            "status": "awaiting_confirmation",
            "request_type": request_type,
            "message": (
                heading + "\n"
                + analysis_report + "\n\n"
                + "Gałąź bazowa: " + str(diag.get("current_branch") or "nieznana") + "\n"
                + context_line + "\n"
                + "Pliki źródłowe do analizy: "
                + str(len(diag.get("source_context") or {})) + "\n\n"
                + "Plan " + plan_label + " " + str(plan["plan_id"])
                + " został przygotowany. Nie wprowadzono żadnych zmian. "
                + "Aby rozpocząć, wyślij: potwierdź plan_id: "
                + str(plan["plan_id"])
            ),
            "plan_id": plan["plan_id"],
            "diagnostics_summary": {
                "logs_present": diag.get("logs_provided"),
                "current_branch": diag.get("current_branch"),
                "git_status": (diag.get("git_status") or "")[:200],
                "source_files_included": list((diag.get("source_context") or {}).keys()),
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
