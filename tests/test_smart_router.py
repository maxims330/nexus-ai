"""Unit tests for NEXUS Smart Router (independent groups, cooldown, fallback).

These use mocks only. They do not call real provider APIs.
"""
import time
from unittest.mock import patch, MagicMock

import pytest

from nexus_core.engine import ProviderConfig, NexusCore, NexusCoreError
from nexus_core.smart_router import SmartRouter


def _make_provider(name: str, host: str, model: str, vision: bool = False) -> ProviderConfig:
    base = f"https://{host}/v1" if host != "api.cloudflare.com" else f"https://api.cloudflare.com/client/v4/accounts/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/ai/v1"
    return ProviderConfig(
        name=name,
        base_url=base,
        api_key="test-key",
        model=model,
        free_tier_only=True,
        supports_vision=vision,
    )


class TestSmartRouter:
    def test_independent_groups(self):
        providers = [
            _make_provider("or1", "openrouter.ai", "openrouter/free"),
            _make_provider("or2", "openrouter.ai", "google/gemma-4-26b-a4b-it:free"),
            _make_provider("groq1", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        router = SmartRouter(providers)
        groups = router.independent_groups_available()
        assert groups == {"openrouter", "groq"}

    def test_cooldown_after_failure(self):
        providers = [_make_provider("or1", "openrouter.ai", "openrouter/free")]
        router = SmartRouter(providers)
        assert router.available_providers()
        router.record_result("or1", success=False, error="HTTP 429")
        assert not router.available_providers()
        # after cooldown
        router.health["or1"].cooldown_until = time.time() - 1
        assert router.available_providers()

    def test_select_prefers_different_groups(self):
        providers = [
            _make_provider("or1", "openrouter.ai", "openrouter/free"),
            _make_provider("groq1", "api.groq.com", "openai/gpt-oss-120b"),
            _make_provider("or2", "openrouter.ai", "google/gemma-4-26b-a4b-it:free"),
        ]
        router = SmartRouter(providers)
        selected = router.select_for_request(max_attempts=2)
        groups = [router.health[p.name].independent_group for p in selected]
        assert len(set(groups)) == 2

    def test_distinct_groups_are_selected_before_duplicate_provider_groups(self):
        providers = [
            _make_provider("or1", "openrouter.ai", "openrouter/free"),
            _make_provider("or2", "openrouter.ai", "google/gemma-4-26b-a4b-it:free"),
            _make_provider("groq1", "api.groq.com", "openai/gpt-oss-120b"),
        ]
        router = SmartRouter(providers)
        selected = router.select_for_request(max_attempts=2)
        assert [provider.name for provider in selected] == ["or1", "groq1"]

    def test_explicit_zero_timestamp_is_not_replaced_with_wall_clock(self):
        provider = _make_provider("or1", "openrouter.ai", "openrouter/free")
        router = SmartRouter([provider])
        router.health["or1"].cooldown_until = 1.0
        assert router.available_providers(now=0.0) == []
        assert router.available_providers(now=2.0) == [provider]


class TestNexusCoreFallback:
    @pytest.mark.asyncio
    async def test_fallback_on_429(self):
        providers = [
            _make_provider("primary", "openrouter.ai", "openrouter/free"),
            _make_provider("backup", "openrouter.ai", "google/gemma-4-26b-a4b-it:free"),
        ]
        core = NexusCore(providers)

        def fake_completion(provider, messages, max_tokens):
            if provider.name == "primary":
                raise NexusCoreError("primary returned HTTP 429: rate limited")
            return "backup answer"

        with patch.object(NexusCore, "_chat_completion", side_effect=fake_completion):
            result = await core.answer("hello", preferred_model="auto")
            assert "backup" in result["models_used"] or result["answer"] == "backup answer"
            assert any("429" in e.get("error", "") for e in result.get("errors", []))

    @pytest.mark.asyncio
    async def test_all_providers_fail(self):
        providers = [
            _make_provider("p1", "openrouter.ai", "openrouter/free"),
            _make_provider("p2", "openrouter.ai", "google/gemma-4-31b-it:free"),
        ]
        core = NexusCore(providers)

        def always_fail(provider, messages, max_tokens):
            raise NexusCoreError(f"{provider.name} returned HTTP 500")

        with patch.object(NexusCore, "_chat_completion", side_effect=always_fail):
            with pytest.raises(NexusCoreError):
                await core.answer("hello")
