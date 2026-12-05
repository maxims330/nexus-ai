"""Ghost Hand session token handling for chat requests.

Pure functions — no Kivy dependency. Safe to test without the full app.
"""

from __future__ import annotations

import re
import requests
from typing import Any, Callable, Dict, Optional, Tuple


_PLAN_CONFIRMATION_RE = re.compile(
    r"(?<!\\w)(?:potwierdź|potwierdz|confirm)\\s+plan_id\\s*[:=]\\s*[0-9a-f]{8,64}(?!\\w)",
    re.IGNORECASE,
)
_REPAIR_COMMAND_RE = re.compile(
    r"(?:^|[.!?]\\s*)(?:(?:proszę|prosze)\\s+)?napraw(?:ić|ic)?\\b"
    r"|(?:chcę żebyś|chce zebys)\\s+napraw(?:ił|ila|ić|ic)\\b",
    re.IGNORECASE,
)
_REPAIR_PHRASES = (
    "mam błąd", "mam blad", "nie działa", "nie dziala",
    "crash", "wywala", "bug", "error", "raport diagnostyczny",
    "traceback", "logi diagnostyczne", "ghost hand",
)
_FEATURE_ACTION = (
    r"(?:dod\\w*|stwórz\\w*|stworz\\w*|utwórz\\w*|utworz\\w*|"
    r"zrób\\w*|zrob\\w*|zaimplementuj\\w*|zaprogramuj\\w*|"
    r"rozbuduj\\w*|napisz\\w*|add|create|implement|build)"
)
_FEATURE_TARGET = (
    r"(?:funkcj\\w*|moduł\\w*|modul\\w*|ekran\\w*|przycisk\\w*|"
    r"endpoint\\w*|integracj\\w*|obsług\\w*|obslug\\w*|"
    r"możliwoś\\w*|mozliwos\\w*|feature\\w*|module\\w*|"
    r"function\\w*|screen\\w*|button\\w*|tool\\w*)"
)
_FEATURE_ACTION_TARGET_RE = re.compile(
    r"\\b" + _FEATURE_ACTION + r"\\b.{0,120}\\b" + _FEATURE_TARGET + r"\\b",
    re.IGNORECASE | re.DOTALL,
)
_FEATURE_WANT_TARGET_RE = re.compile(
    r"\\b(?:chcę|chce|chciałbym|chcialbym|potrzebuję|potrzebuje)\\b"
    r".{0,80}\\b" + _FEATURE_TARGET + r"\\b",
    re.IGNORECASE | re.DOTALL,
)
_FEATURE_TARGET_ACTION_RE = re.compile(
    r"\\b" + _FEATURE_TARGET + r"\\b.{0,80}\\b" + _FEATURE_ACTION + r"\\b",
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
    """Return True only for repair, feature-building, or explicit plan confirmation."""
    text = (message or "").strip()
    return bool(_PLAN_CONFIRMATION_RE.search(text)) or is_repair_request(text) or is_feature_request(text)


def get_or_refresh_session_token(base_url: str, current_token: Optional[str] = None) -> Optional[str]:
    """Return a valid session token, refreshing if needed. Never logs the token."""
    if current_token and len(current_token) >= 32:
        return current_token
    try:
        r = requests.post(base_url.rstrip("/") + "/ghost/session", timeout=15)
        if r.status_code == 200:
            data = r.json()
            token = data.get("session_token")
            if token and len(token) >= 32:
                return token
    except Exception:
        pass
    return None


def prepare_chat_payload(
    base_url: str,
    message: str,
    settings: Dict[str, Any],
    save_settings: Callable[[Dict[str, Any]], None],
) -> Tuple[Dict[str, Any], Optional[str]]:
    """Build payload and optionally attach session token for Ghost Hand messages.

    Returns (payload, error_message). error_message is set only on controlled failure.
    """
    payload: Dict[str, Any] = {"message": message}
    if not needs_ghost_hand(message):
        return payload, None

    token = get_or_refresh_session_token(base_url, settings.get("ghost_session_token"))
    if not token:
        return payload, "Nie udało się uzyskać tokena sesji Ghost Hand. Spróbuj ponownie."
    payload["session_id"] = token
    settings["ghost_session_token"] = token
    try:
        save_settings(settings)
    except Exception:
        return payload, "Nie udało się zapisać tokena sesji."
    return payload, None


def handle_invalid_session_retry(
    base_url: str,
    payload: Dict[str, Any],
    settings: Dict[str, Any],
    save_settings: Callable[[Dict[str, Any]], None],
    post_func: Callable,
) -> Tuple[Any, Optional[str]]:
    """If response indicates invalid_session, refresh token once and retry.

    Returns (response, error_message). Max one retry. Never leaks token.
    """
    response = post_func(base_url + "/chat", json=payload, timeout=120)
    if response.status_code != 200:
        return response, None
    try:
        data = response.json()
    except Exception:
        return response, None
    errors = data.get("errors") or []
    if not any(isinstance(e, dict) and e.get("code") == "invalid_session" for e in errors):
        return response, None

    # Invalid session — refresh once
    settings.pop("ghost_session_token", None)
    new_token = get_or_refresh_session_token(base_url, None)
    if not new_token:
        return response, "Nie udało się odnowić sesji Ghost Hand."
    payload["session_id"] = new_token
    settings["ghost_session_token"] = new_token
    try:
        save_settings(settings)
    except Exception:
        return response, "Nie udało się zapisać nowego tokena sesji."
    try:
        retry_response = post_func(base_url + "/chat", json=payload, timeout=120)
    except Exception as exc:
        return response, f"Ponowienie żądania nie powiodło się: {type(exc).__name__}"

    # Check the second response
    if retry_response.status_code >= 400:
        return retry_response, f"Ponowione żądanie zwróciło błąd HTTP {retry_response.status_code}."
    try:
        retry_data = retry_response.json()
    except Exception:
        return retry_response, "Ponowione żądanie zwróciło nieprawidłową odpowiedź."
    retry_errors = retry_data.get("errors") or []
    if any(isinstance(e, dict) and e.get("code") == "invalid_session" for e in retry_errors):
        return retry_response, "Sesja Ghost Hand pozostaje nieważna po odnowieniu. Spróbuj ponownie później."
    return retry_response, None
