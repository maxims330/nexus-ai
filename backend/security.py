"""Optional API auth and in-memory rate limiting for /chat."""
from __future__ import annotations

import hmac
import os
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict, Optional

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
    """Identify the caller for the rate limit.

    X-Forwarded-For is used only when NEXUS_TRUST_PROXY is set (Render).
    The last hop is the address appended by the proxy. The left-most value
    is client-supplied and must not be the bucket key.
    """
    if _trust_proxy():
        forwarded = request.headers.get("x-forwarded-for", "")
        parts = [part.strip() for part in forwarded.split(",") if part.strip()]
        if parts:
            return parts[-1][:128]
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
    """True when NEXUS_FREE_MODELS parses and loads at least one provider."""
    try:
        from nexus_core.engine import NexusCore

        core = NexusCore.from_env()
        return bool(core.providers)
    except (ValueError, TypeError, OSError):
        return False
