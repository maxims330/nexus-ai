"""Optional API auth and in-memory rate limiting for /chat."""
from __future__ import annotations

import hmac
import ipaddress
import json
import os
import re
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Any, Deque, Dict, List, Optional

from fastapi import Header, HTTPException, Request


_MAX_TRACKED_CLIENTS = 4096
_RATE_EVENTS: Dict[str, Deque[float]] = defaultdict(deque)
_RATE_LOCK = Lock()


def configured_api_key() -> str:
    return (os.environ.get("NEXUS_API_KEY") or "").strip()


def rate_limit_per_minute() -> int:
    raw = (os.environ.get("NEXUS_RATE_LIMIT_PER_MINUTE") or "30").strip()
    try:
        value = int(raw)
    except ValueError:
        return 30
    return max(1, min(value, 600))


def _trust_proxy() -> bool:
    raw = (os.environ.get("NEXUS_TRUST_PROXY") or "").strip().lower()
    return raw in {"1", "true", "yes"}


def _client_key(request: Request) -> str:
    """Identify the real caller without bucketing everyone by Render's proxy.

    Cloudflare sets CF-Connecting-IP to the visitor address before Render's
    reverse proxies. Do not use the right-most X-Forwarded-For value: that is
    a proxy hop, and trusting arbitrary XFF values can also be spoofed.
    """
    if _trust_proxy():
        for header in ("cf-connecting-ip", "true-client-ip"):
            candidate = (request.headers.get(header) or "").strip()
            if candidate:
                try:
                    return str(ipaddress.ip_address(candidate))
                except ValueError:
                    continue
    # Safe fallback when the trusted edge header is absent or invalid.
    if request.client and request.client.host:
        return request.client.host[:128]
    return "unknown"


def enforce_rate_limit(request: Request) -> None:
    limit = rate_limit_per_minute()
    key = _client_key(request)
    now = time.monotonic()
    window = 60.0
    with _RATE_LOCK:
        if len(_RATE_EVENTS) > _MAX_TRACKED_CLIENTS:
            stale = [
                name for name, bucket in _RATE_EVENTS.items()
                if not bucket or now - bucket[-1] > window
            ]
            for name in stale:
                _RATE_EVENTS.pop(name, None)
            overflow = len(_RATE_EVENTS) - _MAX_TRACKED_CLIENTS
            if overflow > 0:
                for name in list(_RATE_EVENTS)[:overflow]:
                    _RATE_EVENTS.pop(name, None)
        bucket = _RATE_EVENTS[key]
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        if not bucket:
            _RATE_EVENTS.pop(key, None)
            bucket = _RATE_EVENTS[key]
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Zbyt wiele żądań. Spróbuj ponownie za chwilę.",
            )
        bucket.append(now)


def _keys_match(provided: str, expected: str) -> bool:
    left = provided.encode("utf-8")
    right = expected.encode("utf-8")
    if len(left) != len(right):
        return False
    return hmac.compare_digest(left, right)


def configured_dev_api_key() -> str:
    return os.environ.get("NEXUS_DEV_API_KEY", "").strip()


def enforce_dev_api_key(
    x_nexus_dev_key: Optional[str] = Header(default=None, alias="X-Nexus-Dev-Key"),
) -> None:
    """Require a dedicated dev key. Missing configuration is a closed door.

    Chat keeps using NEXUS_API_KEY. An empty dev key must not fall open the
    way an empty chat key does, because /dev can apply file changes.
    """
    expected = configured_dev_api_key()
    if not expected:
        raise HTTPException(status_code=404, detail="Not found")
    provided = (x_nexus_dev_key or "").strip()
    if not provided or not _keys_match(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Brak lub nieprawidłowy klucz NEXUS DEV.",
        )


