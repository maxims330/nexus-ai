#!/usr/bin/env python3
"""Micro-benchmark for NEXUS CORE parallel path (mocked providers, no network)."""
from __future__ import annotations

import asyncio
import statistics
import time

from nexus_core.engine import NexusCore, ProviderConfig
from nexus_core.health import ProviderHealth


def make_core(skip_synthesis_when_clear: bool) -> NexusCore:
    providers = [
        ProviderConfig("a", "https://api.groq.com/openai/v1", "k", "openai/gpt-oss-20b"),
        ProviderConfig("b", "https://api.groq.com/openai/v1", "k", "openai/gpt-oss-20b"),
        ProviderConfig(
            "c",
            "https://api.cloudflare.com/client/v4/accounts/acct123/ai/v1",
            "k",
            "@cf/zai-org/glm-4.7-flash",
        ),
    ]
    return NexusCore(
        providers,
        judge_provider="a",
        health=ProviderHealth(),
        skip_synthesis_when_clear=skip_synthesis_when_clear,
    )


async def run_case(delay: float, skip: bool) -> float:
    core = make_core(skip_synthesis_when_clear=skip)

    def fake(provider, messages, max_tokens):
        time.sleep(delay)
        if "modułem syntezy" in messages[0]["content"].lower():
            time.sleep(delay)
            return "SYNTEZA"
        # Make model "b" clearly best so skip path can trigger.
        if provider.name == "b":
            return (
                "NEXUS przechowuje historię rozmowy lokalnie i wysyła ograniczony kontekst "
                "do backendu, gdzie modele free-tier odpowiadają równolegle."
            )
        return "krótko"

    core._chat_completion = fake
    t0 = time.perf_counter()
    await core.answer("Jak działa pamięć w NEXUS?", context="user: cześć", instructions="zwięźle")
    return time.perf_counter() - t0


async def main() -> None:
    samples_force_synth = [await run_case(0.05, False) for _ in range(5)]
    samples_smart = [await run_case(0.05, True) for _ in range(5)]
    print("FORCE_SYNTHESIS_ms", [round(x * 1000, 1) for x in samples_force_synth])
    print("FORCE_SYNTHESIS_mean_ms", round(statistics.mean(samples_force_synth) * 1000, 1))
    print("SMART_SKIP_ms", [round(x * 1000, 1) for x in samples_smart])
    print("SMART_SKIP_mean_ms", round(statistics.mean(samples_smart) * 1000, 1))
    speedup = statistics.mean(samples_force_synth) / max(statistics.mean(samples_smart), 1e-9)
    print("SPEEDUP_x", round(speedup, 2))


if __name__ == "__main__":
    asyncio.run(main())
