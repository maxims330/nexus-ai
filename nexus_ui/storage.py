"""Local JSON persistence and HTTPS URL validation for NEXUS mobile."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    "api_url": "https://nexus-ai-backend-4z66.onrender.com",
    "preferred_model": "auto",
    "response_length": "balanced",
    "thinking_mode": "standard",
    "multi_brain": False,
    "theme": "mint",
    "ghost_session_token": "",
    "client_token": "",
}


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
    """Write JSON atomically so a process exit cannot leave a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
    try:
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write(payload)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(str(temporary), str(path))
    finally:
        try:
            temporary.unlink(missing_ok=True)
        except OSError:
            pass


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
    return cleaned[-100:]


def sanitize_memory(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    items = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            items.append(item.strip()[:500])
    return items[:50]
