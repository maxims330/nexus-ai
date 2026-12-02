
# nexus_ui/ghost_session.py
"""Secure local storage for Ghost Hand session token.

Token is stored only in app settings (not in conversation history).
Never logged.
"""

from __future__ import annotations

import requests
from typing import Optional


def get_or_refresh_session_token(base_url: str, current_token: Optional[str] = None) -> Optional[str]:
    """Return a valid session token, refreshing if needed.

    Does not log the token.
    """
    if current_token and len(current_token) >= 32:
        # Quick validation by attempting a no-op or just reuse; backend validates on use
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
