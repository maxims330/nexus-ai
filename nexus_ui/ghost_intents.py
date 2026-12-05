"""Shared, dependency-free intent classification for Ghost Hand."""

from __future__ import annotations

import re


_PLAN_CONFIRMATION_RE = re.compile(
    r"(?<!\w)(?:potwierdź|potwierdz|confirm)\s+plan_id\s*[:=]\s*[0-9a-f]{8,64}(?!\w)",
    re.IGNORECASE,
)
_REPAIR_COMMAND_RE = re.compile(
    r"(?:^|[.!?]\s*)(?:(?:proszę|prosze)\s+)?napraw(?:ić|ic)?\b"
    r"|(?:chcę żebyś|chce zebys)\s+napraw(?:ił|ila|ić|ic)\b",
    re.IGNORECASE,
)
_REPAIR_PHRASES = (
    "mam błąd", "mam blad", "nie działa", "nie dziala",
    "crash", "wywala", "bug", "error", "raport diagnostyczny",
    "traceback", "logi diagnostyczne", "ghost hand",
)
_FEATURE_ACTION = (
    r"(?:dod\w*|stwórz\w*|stworz\w*|utwórz\w*|utworz\w*|"
    r"zrób\w*|zrob\w*|zaimplementuj\w*|zaprogramuj\w*|"
    r"rozbuduj\w*|napisz\w*|add|create|implement|build)"
)
_FEATURE_TARGET = (
    r"(?:funkcj\w*|moduł\w*|modul\w*|ekran\w*|przycisk\w*|"
    r"endpoint\w*|integracj\w*|obsług\w*|obslug\w*|"
    r"możliwoś\w*|mozliwos\w*|feature\w*|module\w*|"
    r"function\w*|screen\w*|button\w*|tool\w*)"
)
_FEATURE_ACTION_TARGET_RE = re.compile(
    r"\b" + _FEATURE_ACTION + r"\b.{0,120}\b" + _FEATURE_TARGET + r"\b",
    re.IGNORECASE | re.DOTALL,
)
_FEATURE_WANT_TARGET_RE = re.compile(
    r"\b(?:chcę|chce|chciałbym|chcialbym|potrzebuję|potrzebuje)\b"
    r".{0,80}\b" + _FEATURE_TARGET + r"\b",
    re.IGNORECASE | re.DOTALL,
)
_FEATURE_TARGET_ACTION_RE = re.compile(
    r"\b" + _FEATURE_TARGET + r"\b.{0,80}\b" + _FEATURE_ACTION + r"\b",
    re.IGNORECASE | re.DOTALL,
)


def is_repair_request(message: str) -> bool:
    text = (message or "").strip().casefold()
    return bool(_REPAIR_COMMAND_RE.search(text)) or any(
        phrase in text for phrase in _REPAIR_PHRASES
    )


def is_feature_request(message: str) -> bool:
    text = (message or "").strip().casefold()
    return bool(
        _FEATURE_ACTION_TARGET_RE.search(text)
        or _FEATURE_WANT_TARGET_RE.search(text)
        or _FEATURE_TARGET_ACTION_RE.search(text)
    )


def needs_ghost_hand(message: str) -> bool:
    """Only explicit repair/feature requests and exact plan confirmations are routed."""
    text = (message or "").strip()
    return (
        bool(_PLAN_CONFIRMATION_RE.search(text))
        or is_repair_request(text)
        or is_feature_request(text)
    )
