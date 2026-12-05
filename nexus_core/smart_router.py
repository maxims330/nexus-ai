"""NEXUS Smart Router: independent-group failover, circuit breaker, cooldown.

Zero-cost only. Never treats models of the same provider as independent sources.
"""
from __future__ import annotations

import time
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse

from nexus_core.engine import ProviderConfig, NexusCoreError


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

    def record_failure(self, now: float, error: str, base_cooldown: float = 30.0) -> None:
        self.consecutive_failures += 1
        self.last_error = error
        # exponential backoff, capped
        backoff = min(base_cooldown * (2 ** (self.consecutive_failures - 1)), 600.0)
        self.cooldown_until = now + backoff


class SmartRouter:
    """Selects providers across independent limit groups with circuit breaker."""

    def __init__(self, providers: List[ProviderConfig]) -> None:
        self.providers = list(providers)
        self.health: Dict[str, ProviderHealth] = {}
        self._lock = threading.RLock()
        self._init_health()

    def _init_health(self) -> None:
        for p in self.providers:
            group = self._group_for(p)
            self.health[p.name] = ProviderHealth(name=p.name, independent_group=group)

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

    def available_providers(self, now: Optional[float] = None) -> List[ProviderConfig]:
        now = time.time() if now is None else now
        with self._lock:
            return [p for p in self.providers if self.health[p.name].is_available(now)]

    def independent_groups_available(self, now: Optional[float] = None) -> Set[str]:
        now = time.time() if now is None else now
        with self._lock:
            return {self.health[p.name].independent_group for p in self.available_providers(now)}

    def select_for_request(
        self,
        preferred: Optional[str] = None,
        require_vision: bool = False,
        max_attempts: int = 3,
        now: Optional[float] = None,
    ) -> List[ProviderConfig]:
        """Return ordered list of providers to try (max_attempts)."""
        now = time.time() if now is None else now
        candidates = self.available_providers(now)
        if require_vision:
            candidates = [p for p in candidates if p.supports_vision]
        if not candidates:
            return []

        # Prefer named provider if available and in candidates
        ordered: List[ProviderConfig] = []
        if preferred:
            preferred_p = next((p for p in candidates if p.name == preferred or p.model == preferred), None)
            if preferred_p:
                ordered.append(preferred_p)

        # First pass: take at most one provider from each independent group.
        # This prevents two OpenRouter models from displacing a Groq/Cloudflare
        # fallback merely because they appear earlier in configuration.
        seen_groups = {self.health[p.name].independent_group for p in ordered}
        for p in candidates:
            if p in ordered:
                continue
            group = self.health[p.name].independent_group
            if group in seen_groups:
                continue
            ordered.append(p)
            seen_groups.add(group)
            if len(ordered) >= max_attempts:
                return ordered[:max_attempts]

        # Second pass: use additional models from an existing group only after
        # every available independent group has had a chance.
        for p in candidates:
            if p not in ordered and len(ordered) < max_attempts:
                ordered.append(p)

        return ordered[:max_attempts]

    def record_result(self, provider_name: str, success: bool, error: str = "") -> None:
        now = time.time()
        with self._lock:
            health = self.health.get(provider_name)
            if not health:
                return
            if success:
                health.record_success(now)
            else:
                health.record_failure(now, error)

    def status_summary(self) -> Dict[str, Dict]:
        now = time.time()
        with self._lock:
            return {
                name: {
                    "independent_group": health.independent_group,
                    "available": health.is_available(now),
                    "consecutive_failures": health.consecutive_failures,
                    "cooldown_remaining_s": max(0, int(health.cooldown_until - now)),
                    "last_error": health.last_error or None,
                }
                for name, health in self.health.items()
            }
