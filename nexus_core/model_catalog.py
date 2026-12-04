"""Verified free model catalog for NEXUS CORE (December 2026).

Only models confirmed free on provider free tiers are listed.
Availability is determined at runtime by presence of API keys and health checks.
"""

from __future__ import annotations

from typing import Dict, List

MODEL_CATALOG: List[Dict[str, str]] = [
    {
        "id": "groq-gpt-oss-120b",
        "provider": "groq",
        "model": "openai/gpt-oss-120b",
        "label": "GPT-OSS 120B (Groq Free)",
        "category": "reasoning",
        "free_confirmed": "yes",
        "source": "Groq free tier docs Nov-Dec 2026",
    },
    {
        "id": "groq-gpt-oss-20b",
        "provider": "groq",
        "model": "openai/gpt-oss-20b",
        "label": "GPT-OSS 20B (Groq Free)",
        "category": "fast",
        "free_confirmed": "yes",
        "source": "Groq free tier docs Nov-Dec 2026",
    },
    {
        "id": "groq-qwen",
        "provider": "groq",
        "model": "qwen/qwen3.8-27b",
        "label": "Qwen 3.8 27B (Groq Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Groq free tier docs Nov-Dec 2026",
    },
    {
        "id": "cf-glm",
        "provider": "cloudflare",
        "model": "@cf/zai-org/glm-4.7-flash",
        "label": "GLM 4.7 Flash (Cloudflare Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Cloudflare Workers Free 10k Neurons/day",
    },
    {
        "id": "cf-gemma",
        "provider": "cloudflare",
        "model": "@cf/google/gemma-4-26b-a4b-it",
        "label": "Gemma 4 26B (Cloudflare Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Cloudflare Workers Free",
    },
    {
        "id": "or-free-router",
        "provider": "openrouter",
        "model": "openrouter/free",
        "label": "OpenRouter Free Router",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter :free models list Dec 2026",
    },
    {
        "id": "or-gemma-4-26b",
        "provider": "openrouter",
        "model": "google/gemma-4-26b-a4b-it:free",
        "label": "Gemma 4 26B (OpenRouter Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter :free list Dec 2026",
    },
]


def get_catalog() -> List[Dict[str, str]]:
    return [dict(item) for item in MODEL_CATALOG]


def annotate_availability(catalog: List[Dict], configured_models: List[str]) -> List[Dict]:
    """Mark models as available only if they appear in the actually configured providers."""
    configured = set(configured_models)
    result = []
    for item in catalog:
        entry = dict(item)
        entry["available"] = item["model"] in configured or item["id"] in configured
        entry["status"] = "configured" if entry["available"] else "not_configured"
        result.append(entry)
    return result
