# NEXUS CORE (free online multi-model engine)

This is the isolated first implementation of the NEXUS multi-model layer. It remains separate from the Android app until Android startup diagnostics and backend integration checks are complete.

## What it does

1. Sends one question to every configured model concurrently.
2. Collects successful answers and records provider errors.
3. Sends the collected answers to one responding free model for synthesis.
4. Returns one final answer plus model-by-model answers and errors.
5. Rejects unknown hosts, insecure HTTP endpoints, non-free OpenRouter model IDs, and configurations not explicitly marked `free_tier_only`.

## Supported API compatibility

The current transport uses the OpenAI-compatible `/chat/completions` API. It currently allows OpenRouter, Groq, SambaNova and Mistral API hosts. Gemini is deliberately not enabled yet because it needs a dedicated adapter and must not be sent to an endpoint that does not match this transport.

## Important: "free" has limits

There is no unlimited free multi-model API. Providers can change free quotas, model availability and terms. Configure only accounts on free plans, do not attach a payment method, and do not enable paid billing. For OpenRouter, use only model IDs ending in `:free` (or its `openrouter/free` router). The code refuses other OpenRouter model IDs. For other providers, the API does not expose a universal way for this module to prove that an account is on a free plan, so billing must remain disabled in each provider account. There are no paid fallback models.

Free-tier terms and quotas:
- OpenRouter free models: https://openrouter.ai/collections/free-models/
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

The existing chat endpoint should return `result["answer"]` as the assistant message. Other fields can support an optional model-comparison panel.

## Local tests

```bash
python -m unittest discover -s tests -v
```

No external Python package is required by this module.
