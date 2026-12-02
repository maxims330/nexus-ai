"""Real patch generation for Ghost Hand using NEXUS CORE when available.

Safety rules:
- Only unified diffs are accepted.
- Paths must stay inside the repository.
- No binary patches.
- Size limited.
- git apply --check is performed by the caller.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Optional, Tuple


MAX_PATCH_BYTES = 200_000
ALLOWED_PREFIXES = ("nexus_ui/", "nexus_core/", "backend/", "nexus_ghost/", "tests/")


def _is_safe_path(path: str) -> bool:
    p = Path(path)
    if p.is_absolute() or ".." in p.parts:
        return False
    return any(path.startswith(pref) for pref in ALLOWED_PREFIXES)


def validate_unified_diff(patch: str) -> Tuple[bool, str]:
    """Return (ok, reason). Rejects unsafe or malformed patches."""
    if not patch or len(patch.encode("utf-8")) > MAX_PATCH_BYTES:
        return False, "empty or too large"
    if "\x00" in patch:
        return False, "binary content"
    # Basic unified diff markers
    if "diff --git" not in patch and "--- " not in patch:
        return False, "not a unified diff"
    # Extract paths from +++ lines
    for line in patch.splitlines():
        if line.startswith("+++ b/"):
            path = line[6:].strip()
            if not _is_safe_path(path):
                return False, f"unsafe path: {path}"
    return True, "ok"


def generate_patch_for_plan(plan: dict, diagnostics: dict, core=None) -> Optional[str]:
    """Generate a unified diff using the provided NEXUS CORE instance.

    Returns None (and the caller must report limitation) if no core is available
    or the model fails. Never returns a fake patch.
    """
    if core is None:
        return None
    try:
        prompt = (
            "Jesteś asystentem naprawiającym kod. Na podstawie diagnostyki "
            "przygotuj minimalny unified diff (format git). "
            "Zmieniaj tylko pliki w nexus_ui/, nexus_core/, backend/, nexus_ghost/ lub tests/. "
            "Nie używaj ścieżek absolutnych ani .. . "
            "Zwróć wyłącznie patch, bez komentarzy.\n\n"
            f"Plan: {plan.get('message_excerpt', '')}\n"
            f"Diagnostyka: {str(diagnostics)[:2000]}"
        )
        # Use the core's answer method if available
        if hasattr(core, "answer"):
            import asyncio
            result = asyncio.get_event_loop().run_until_complete(
                core.answer(prompt, preferred_model="auto")
            )
            text = result.get("answer") or result.get("reply") or ""
            ok, _ = validate_unified_diff(text)
            return text if ok else None
    except Exception:
        return None
    return None


def describe_limitation() -> str:
    return (
        "Ghost Hand przygotował izolowane środowisko. "
        "Automatyczne generowanie patcha wymaga dostępnego modelu AI. "
        "Jeśli model nie jest skonfigurowany lub nie zwrócił poprawnego diff, "
        "potrzebna jest ręczna poprawka."
    )
