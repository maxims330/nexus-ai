"""Verified zero-priced OpenRouter and Groq Free model catalog for NEXUS CORE (December 2026).

Availability is determined by configured credentials; it does not claim live provider reachability.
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
        "source": "Groq Free tier model and rate-limit documentation",
    },
    {
        "id": "groq-gpt-oss-20b",
        "provider": "groq",
        "model": "openai/gpt-oss-20b",
        "label": "GPT-OSS 20B (Groq Free)",
        "category": "fast",
        "free_confirmed": "yes",
        "source": "Groq Free tier model and rate-limit documentation",
    },
    {
        "id": "groq-qwen-27b",
        "provider": "groq",
        "model": "qwen/qwen3.8-27b",
        "label": "Qwen 3.8 27B (Groq Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "Groq Free tier model and rate-limit documentation",
    },
    {
        "id": "or-free-router",
        "provider": "openrouter",
        "model": "openrouter/free",
        "label": "OpenRouter Free Router",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter free models router",
    },
    {
        "id": "or-gemma-4-26b",
        "provider": "openrouter",
        "model": "google/gemma-4-26b-a4b-it:free",
        "label": "Gemma 4 26B (OpenRouter Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter free model listing",
    },
    {
        "id": "or-gemma-4-31b",
        "provider": "openrouter",
        "model": "google/gemma-4-31b-it:free",
        "label": "Gemma 4 31B (OpenRouter Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter free model listing",
    },
    {
        "id": "or-nemotron-35-vl",
        "provider": "openrouter",
        "model": "nvidia/nemotron-3.5-super-vl:free",
        "label": "Nemotron 3.5 Super VL (OpenRouter Free)",
        "category": "vision",
        "free_confirmed": "yes",
        "source": "OpenRouter free model listing",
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
