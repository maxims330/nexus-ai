"""Tiny in-process TTL cache for free HTTP tools."""

from __future__ import annotations

import threading
import time
from typing import Any


class TtlCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._entries: dict[str, tuple[float, Any]] = {}

    def get(self, key: str) -> Any | None:
        now = time.monotonic()
        with self._lock:
            item = self._entries.get(key)
            if item is None:
                return None
            expires_at, value = item
            if expires_at <= now:
                self._entries.pop(key, None)
                return None
            return value

    def set(self, key: str, value: Any, ttl_seconds: float) -> None:
        expires_at = time.monotonic() + max(0.0, float(ttl_seconds))
        with self._lock:
            self._entries[key] = (expires_at, value)

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()


weather_cache = TtlCache()
currency_cache = TtlCache()

WEATHER_TTL_SECONDS = 10 * 60
CURRENCY_TTL_SECONDS = 60 * 60