def enforce_api_key(
    x_nexus_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> None:
    """If NEXUS_API_KEY is set, require X-Nexus-Api-Key or a Bearer token.

    An empty env var leaves access open so already installed APKs keep working.
    """
    expected = configured_api_key()
    if not expected:
        return

    provided = (x_nexus_api_key or "").strip()
    if not provided and authorization:
        auth = authorization.strip()
        if auth.lower().startswith("bearer "):
            provided = auth[7:].strip()

    if not provided or not _keys_match(provided, expected):
        raise HTTPException(
            status_code=401,
            detail="Brak lub nieprawidłowy klucz API NEXUS.",
        )


def models_configured() -> bool:
    """True when NEXUS_FREE_MODELS parses and loads at least one valid provider."""
    try:
        from nexus_core.engine import NexusCore

        core = NexusCore.from_env()
        return bool(core.providers)
    except (ValueError, TypeError, OSError):
        return False



_PUBLIC_MODEL_LABEL_RE = re.compile(r"^[A-Za-z0-9@][A-Za-z0-9@._:/+-]{0,63}$")
_SECRET_LIKE_MODEL_RE = re.compile(
    r"(?i)(?:^sk-[a-z0-9_-]{8,}$|^gsk_[a-z0-9_-]{8,}$|"
    r"bearer\s|api[_-]?key|access[_-]?token|secret)"
)
_HOST_LIKE_MODEL_RE = re.compile(
    r"(?i)^(?:[a-z0-9-]+(?:\.[a-z0-9-]+)*\.[a-z]{2,}(?::\d{1,5})?(?:/.*)?|"
    r"(?:\d{1,3}\.){3}\d{1,3}(?::\d{1,5})?)$"
)


def public_model_labels(names: List[str]) -> List[str]:
    """Project deployment-controlled provider/model names to safe public labels.

    This is deliberately separate from internal routing names. Public endpoints
    must not echo URLs, environment-variable names, secret-like values or
    control characters supplied through NEXUS_FREE_MODELS.
    """
    labels: List[str] = []
    for index, raw in enumerate(names):
        value = raw.strip() if isinstance(raw, str) else ""
        safe = bool(value) and len(value) <= 64
        safe = safe and _PUBLIC_MODEL_LABEL_RE.fullmatch(value) is not None
        safe = safe and not _SECRET_LIKE_MODEL_RE.search(value)
        safe = safe and not _HOST_LIKE_MODEL_RE.fullmatch(value)
        if safe:
            try:
                ipaddress.ip_address(value.strip("[]"))
            except ValueError:
                pass
            else:
                safe = False
        safe = safe and "://" not in value and "//" not in value and "=" not in value
        safe = safe and ("@" not in value or value.startswith("@cf/"))
        labels.append(value if safe else "provider-{}".format(index + 1))
    return labels


def model_pool_status() -> Dict[str, Any]:
    """Secret-free inventory of NEXUS_FREE_MODELS for /health diagnostics.

    Lists provider names and whether their api_key_env vars are present.
    Never returns key values — only env *names* that are missing.
    """
    raw = os.environ.get("NEXUS_FREE_MODELS", "[]")
    listed: List[str] = []
    with_keys = 0
    missing_key_envs: List[str] = []
    try:
        entries = json.loads(raw)
    except json.JSONDecodeError:
        return {
            "models": [],
            "models_count": 0,
            "models_with_keys": 0,
            "models_ready": False,
            "missing_key_envs": [],
            "config_error": "invalid_json",
        }
    if not isinstance(entries, list):
        return {
            "models": [],
            "models_count": 0,
            "models_with_keys": 0,
            "models_ready": False,
            "missing_key_envs": [],
            "config_error": "not_a_list",
        }
    for item in entries:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name") or "").strip()
        if not name:
            name = str(item.get("model") or "").strip()
        if not name:
            continue
        listed.append(name)
        key_env = str(item.get("api_key_env") or "").strip()
        if key_env and (os.environ.get(key_env) or "").strip():
            with_keys += 1
        elif key_env and key_env not in missing_key_envs:
            missing_key_envs.append(key_env)
    return {
        "models": listed,
        "public_models": public_model_labels(listed),
        "models_count": len(listed),
        "models_with_keys": with_keys,
        "models_ready": models_configured(),
        "missing_key_envs": missing_key_envs,
        "config_error": "",
    }
