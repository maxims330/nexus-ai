"""NEXUS Smart Router: independent-group selection and provider circuit breakers."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Set
from urllib.parse import urlparse

from nexus_core.engine import ProviderConfig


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
        safe_error = (error or "provider request failed").replace("\r", " ").replace("\n", " ").strip()
        safe_error = re.sub(r"(?i)(bearer\s+)\S+", r"\1[REDACTED]", safe_error)
        safe_error = re.sub(r"(?i)(authorization\s*[:=]\s*)\S+", r"\1[REDACTED]", safe_error)
        safe_error = re.sub(r"(?i)(api[_-]?key\s*[:=]\s*)\S+", r"\1[REDACTED]", safe_error)
        safe_error = re.sub(r"(?i)(token\s*[:=]\s*)\S+", r"\1[REDACTED]", safe_error)
        safe_error = re.sub(r"(?i)\b(?:sk-|or-v1-|gsk_|xai-)[a-zA-Z0-9_-]{8,}", "[REDACTED]", safe_error)
        self.last_error = safe_error[:400]
        backoff = min(base_cooldown * (2 ** (self.consecutive_failures - 1)), 600.0)
        self.cooldown_until = now + backoff


class SmartRouter:
    """Selects available providers, preferring independent quota groups."""

    def __init__(self, providers: List[ProviderConfig]) -> None:
        self.providers = list(providers)
        self.health: Dict[str, ProviderHealth] = {}
        for provider in self.providers:
            group = self._group_for(provider)
            self.health[provider.name] = ProviderHealth(
                name=provider.name,
                independent_group=group,
            )

    @staticmethod
    def _group_for(provider: ProviderConfig) -> str:
        host = (urlparse(provider.base_url).hostname or "").lower()
        known_groups = {
            "openrouter.ai": "openrouter",
            "api.groq.com": "groq",
            "api.cloudflare.com": "cloudflare",
        }
        return known_groups.get(host, host or "unknown")

    def available_providers(self, now: Optional[float] = None) -> List[ProviderConfig]:
        current = time.time() if now is None else now
        return [
            provider for provider in self.providers
            if self.health[provider.name].is_available(current)
        ]

    def independent_groups_available(self, now: Optional[float] = None) -> Set[str]:
        return {
            self.health[provider.name].independent_group
            for provider in self.available_providers(now)
        }

    def select_for_request(
        self,
        preferred: Optional[str] = None,
        require_vision: bool = False,
        max_attempts: int = 3,
        now: Optional[float] = None,
        independent_only: bool = False,
    ) -> List[ProviderConfig]:
        """Return available providers, optionally limiting selection to one per group."""
        if max_attempts <= 0:
            return []
        candidates = self.available_providers(now)
        if require_vision:
            candidates = [
                provider for provider in candidates
                if bool(getattr(provider, "supports_vision", False))
            ]
        if not candidates:
            return []

        ordered: List[ProviderConfig] = []
        preferred_provider = next(
            (
                provider for provider in candidates
                if preferred and (
                    provider.name == preferred or provider.model == preferred
                )
            ),
            None,
        )
        if preferred_provider is not None:
            ordered.append(preferred_provider)

        seen_groups = {
            self.health[provider.name].independent_group for provider in ordered
        }

        # First pass: one provider per independent quota group.
        for provider in candidates:
            if len(ordered) >= max_attempts:
                break
            if provider in ordered:
                continue
            group = self.health[provider.name].independent_group
            if group not in seen_groups:
                ordered.append(provider)
                seen_groups.add(group)

        # Multi-Brain/deep analysis must never count two models sharing one
        # provider quota as independent reviewers.
        if independent_only:
            return ordered[:max_attempts]

        # For ordinary failover, use same-group alternatives only after all
        # available independent groups have been considered.
        for provider in candidates:
            if len(ordered) >= max_attempts:
                break
            if provider not in ordered:
                ordered.append(provider)

        return ordered

    def record_result(
        self,
        provider_name: str,
        success: bool,
        error: str = "",
        now: Optional[float] = None,
    ) -> None:
        health = self.health.get(provider_name)
        if health is None:
            return
        current = time.time() if now is None else now
        if success:
            health.record_success(current)
            return

        message = (error or "").lower()
        is_shared_quota_failure = (
            "429" in message
            or "rate limit" in message
            or "rate_limit" in message
            or "too many requests" in message
        )
        if is_shared_quota_failure:
            # A provider-level 429 can represent the shared account quota.
            # Cool every model behind that provider, not just the model ID
            # that happened to receive the error.
            group = health.independent_group
            for provider in self.providers:
                if self.health[provider.name].independent_group == group:
                    self.health[provider.name].record_failure(current, error)
            return

        health.record_failure(current, error)

    def status_summary(self) -> Dict[str, Dict]:
        now = time.time()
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
