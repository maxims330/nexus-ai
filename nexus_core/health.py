"""In-process provider health / circuit breaker for free-tier providers."""
from __future__ import annotations

import time
from threading import Lock
from typing import Dict


class ProviderHealth:
    """Skip providers that recently failed with transient/rate-limit errors."""

    def __init__(self, fail_threshold: int = 3, cooldown_seconds: float = 60.0) -> None:
        self.fail_threshold = fail_threshold
        self.cooldown_seconds = cooldown_seconds
        self._failures: Dict[str, int] = {}
        self._open_until: Dict[str, float] = {}
        self._lock = Lock()

    def allow(self, name: str) -> bool:
        with self._lock:
            until = self._open_until.get(name, 0.0)
            if until and time.monotonic() < until:
                return False
            if until and time.monotonic() >= until:
                self._open_until.pop(name, None)
                self._failures[name] = 0
            return True

    def record_success(self, name: str) -> None:
        with self._lock:
            self._failures[name] = 0
            self._open_until.pop(name, None)

    def record_failure(self, name: str) -> None:
        with self._lock:
            count = self._failures.get(name, 0) + 1
            self._failures[name] = count
            if count >= self.fail_threshold:
                self._open_until[name] = time.monotonic() + self.cooldown_seconds

    def snapshot(self) -> Dict[str, dict]:
        now = time.monotonic()
        with self._lock:
            out = {}
            names = set(self._failures) | set(self._open_until)
            for name in names:
                until = self._open_until.get(name, 0.0)
                out[name] = {
                    "failures": self._failures.get(name, 0),
                    "open": bool(until and until > now),
                    "cooldown_remaining_sec": max(0, int(until - now)) if until else 0,
                }
            return out


# Shared process-local registry used by NexusCore instances.
GLOBAL_PROVIDER_HEALTH = ProviderHealth()
