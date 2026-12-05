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
        "id": "or-gemma-4-31b",
        "provider": "openrouter",
        "independent_group": "openrouter",
        "model": "google/gemma-4-31b-it:free",
        "label": "Gemma 4 31B (OpenRouter Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter :free route; availability subject to upstream listing and shared OpenRouter quota",
    },
    {
        "id": "or-nemotron-3-5-super-vl",
        "provider": "openrouter",
        "independent_group": "openrouter",
        "model": "nvidia/nemotron-3.5-super-vl:free",
        "label": "Nemotron 3.5 Super VL (OpenRouter Free)",
        "category": "vision",
        "free_confirmed": "yes",
        "source": "OpenRouter :free route; availability subject to upstream listing and shared OpenRouter quota",
    },
    {
        "id": "groq-gpt-oss-120b",
        "provider": "groq",
        "independent_group": "groq",
        "model": "openai/gpt-oss-120b",
        "label": "GPT-OSS 120B (Groq Free)",
        "category": "reasoning",
        "free_confirmed": "yes",
        "source": "Groq Free plan model; exact organization limits must be checked in the account console",
    },
    {
        "id": "groq-qwen",
        "provider": "groq",
        "independent_group": "groq",
        "model": "qwen/qwen3.8-27b",
        "label": "Qwen 3.8 27B (Groq Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Groq Free plan model; limits are organization-scoped and can change",
    },
    {
        "id": "cf-gemma",
        "provider": "cloudflare",
        "independent_group": "cloudflare",
        "model": "@cf/google/gemma-4-26b-a4b-it",
        "label": "Gemma 4 26B (Cloudflare Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Cloudflare Workers Free allocation: 10,000 Neurons/day; this model is listed as free-plan compatible",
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
