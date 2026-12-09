"""On-device chat commands: notes, todos, reminders, timers."""

from __future__ import annotations

import re
from typing import Any, Optional

try:
    from android_intents import (
        has_unsupported_alarm_date,
        parse_alarm_message,
        parse_timer_message,
        set_alarm,
        set_timer,
    )
    from notes_store import NotesStore
except ImportError:  # pragma: no cover - repo layout vs APK flat layout
    from phone.android_intents import (
        has_unsupported_alarm_date,
        parse_alarm_message,
        parse_timer_message,
        set_alarm,
        set_timer,
    )
    from phone.notes_store import NotesStore

# Verbs ("zanotuj", "dodaj do listy") may be followed directly by text. Bare
# nouns ("notatka", "zadanie", "todo") only count as commands with an explicit
# ":" / "-" separator, so "Zadanie z matematyki: ..." still reaches the AI.
_NOTE_RE = re.compile(
    r"(?is)^\s*(?:(?:zanotuj|zapisz\s+notatk[eę])\b\s*[:\-–]?|notatka\s*[:\-–])\s*(.+)$"
)
_TODO_RE = re.compile(
    r"(?is)^\s*(?:dodaj\s+do\s+listy\b\s*[:\-–]?|(?:todo|zadanie)\s*[:\-–])\s*(.+)$"
)
_SHOW_LIST_RE = re.compile(
    r"(?is)^\s*(?:pokaż\s+listę|pokaz\s+liste|lista\s+zadań|lista\s+zadan|"
    r"moje\s+notatki|pokaż\s+notatki|pokaz\s+notatki)\s*[?.!]?\s*$"
)


def try_client_command(message: str, store: NotesStore) -> Optional[dict[str, Any]]:
    """Handle local-only everyday commands. Returns answer dict or None."""
    text = (message or "").strip()
    if not text:
        return None

    match = _NOTE_RE.match(text)
    if match:
        try:
            note = store.add_note(match.group(1).strip())
        except (RuntimeError, OSError, ValueError) as exc:
            return _storage_error(exc)
        return _ok("Zanotowano: {}".format(note["text"]), kind="note")

    match = _TODO_RE.match(text)
    if match:
        try:
            item = store.add_todo(match.group(1).strip())
        except (RuntimeError, OSError, ValueError) as exc:
            return _storage_error(exc)
        return _ok("Dodano do listy: {}".format(item["text"]), kind="todo")

    if _SHOW_LIST_RE.match(text):
        return _ok(store.format_list(), kind="list")

    if has_unsupported_alarm_date(text):
        return _ok(
            "Android może ustawić alarm o konkretnej godzinie, ale ta wersja nie obsługuje "
            "wyboru dnia. Nie ustawiłem alarmu. Podaj samą godzinę, np. "
            "„przypomnij mi o 8:00”, albo ustaw datę ręcznie w aplikacji Zegar.",
            kind="alarm_date_unsupported",
        )

    alarm = parse_alarm_message(text)
    if alarm is not None:
        hour, minute, label = alarm
        result = set_alarm(hour, minute, label)
        return _ok(result.message, kind="alarm", extra={"platform": result.platform})

    timer = parse_timer_message(text)
    if timer is not None:
        seconds, label = timer
        result = set_timer(seconds, label)
        return _ok(result.message, kind="timer", extra={"platform": result.platform})

    return None


def _storage_error(exc: Exception) -> dict[str, Any]:
    """Turn local persistence failures into a visible reply, not a UI crash."""
    if isinstance(exc, RuntimeError):
        detail = str(exc)
    else:
        detail = "problem systemowy: {}".format(type(exc).__name__)
    return _ok(
        "Nie udało się bezpiecznie zapisać notatki lub zadania. "
        "Nie zamykam aplikacji. {}".format(detail),
        kind="storage_error",
    )


def _ok(answer: str, *, kind: str, extra: dict | None = None) -> dict[str, Any]:
    payload = {
        "answer": answer,
        "mode": "local_client",
        "local_kind": kind,
        "models_used": ["local:client"],
    }
    if extra:
        payload.update(extra)
    return payload
