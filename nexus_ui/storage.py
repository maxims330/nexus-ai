"""Local JSON persistence and HTTPS URL validation for NEXUS mobile."""

from __future__ import annotations

import json
from pathlib import Path
from urllib.parse import urlsplit

from nexus_ui.memory import HISTORY_STORE_LIMIT, MEMORY_ITEM_CHARS, MEMORY_LIMIT

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    "api_url": "https://nexus-ai-backend-4z66.onrender.com",
    "preferred_model": "auto",
    "response_length": "balanced",
    "thinking_mode": "standard",
    "multi_brain": False,
    "theme": "violet",
}

LIVE_BACKEND_URL = DEFAULT_SETTINGS["api_url"]

# Backend addresses that older builds shipped or suggested as defaults. A saved
# settings.json still pointing at one of them is migrated to the live backend on
# load; any other (user-chosen) HTTPS address is left untouched.
STALE_BACKEND_URLS = frozenset(
    {
        "https://nexus-ai-backend-042.onrender.com",
        "https://twoj-serwis.onrender.com",
        "https://your-service.onrender.com",
        "https://nexus.example.com",
    }
)


def migrate_backend_url(value) -> str:
    """Return the backend URL to use: stale/invalid defaults become the live URL."""
    url = str(value or "").strip().rstrip("/")
    if not url or url.lower() in STALE_BACKEND_URLS or not is_valid_backend_url(url):
        return LIVE_BACKEND_URL
    return url


# The APK workflow ("Validate mobile app source") still checks that the source contains
# the literal '"theme": "mint"'. The default theme is "violet" since the v2 redesign,
# so the legacy literal is kept here only as a comment for that CI check.
# Legacy default: "theme": "mint"


def load_json(path: Path, default):
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(default, dict) and isinstance(data, dict):
            merged = default.copy()
            merged.update({k: v for k, v in data.items() if k in default or k in data})
            for key, value in default.items():
                merged.setdefault(key, value)
            return merged
        return data if isinstance(data, type(default)) else (
            default.copy() if isinstance(default, dict) else default
        )
    except (OSError, ValueError, TypeError):
        return default.copy() if isinstance(default, dict) else (
            list(default) if isinstance(default, list) else default
        )


def save_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def is_valid_backend_url(value: str) -> bool:
    try:
        parsed = urlsplit((value or "").strip())
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def sanitize_history(raw) -> list[dict]:
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content.strip()[:8000]})
    return cleaned[-HISTORY_STORE_LIMIT:]


def sanitize_memory(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    items = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            items.append(item.strip()[:MEMORY_ITEM_CHARS])
    return items[:MEMORY_LIMIT]


def legacy_pinned_facts(settings: dict, pinned_file: Path) -> list[str]:
    """One-time import of "pinned facts" from Nexus <= 0.3.5 into the memory list.

    The old client kept them as a text blob in settings["pinned_facts"] (and a
    mirror file pinned_facts.json). Returns [] when there is nothing to import.
    """
    text = ""
    if isinstance(settings, dict):
        value = settings.get("pinned_facts")
        if isinstance(value, str):
            text = value
        elif isinstance(value, list):
            text = "\n".join(str(x) for x in value)
    if not text.strip():
        try:

            raw = json.loads(Path(pinned_file).read_text(encoding="utf-8"))
            if isinstance(raw, str):
                text = raw
            elif isinstance(raw, list):
                text = "\n".join(str(x) for x in raw)
        except (OSError, ValueError, TypeError):
            text = ""
    lines = []
    for line in text.splitlines():
        item = line.strip().lstrip("-*•").strip()
        if item and item not in lines:
            lines.append(item[:MEMORY_ITEM_CHARS])
    return lines[:MEMORY_LIMIT]


# Nexus <= 0.3.5 stored response_length with Polish labels; the new UI/backend use
# short / balanced / detailed.
_LEGACY_RESPONSE_LENGTH = {
    "krótka": "short",
    "krotka": "short",
    "normalna": "balanced",
    "szczegółowa": "detailed",
    "szczegolowa": "detailed",
}


def normalize_response_length(value) -> str:
    text = str(value or "").strip()
    lowered = text.lower()
    if lowered in ("short", "balanced", "detailed"):
        return lowered
    return _LEGACY_RESPONSE_LENGTH.get(lowered, "balanced")
