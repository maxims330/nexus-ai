"""Verified free model catalog for NEXUS CORE (as of Dec 2026).

Only models confirmed free on their provider free tiers are listed.
Keys are never stored here.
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
        "free": "yes",
        "notes": "Free tier, rate-limited",
    },
    {
        "id": "groq-gpt-oss-20b",
        "provider": "groq",
        "model": "openai/gpt-oss-20b",
        "label": "GPT-OSS 20B (Groq Free)",
        "category": "fast",
        "free": "yes",
        "notes": "Fast free tier",
    },
    {
        "id": "groq-qwen",
        "provider": "groq",
        "model": "qwen/qwen3.8-27b",
        "label": "Qwen 3.8 27B (Groq Free)",
        "category": "general",
        "free": "yes",
        "notes": "Multimodal capable on free tier",
    },
    {
        "id": "cf-glm",
        "provider": "cloudflare",
        "model": "@cf/zai-org/glm-4.7-flash",
        "label": "GLM 4.7 Flash (Cloudflare Free)",
        "category": "general",
        "free": "yes",
        "notes": "Workers Free 10k Neurons/day",
    },
    {
        "id": "cf-gemma",
        "provider": "cloudflare",
        "model": "@cf/google/gemma-4-26b-a4b-it",
        "label": "Gemma 4 26B (Cloudflare Free)",
        "category": "general",
        "free": "yes",
        "notes": "Workers Free",
    },
    {
        "id": "or-free-router",
        "provider": "openrouter",
        "model": "openrouter/free",
        "label": "OpenRouter Free Router",
        "category": "general",
        "free": "yes",
        "notes": "Routes among :free models",
    },
    {
        "id": "or-gemma-4-26b",
        "provider": "openrouter",
        "model": "google/gemma-4-26b-a4b-it:free",
        "label": "Gemma 4 26B (OpenRouter Free)",
        "category": "general",
        "free": "yes",
        "notes": "Rate limited free tier",
    },
]


def get_catalog() -> List[Dict[str, str]]:
    return list(MODEL_CATALOG)


def models_by_category(category: str) -> List[Dict[str, str]]:
    return [m for m in MODEL_CATALOG if m.get("category") == category]
