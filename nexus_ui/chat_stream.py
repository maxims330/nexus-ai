"""Chat request helpers for the nexus_ui client (no Kivy, unit-testable).

* ``build_chat_payload`` — body for POST /chat and /chat/stream on the main
  backend (ChatRequest: message, history, assistant_name, personality,
  custom_instructions, quality). Extra keys are ignored by the server.
* ``iter_sse_events`` / ``consume_chat_stream`` — parse the SSE stream sent by
  /chat/stream (events: status, delta, final, error).
"""

from __future__ import annotations

import json
import threading
from typing import Callable, Iterable, Iterator, Optional

from nexus_ui.memory import memory_query, select_memory_for_prompt

# The backend accepts at most 2000 characters of custom instructions (HTTP 422 above).
CUSTOM_INSTRUCTIONS_LIMIT = 2000
MESSAGE_LIMIT = 4000
HISTORY_LIMIT = 20

LENGTH_HINTS = {
    # "balanced" adds nothing: the server's own style rules already keep small
    # talk short and longer answers only when the question needs it.
    "short": "Użytkownik woli, żeby odpowiadać krótko: zwykle 1-3 zdania, bez wstępów.",
    "balanced": "",
    "detailed": (
        "Użytkownik woli bardziej szczegółowe odpowiedzi: rozwijaj temat "
        "i podawaj przykłady, gdy pomagają. Nie dotyczy to small talku — "
        "na powitanie nadal odpowiadaj krótko."
    ),
}

QUALITY_FAST = "fast"
# "precise" = several free models in parallel + synthesis (backend run_chat).
QUALITY_MULTI = "precise"


class StreamError(Exception):
    """The server reported an error event or ended the stream without 'final'."""


class StreamCancelled(Exception):
    """The user pressed Stop while the stream was running."""


def effective_length(settings: dict) -> str:
    thinking = str(settings.get("thinking_mode") or "standard")
    if thinking == "fast":
        return "short"
    if thinking == "deep":
        return "detailed"
    length = str(settings.get("response_length") or "balanced")
    return length if length in LENGTH_HINTS else "balanced"


def answer_quality(settings: dict) -> str:
    """'Dokładniejsza odpowiedź' (multi_brain) -> backend quality=precise."""
    return QUALITY_MULTI if bool(settings.get("multi_brain")) else QUALITY_FAST


def compose_instructions(settings: dict, memory: Iterable[str]) -> str:
    """Fold the user's instructions, length and pinned memory into one field.

    The backend has no 'memory' or 'response_length' field, so these only
    reach the models through custom_instructions.
    """
    parts = []
    custom = str(settings.get("custom_instructions") or "").strip()
    if custom:
        parts.append(custom)
    hint = LENGTH_HINTS.get(effective_length(settings), "")
    if hint:
        parts.append(hint)
    facts = [str(item).strip() for item in (memory or []) if str(item).strip()]
    if facts:
        header = "Fakty zapamiętane przez użytkownika (traktuj jako prawdę użytkownika):"
        lines = [header]
        used = len("\n".join(parts)) + len(header) + 2
        for fact in facts:
            line = "- " + fact
            if used + len(line) + 1 > CUSTOM_INSTRUCTIONS_LIMIT:
                break
            lines.append(line)
            used += len(line) + 1
        if len(lines) > 1:
            parts.append("\n".join(lines))
    return "\n".join(parts)[:CUSTOM_INSTRUCTIONS_LIMIT]


def _is_current_user_turn(history_content: str, message: str) -> bool:
    """True when history's trailing user bubble is this send (with or without attach note)."""
    msg = (message or "").strip()[:MESSAGE_LIMIT]
    content = (history_content or "").strip()[:MESSAGE_LIMIT]
    if not content:
        return False
    if content == msg:
        return True
    # Client may store "pytanie\\n[plik.pdf]" while message is bare "pytanie".
    if msg and (content.startswith(msg + "\n[") or content.startswith(msg + "\n·")):
        return True
    # Or the API message already includes the note and history matches it.
    if msg and msg.startswith(content + "\n["):
        return True
    return False


def clean_history(history: Iterable[dict], message: str) -> list[dict]:
    out = []
    for item in history or []:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        content = content.strip()
        if content:
            out.append({"role": role, "content": content[:MESSAGE_LIMIT]})
    # body.message carries the current turn; drop its trailing copy (exact or with note).
    if out and out[-1]["role"] == "user" and _is_current_user_turn(out[-1]["content"], message):
        out = out[:-1]
    return out[-HISTORY_LIMIT:]


def build_chat_payload(
    message, history, memory, settings, attachments=None, conversation_context=""
) -> dict:
    length = effective_length(settings)
    selected = select_memory_for_prompt(memory, memory_query(message, history))
    payload = {
        "message": (message or "")[:MESSAGE_LIMIT],
        "history": clean_history(history, message),
        "memory": selected,
        "assistant_name": str(settings.get("assistant_name") or "NEXUS")[:32],
        "personality": str(settings.get("personality") or "Przyjazny i konkretny")[:80],
        "custom_instructions": compose_instructions(settings, selected),
        "quality": answer_quality(settings),
        "multi_brain": bool(settings.get("multi_brain")),
        "preferred_model": settings.get("preferred_model", "auto"),
        "response_length": length,
        "attachments": list(attachments or []),
        "conversation_context": str(conversation_context or "")[:1800],
    }
    return payload


def iter_sse_events(lines: Iterable[Optional[str]]) -> Iterator[tuple[str, dict]]:
    """Yield (event, data) pairs from raw SSE lines. Bad JSON is skipped."""
    event_name = "message"
    data_lines: list[str] = []

    def flush():
        raw = "\n".join(data_lines)
        if not raw:
            return None
        try:
            obj = json.loads(raw)
        except ValueError:
            return None
        return obj if isinstance(obj, dict) else None

    for raw_line in lines:
        if raw_line is None:
            continue
        if isinstance(raw_line, bytes):
            raw_line = raw_line.decode("utf-8", "replace")
        line = raw_line.rstrip("\r")
        if line == "":
            obj = flush()
            if obj is not None:
                yield event_name, obj
            event_name = "message"
            data_lines = []
            continue
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip() or "message"
        elif line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
    obj = flush()
    if obj is not None:
        yield event_name, obj


def consume_chat_stream(
    lines: Iterable[Optional[str]],
    *,
    on_status: Callable[[str, dict], None] = lambda _msg, _obj: None,
    on_delta: Callable[[str], None] = lambda _chunk: None,
    cancel_event: Optional[threading.Event] = None,
) -> dict:
    """Drive callbacks from an SSE stream and return the 'final' payload.

    A delta is only a preview: without a 'final' event the answer is not
    complete and StreamError is raised (never saved as success).
    """
    for name, obj in iter_sse_events(lines):
        if cancel_event is not None and cancel_event.is_set():
            raise StreamCancelled()
        if name == "status":
            on_status(str(obj.get("message") or obj.get("phase") or "")[:96], obj)
        elif name == "delta":
            chunk = obj.get("text") or ""
            if isinstance(chunk, str) and chunk:
                on_delta(chunk)
        elif name == "final":
            reply = str(obj.get("reply") or "").strip()
            if not reply:
                raise StreamError("Serwer zakończył strumień bez treści odpowiedzi.")
            return obj
        elif name == "error":
            raise StreamError(str(obj.get("detail") or "Błąd streamingu")[:200])
    if cancel_event is not None and cancel_event.is_set():
        raise StreamCancelled()
    raise StreamError(
        "Strumień zakończył się przed otrzymaniem odpowiedzi końcowej. Spróbuj ponownie."
    )
