# NEXUS CORE (free online multi-model engine)

This is the first isolated implementation of the NEXUS multi-model layer. It is intentionally separate from the current Android app until the startup diagnostics are complete.

## What it does

1. Sends one question to every configured model concurrently.
2. Collects successful answers and records provider errors.
3. Sends the collected answers to one of the responding free models for synthesis.
4. Returns one final answer plus model-by-model answers and any errors.
5. Rejects unknown provider hosts, non-free OpenRouter model IDs, and configurations not explicitly marked `free_tier_only`.

## Important: "free" has limits

There is no unlimited free multi-model API. Providers can change free quotas, model availability and terms. Configure only accounts on free plans, do not attach a payment method, and do not enable paid billing. For OpenRouter, use only model IDs ending in `:free` (or its `openrouter/free` router). The code refuses other OpenRouter model IDs. For other providers, the API itself does not expose a universal way to prove an account is on a free plan, so the operator must keep billing disabled. The module never contains paid fallback models.

Free-tier terms and quotas:
- OpenRouter free models: https://openrouter.ai/collections/free-models/
- Gemini API pricing and free tier: https://ai.google.dev/gemini-api/docs/pricing
- Groq rate limits: https://console.groq.com/docs/rate-limits

## Configuration

Set these variables on the backend (never inside the APK):

```bash
NEXUS_FREE_MODELS='[
  {
    "name": "groq",
    "base_url": "https://api.groq.com/openai/v1",
    "api_key_env": "GROQ_API_KEY",
    "model": "CURRENT_FREE_GROQ_MODEL_ID",
    "free_tier_only": true
  },
  {
    "name": "openrouter-qwen",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key_env": "OPENROUTER_API_KEY",
    "model": "CURRENT_MODEL_ID:free",
    "free_tier_only": true
  }
]'
NEXUS_JUDGE_PROVIDER=groq
GROQ_API_KEY=...
OPENROUTER_API_KEY=...
```

Replace model IDs with currently available free models from the providers' dashboards. Do not paste API keys into source code, GitHub commits, or the Android app.

## Integration

The backend can initialize `NexusCore.from_env()` once at startup and call:

```python
result = await nexus_core.answer(user_message)
```

The existing chat endpoint should return `result["answer"]` as the assistant message. The other fields can be used later for an optional "show model comparisons" panel.

## Local tests

```bash
python -m unittest discover -s tests -v
```

No external Python package is required by this module.
