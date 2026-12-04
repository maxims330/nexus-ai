"""Verified zero-cost model catalog for NEXUS CORE (December 2026).

Availability is determined by configured credentials.
independent_group identifies shared rate-limit pools.
Multiple models in the same group are NOT independent sources.
"""
from __future__ import annotations

from typing import Dict, List

MODEL_CATALOG: List[Dict[str, str]] = [
    {
        "id": "or-free-router",
        "provider": "openrouter",
        "independent_group": "openrouter",
        "model": "openrouter/free",
        "label": "OpenRouter Free Router",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter :free models (50 RPD / 20 RPM without $10 credits)",
    },
    {
        "id": "or-gemma-4-26b",
        "provider": "openrouter",
        "independent_group": "openrouter",
        "model": "google/gemma-4-26b-a4b-it:free",
        "label": "Gemma 4 26B (OpenRouter Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter :free list Dec 2026",
    },
    {
        "id": "groq-gpt-oss-120b",
        "provider": "groq",
        "independent_group": "groq",
        "model": "openai/gpt-oss-120b",
        "label": "GPT-OSS 120B (Groq Free)",
        "category": "reasoning",
        "free_confirmed": "yes",
        "source": "Groq free tier ~30 RPM / 1000 RPD / 200k TPD (Dec 2026)",
    },
    {
        "id": "groq-qwen",
        "provider": "groq",
        "independent_group": "groq",
        "model": "qwen/qwen3.8-27b",
        "label": "Qwen 3.8 27B (Groq Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Groq free tier docs Nov-Dec 2026",
    },
    {
        "id": "cf-gemma",
        "provider": "cloudflare",
        "independent_group": "cloudflare",
        "model": "@cf/google/gemma-4-26b-a4b-it",
        "label": "Gemma 4 26B (Cloudflare Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Cloudflare Workers AI 10k Neurons/day",
    },
]


def get_catalog() -> List[Dict[str, str]]:
    return [dict(item) for item in MODEL_CATALOG]


def annotate_availability(catalog: List[Dict], configured_models: List[str]) -> List[Dict]:
    """Mark models as configured only when they appear in the loaded provider list."""
    configured = set(configured_models)
    result = []
    for item in catalog:
        entry = dict(item)
        entry["available"] = item["model"] in configured or item["id"] in configured
        entry["status"] = "configured" if entry["available"] else "not_configured"
        result.append(entry)
    return result
