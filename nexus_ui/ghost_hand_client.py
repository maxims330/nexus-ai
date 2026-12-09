"""Ghost Hand client helpers for the Ari nexus_ui app (no Kivy).

Routes explicit repair / confirm commands to POST /ghost-hand.
Design/UI trees stay blocked server-side; this only restores the phone wire-up.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional

_CONFIRM_RE = re.compile(
    r"(?:^|\s)(?:potwierdź|potwierdz|confirm)\s+plan_id\s*[:=]\s*([a-f0-9]{8,})\b",
    re.IGNORECASE,
)
_NAPRAW_RE = re.compile(r"\bnapraw(?:ić|ic|ił|ila)?\b", re.IGNORECASE)
_FIX_RE = re.compile(r"\bfix\s+(?:the\s+)?(?:error|bug)\b", re.IGNORECASE)


def should_route_to_ghost_hand(
    message: str, capabilities: Optional[Mapping[str, Any]] = None
) -> bool:
    """True when the turn should hit /ghost-hand instead of /chat."""
    text = (message or "").strip()
    if not text:
        return False
    caps = capabilities if isinstance(capabilities, Mapping) else {}
    # Explicit false from /health means skip; missing/unknown still try (503 → chat).
    if caps.get("ghost_hand") is False:
        return False
    if _CONFIRM_RE.search(text):
        return True
    lower = text.lower()
    if "ghost hand" in lower:
        return True
    if _NAPRAW_RE.search(text) or _FIX_RE.search(text):
        return True
    return False


def extract_plan_id(message: str) -> Optional[str]:
    match = _CONFIRM_RE.search(message or "")
    return match.group(1) if match else None


def ghost_hand_reply_text(data: Mapping[str, Any]) -> str:
    """Normalize /ghost-hand JSON into chat text."""
    if not isinstance(data, Mapping):
        return str(data)
    for key in ("reply", "message"):
        value = data.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    status = data.get("status")
    plan_id = data.get("plan_id")
    parts = []
    if status:
        parts.append("Ghost Hand: {}".format(status))
    if plan_id:
        parts.append("plan_id={}".format(plan_id))
    return " · ".join(parts) if parts else str(data)


def format_ghost_hand_status(capabilities: Optional[Mapping[str, Any]]) -> str:
    caps = capabilities if isinstance(capabilities, Mapping) else {}
    flag = caps.get("ghost_hand")
    if flag is True:
        publish = caps.get("ghost_hand_publish")
        pub = "publish=tak" if publish else "publish=nie"
        return "Ghost Hand: tak ({})".format(pub)
    if flag is False:
        return "Ghost Hand: nie"
    return "Ghost Hand: ?"
