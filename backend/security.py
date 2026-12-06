"""Optional API auth and simple in-memory rate limiting for /chat."""
from __future__ import annotations

import os
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict, Optional

from fastapi import Header, HTTPException, Request


def configured_api_key() -> str:
    return (os.environ.get("NEXUS_API_KEY") or "").strip()


def rate_limit_per_minute() -> int:
    raw = (os.environ.get("NEXUS_RATE_LIMIT_PER_MINUTE") or "30").strip()
    try:
        value = int(raw)
    except ValueError:
        return 30
    return max(1, min(value, 600))


_RATE_EVENTS: Dict[str, Deque[float]] = defaultdict(deque)
_RATE_LOCK = Lock()


def _client_key(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()[:128] or "unknown"
    if request.client and request.client.host:
        return request.client.host[:128]
    return "unknown"


def enforce_rate_limit(request: Request) -> None:
    limit = rate_limit_per_minute()
    key = _client_key(request)
    now = time.monotonic()
    window = 60.0
    with _RATE_LOCK:
        bucket = _RATE_EVENTS[key]
        while bucket and now - bucket[0] > window:
            bucket.popleft()
        if len(bucket) >= limit:
            raise HTTPException(
                status_code=429,
                detail="Zbyt wiele żądań. Spróbuj ponownie za chwilę.",
            )
        bucket.append(now)


def enforce_api_key(
    request: Request,
    x_nexus_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> None:
    """If NEXUS_API_KEY is set, require matching X-Nexus-Api-Key or Bearer token.

    When the env var is empty, auth is disabled so existing APK installs keep working.
    """
    expected = configured_api_key()
    if not expected:
        return

    provided = (x_nexus_api_key or "").strip()
    if not provided and authorization:
        auth = authorization.strip()
        if auth.lower().startswith("bearer "):
            provided = auth[7:].strip()

    if not provided or provided != expected:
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
