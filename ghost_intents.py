"""Conservative, dependency-free intent classification for NEXUS Ghost Hand.

Capability questions are informational and must never start diagnostics or a repair.
Executable intents require an explicit NEXUS context, not merely a reference to
third-party software or a generic programming task.
"""
from __future__ import annotations

import re


_PLAN_CONFIRMATION_RE = re.compile(
    r"(?<!\w)(?:potwierdź|potwierdz|confirm)\s+plan_id\s*[:=]\s*[0-9a-f]{8,64}(?!\w)",
    re.IGNORECASE,
)
_CAPABILITY_RE = re.compile(
    r"(?is)\b(?:ghost\s*hand|auto[- ]?napraw(?:a|y|ę|ie|ianie)?|"
    r"automatyczn(?:a|ą|e)\s+napraw(?:a|ę|ianie)|"
    r"samodzieln\w*.{0,60}(?:napraw|poprawiać\s+błędy|poprawiac\s+bledy))\b"
)
_CAPABILITY_QUESTION_RE = re.compile(
    r"(?is)\b(?:czy|co|jak|jakie|masz|potrafisz|możesz|mozesz|"
    r"działa|dziala|umie|robi)\b"
)
_NEXUS_CONTEXT_RE = re.compile(
    r"(?i)\b(?:nexus(?:[-_ ]?ai)?|nexus[-_ ]?ui)\b"
)
_SOFTWARE_SCOPE_RE = re.compile(
    r"(?i)\b(?:aplikacj\w*|apk|android|backend\w*|serwer\w*|"
    r"repo(?:zytorium)?|projekt\w*|kod(?:zie|u)?|czat\w*|czac\w*|rozmow\w*|"
    r"workflow|build(?:zie|a)?|api|program(?:u|ie)?)\b"
)
_REPAIR_COMMAND_RE = re.compile(
    r"(?i)(?:^|[.!?,;:]\s*)(?:(?:proszę|prosze)\s+)?"
    r"(?:napraw(?:ić|ic)?|usuń\s+błąd|usun\s+blad|"
    r"fix(?:\s+the)?\s+(?:bug|error))\b"
    r"|^\s*nexus(?:[-_ ]?ai)?[,;:]?\s+(?:(?:proszę|prosze)\s+)?napraw(?:ić|ic)?\b"
    r"|\bchcę\s+żebyś\s+napraw(?:ił|iła|ić)\b"
    r"|\bchce\s+zebys\s+napraw(?:il|ila|ic)\b"
)
_REPAIR_CONTEXT_RE = re.compile(
    r"(?i)\b(?:błąd|blad|bug|error|crash|craszuje|wywala|"
    r"nie\s+działa|nie\s+dziala|traceback|log(?:i|ów|ow)?)\b"
)
_FEATURE_ACTION_RE = re.compile(
    r"(?i)\b(?:dodaj|stwórz|stworz|utwórz|utworz|zaimplementuj|"
    r"zaprogramuj|rozbuduj|implement|create|build)\b"
)
_FEATURE_TARGET_RE = re.compile(
    r"(?i)\b(?:funkcj\w*|moduł\w*|modul\w*|endpoint\w*|"
    r"integracj\w*|ekran\w*|przycisk\w*|narzędzi\w*|"
    r"narzedzi\w*|feature\w*|module\w*|api)\b"
)


def is_capability_question(message: str) -> bool:
    """Identify questions about Ghost Hand without routing them to repair."""
    text = (message or "").strip()
    if not text or not _NEXUS_CONTEXT_RE.search(text):
        return False
    if not _CAPABILITY_RE.search(text):
        return False
    return bool(_CAPABILITY_QUESTION_RE.search(text) or "?" in text)


def is_repair_request(message: str) -> bool:
    """Require explicit NEXUS context and a software-specific fault report."""
    text = (message or "").strip()
    if not text or is_capability_question(text):
        return False
    if not _NEXUS_CONTEXT_RE.search(text) or not _SOFTWARE_SCOPE_RE.search(text):
        return False
    return bool(
        _REPAIR_COMMAND_RE.search(text)
        or _REPAIR_CONTEXT_RE.search(text)
    )


def is_feature_request(message: str) -> bool:
    """Detect explicit NEXUS feature work, not generic programming requests."""
    text = (message or "").strip()
    if not text or is_capability_question(text):
        return False
    if not _NEXUS_CONTEXT_RE.search(text) or not _SOFTWARE_SCOPE_RE.search(text):
        return False
    return bool(_FEATURE_ACTION_RE.search(text) and _FEATURE_TARGET_RE.search(text))


def classify_ghost_intent(message: str) -> str | None:
    """Return capability, confirmation, repair, feature, or None."""
    text = (message or "").strip()
    # An exact, unambiguous plan confirmation must never be shadowed by
    # capability wording elsewhere in the same message.
    if _PLAN_CONFIRMATION_RE.search(text):
        return "confirmation"
    if is_capability_question(text):
        return "capability"
    if is_repair_request(text):
        return "repair"
    if is_feature_request(text):
        return "feature"
    return None


def needs_ghost_hand(message: str) -> bool:
    """Only executable intents route to Ghost Hand; capability stays informational."""
    return classify_ghost_intent(message) in {"confirmation", "repair", "feature"}
