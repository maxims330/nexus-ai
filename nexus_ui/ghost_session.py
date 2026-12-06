"""Ghost Hand session token handling for chat requests.

Pure functions — no Kivy dependency. Safe to test without the full app.
"""

from __future__ import annotations

import requests
from typing import Any, Callable, Dict, Optional, Tuple


def _client_headers(settings: Dict[str, Any]) -> Dict[str, str]:
    token = str((settings or {}).get("client_token") or "").strip()
    return {"X-NEXUS-Client-Token": token} if token else {}


def get_or_refresh_session_token(base_url: str, current_token: Optional[str] = None, client_token: Optional[str] = None) -> Optional[str]:
    """Return a valid session token, refreshing if needed. Never logs the token."""
    if current_token and len(current_token) >= 32:
        return current_token
    try:
        headers = {"X-NEXUS-Client-Token": str(client_token or "").strip()} if client_token else {}
        r = requests.post(base_url.rstrip("/") + "/ghost/session", headers=headers, timeout=15)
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
    lower = message.lower()
    needs_ghost = any(w in lower for w in ("napraw", "potwierd", "confirm", "plan_id"))
    if not needs_ghost:
        return payload, None

    token = get_or_refresh_session_token(base_url, settings.get("ghost_session_token"), settings.get("client_token"))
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
    headers = _client_headers(settings)
    response = post_func(base_url + "/chat", json=payload, headers=headers, timeout=120)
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
    new_token = get_or_refresh_session_token(base_url, None, settings.get("client_token"))
    if not new_token:
        return response, "Nie udało się odnowić sesji Ghost Hand."
    payload["session_id"] = new_token
    settings["ghost_session_token"] = new_token
    try:
        save_settings(settings)
    except Exception:
        return response, "Nie udało się zapisać nowego tokena sesji."
    try:
        retry_response = post_func(base_url + "/chat", json=payload, headers=headers, timeout=120)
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
