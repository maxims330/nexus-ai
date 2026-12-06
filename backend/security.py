"""Optional API auth and simple in-memory rate limiting for /chat."""
from __future__ import annotations

import hashlib
import os
import time
from collections import defaultdict, deque
from threading import Lock
from typing import Deque, Dict, Optional

from fastapi import Header, HTTPException, Request


def configured_api_key() -> str:
    return (os.environ.get("NEXUS_API_KEY") or "").strip()


def trust_proxy_headers() -> bool:
    raw = (os.environ.get("NEXUS_TRUST_PROXY") or "0").strip().lower()
    return raw in {"1", "true", "yes"}


def rate_limit_per_minute() -> int:
    raw = (os.environ.get("NEXUS_RATE_LIMIT_PER_MINUTE") or "30").strip()
    try:
        value = int(raw)
    except ValueError:
        return 30
    return max(1, min(value, 600))


_RATE_EVENTS: Dict[str, Deque[float]] = defaultdict(deque)
_RATE_LOCK = Lock()


def _extract_api_key(
    x_nexus_api_key: Optional[str],
    authorization: Optional[str],
) -> str:
    provided = (x_nexus_api_key or "").strip()
    if provided:
        return provided
    if authorization:
        auth = authorization.strip()
        if auth.lower().startswith("bearer "):
            return auth[7:].strip()
    return ""


def _client_key(request: Request, presented_api_key: str = "") -> str:
    # Prefer API key identity when present so shared NAT IPs don't collide.
    if presented_api_key:
        digest = hashlib.sha256(presented_api_key.encode("utf-8")).hexdigest()[:24]
        return "key:" + digest

    if trust_proxy_headers():
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded:
            return "ip:" + (forwarded.split(",")[0].strip()[:128] or "unknown")

    if request.client and request.client.host:
        return "ip:" + request.client.host[:128]
    return "ip:unknown"


def enforce_rate_limit(
    request: Request,
    x_nexus_api_key: Optional[str] = Header(default=None),
    authorization: Optional[str] = Header(default=None),
) -> None:
    limit = rate_limit_per_minute()
    # Prefer injected headers (FastAPI Depends); fall back to raw request headers
    # when this helper is called directly from tests/utilities.
    if not x_nexus_api_key:
        x_nexus_api_key = request.headers.get("x-nexus-api-key")
    if not authorization:
        authorization = request.headers.get("authorization")
    presented = _extract_api_key(x_nexus_api_key, authorization)
    key = _client_key(request, presented)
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

    provided = _extract_api_key(x_nexus_api_key, authorization)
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
