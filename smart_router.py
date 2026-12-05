"""NEXUS Smart Router: independent-group failover, circuit breaker, cooldown.

Zero-cost only. Never treats models of the same provider as independent sources.

Concurrency: every read-modify-write of provider health happens under a single
re-entrant lock, so two simultaneous requests can never both pass the
availability check and then both hit the same provider that another request
just put into cooldown.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import timezone
from email.utils import parsedate_to_datetime
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse

from nexus_core.engine import ProviderConfig

# Cooldown is bounded: a provider must never be parked longer than this even if
# the upstream sends an absurd Retry-After.
MAX_COOLDOWN_SECONDS = 600.0
BASE_COOLDOWN_SECONDS = 30.0


def parse_retry_after(value: Optional[str], now: Optional[float] = None) -> Optional[float]:
    """Parse a Retry-After header value into cooldown seconds (RFC 9110).

    Both legal forms are honoured:
      1. delta-seconds   - "120" or "120.5"
      2. HTTP-date       - "Wed, 21 Oct 2026 07:28:00 GMT"

    An HTTP-date in the past yields 0.0 (the provider is ready now), which is a
    legitimate answer and must not be confused with "unparseable". Anything that
    matches neither form, or is negative / NaN / infinite, returns None so the
    caller falls back to exponential backoff. Every accepted value is capped at
    MAX_COOLDOWN_SECONDS so a broken or hostile header cannot park a provider
    forever.
    """
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None

    # --- Form 1: delta-seconds ---
    try:
        seconds = float(text)
    except (TypeError, ValueError):
        seconds = None
    if seconds is not None:
        if seconds != seconds or seconds in (float("inf"), float("-inf")):
            return None
        if seconds < 0:
            return None
        return min(seconds, MAX_COOLDOWN_SECONDS)

    # --- Form 2: HTTP-date ---
    try:
        when = parsedate_to_datetime(text)
    except (TypeError, ValueError):
        return None
    if when is None:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    reference = time.time() if now is None else now
    delay = when.timestamp() - reference
    if delay <= 0:
        return 0.0
    return min(delay, MAX_COOLDOWN_SECONDS)


@dataclass
class ProviderHealth:
    name: str
    independent_group: str
    consecutive_failures: int = 0
    cooldown_until: float = 0.0
    last_success: float = 0.0
    last_error: str = ""

    def is_available(self, now: float) -> bool:
        return now >= self.cooldown_until

    def record_success(self, now: float) -> None:
        self.consecutive_failures = 0
        self.cooldown_until = 0.0
        self.last_success = now
        self.last_error = ""

    def record_failure(
        self,
        now: float,
        error: str,
        base_cooldown: float = BASE_COOLDOWN_SECONDS,
        retry_after: Optional[float] = None,
    ) -> None:
        self.consecutive_failures += 1
        self.last_error = error
        backoff = min(base_cooldown * (2 ** (self.consecutive_failures - 1)), MAX_COOLDOWN_SECONDS)
        if retry_after is not None:
            backoff = max(backoff, min(float(retry_after), MAX_COOLDOWN_SECONDS))
        self.cooldown_until = now + min(backoff, MAX_COOLDOWN_SECONDS)


class SmartRouter:
    """Selects providers across independent limit groups with circuit breaker."""

    def __init__(self, providers: List[ProviderConfig]) -> None:
        self.providers = list(providers)
        self.health: Dict[str, ProviderHealth] = {}
        self._lock = threading.RLock()
        for p in self.providers:
            self.health[p.name] = ProviderHealth(
                name=p.name, independent_group=self._group_for(p)
            )

    @staticmethod
    def _group_for(provider: ProviderConfig) -> str:
        host = (urlparse(provider.base_url).hostname or "").lower()
        if host == "openrouter.ai":
            return "openrouter"
        if host == "api.groq.com":
            return "groq"
        if host == "api.cloudflare.com":
            return "cloudflare"
        return host or "unknown"

    @staticmethod
    def _supports_vision(provider: ProviderConfig) -> bool:
        """Old configs predate supports_vision; treat a missing field as False."""
        return bool(getattr(provider, "supports_vision", False))

    def available_providers(self, now: Optional[float] = None) -> List[ProviderConfig]:
        now = now if now is not None else time.time()
        with self._lock:
            return [p for p in self.providers if self.health[p.name].is_available(now)]

    def independent_groups_available(self, now: Optional[float] = None) -> Set[str]:
        now = now if now is not None else time.time()
        with self._lock:
            return {
                self.health[p.name].independent_group for p in self.available_providers(now)
            }

    def select_for_request(
        self,
        preferred: Optional[str] = None,
        require_vision: bool = False,
        max_attempts: int = 3,
        now: Optional[float] = None,
        reserve: bool = True,
    ) -> List[ProviderConfig]:
        """Return an ordered list of providers to try (at most max_attempts).

        When reserve is True the selection is atomic: each returned provider is
        marked as taken for this request window, so a concurrent caller cannot
        select the same provider while this one is still in flight.
        """
        now = now if now is not None else time.time()
        with self._lock:
            candidates = self.available_providers(now)
            if require_vision:
                candidates = [p for p in candidates if self._supports_vision(p)]
            if not candidates:
                return []

            ordered: List[ProviderConfig] = []
            if preferred:
                preferred_p = next(
                    (p for p in candidates if p.name == preferred or p.model == preferred),
                    None,
                )
                if preferred_p:
                    ordered.append(preferred_p)

            seen_groups = {self.health[p.name].independent_group for p in ordered}
            for p in candidates:
                if p in ordered:
                    continue
                group = self.health[p.name].independent_group
                if group not in seen_groups or len(ordered) < max_attempts:
                    ordered.append(p)
                    seen_groups.add(group)
                if len(ordered) >= max_attempts:
                    break

            for p in candidates:
                if p not in ordered and len(ordered) < max_attempts:
                    ordered.append(p)

            result = ordered[:max_attempts]
            if reserve:
                # Atomically hold the selected providers so a concurrent request
                # does not pick the same one during this request window.
                for p in result:
                    health = self.health[p.name]
                    health.cooldown_until = max(
                        health.cooldown_until, now + _RESERVATION_SECONDS
                    )
            return result

    def release(self, provider_name: str) -> None:
        """Drop a reservation early, e.g. after a fast successful response."""
        with self._lock:
            health = self.health.get(provider_name)
            if health and health.consecutive_failures == 0:
                health.cooldown_until = 0.0

    def record_result(
        self,
        provider_name: str,
        success: bool,
        error: str = "",
        retry_after: Optional[str] = None,
    ) -> None:
        with self._lock:
            health = self.health.get(provider_name)
            if not health:
                return
            now = time.time()
            if success:
                health.record_success(now)
            else:
                health.record_failure(now, error, retry_after=parse_retry_after(retry_after))

    def status_summary(self) -> Dict[str, Dict]:
        with self._lock:
            now = time.time()
            return {
                name: {
                    "independent_group": h.independent_group,
                    "available": h.is_available(now),
                    "consecutive_failures": h.consecutive_failures,
                    "cooldown_remaining_s": max(0, int(h.cooldown_until - now)),
                    "last_error": h.last_error or None,
                }
                for name, h in self.health.items()
            }


# How long a provider stays reserved for an in-flight request. Short enough that
# a crashed request cannot park a provider for long, long enough to cover a
# typical provider round-trip.
_RESERVATION_SECONDS = 45.0
