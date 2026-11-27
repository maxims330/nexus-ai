# NEXUS CORE (free online multi-model engine)

The NEXUS multi-model layer runs on the backend, not inside the Android APK. It preserves conversation context and the configured assistant personality while collecting and synthesizing multiple model responses.

## What it does

1. Sends one question to every configured model concurrently.
2. Collects successful answers and records provider errors.
3. Sends the collected answers to one responding free model for synthesis.
4. Returns one final answer plus model-by-model answers and errors.
5. Rejects unknown hosts, insecure HTTP endpoints, non-free OpenRouter model IDs, and configurations not explicitly marked `free_tier_only`.

## Supported providers

- **Groq**: free plan with published per-model limits. The exact limits are account/model-specific and should be checked in the Groq console.
- **OpenRouter**: only model IDs ending in `:free` or the `openrouter/free` router are accepted. Free variants currently have a shared daily cap and per-minute cap.
- **SambaNova Cloud**: its Free Tier applies while no payment method is linked. Its current docs state that the hosted models are Preview models for evaluation and developer experimentation, not production. Treat it as optional testing capacity, not a production dependency.

Mistral has been removed from the allowlist because free API access was not sufficiently verified for this integration. Gemini needs its own native adapter and is not enabled in the current OpenAI-compatible transport.

## Important: "free" has limits

There is no unlimited free multi-model API. Providers can change free quotas, model availability and terms. Keep billing disabled and do not link a payment method. The module has no paid fallback models. The code can enforce OpenRouter's `:free` model IDs and the provider allowlist, but it cannot independently inspect an account's billing status at Groq or SambaNova.

Official provider references:
- OpenRouter free models and limits: https://openrouter.ai/collections/free-models/
- Groq rate limits: https://console.groq.com/docs/rate-limits
- SambaNova free-tier conditions and model restrictions: https://docs.sambanova.ai/docs/en/models/rate-limits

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
    "name": "openrouter-free",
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

## Backend integration

The FastAPI `/chat` endpoint now uses `NexusCore.from_env()`. It sends the previous conversation turns and the configured assistant personality to every model, and returns the synthesized answer in the existing `reply` field expected by the Android client.

## Local tests

```bash
python -m unittest discover -s tests -v
```
