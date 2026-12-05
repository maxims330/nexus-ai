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
        "source": "OpenRouter :free models",
    },
    {
        "id": "or-gemma-4-26b",
        "provider": "openrouter",
        "independent_group": "openrouter",
        "model": "google/gemma-4-26b-a4b-it:free",
        "label": "Gemma 4 26B (OpenRouter Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter :free list",
    },
    {
        "id": "or-gemma-4-31b",
        "provider": "openrouter",
        "independent_group": "openrouter",
        "model": "google/gemma-4-31b-it:free",
        "label": "Gemma 4 31B (OpenRouter Free)",
        "category": "general",
        "free_confirmed": "yes",
        "source": "OpenRouter :free list",
    },
    {
        "id": "or-nemotron-vl",
        "provider": "openrouter",
        "independent_group": "openrouter",
        "model": "nvidia/nemotron-3.5-super-vl:free",
        "label": "Nemotron 3.5 Super VL (OpenRouter Free)",
        "category": "vision",
        "free_confirmed": "yes",
        "source": "OpenRouter :free list",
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
