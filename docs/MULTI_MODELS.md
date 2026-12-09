# NEXUS multi-model configuration

## Zasada

Na liście `/models` i w spinnerze aplikacji pojawiają się **tylko** providery, dla których serwer ma **niepusty** klucz w zmiennej wskazanej przez `api_key_env`.

Brak klucza ≠ model „zepsuty” w UI: wpis jest **pomijany** (`skipped` w `/models`).

## Hosty dozwolone przez CORE

| Provider | base_url (przykład) | free_tier_only |
|----------|---------------------|----------------|
| OpenRouter | `https://openrouter.ai/api/v1` | `true` + model `:free` lub `openrouter/free` |
| Groq | `https://api.groq.com/openai/v1` | `true` + allowlista modeli |
| Cloudflare AI | `https://api.cloudflare.com/client/v4/accounts/<32hex>/ai/v1` | `true` + allowlista |
| OpenAI | `https://api.openai.com/v1` | zwykle `false` |
| xAI Grok | `https://api.x.ai/v1` | zwykle `false` |
| Google Gemini (OpenAI-compat) | `https://generativelanguage.googleapis.com/v1beta/openai` | zwykle `false` |

## Zmienne środowiskowe (Render)

- `NEXUS_MODELS` **lub** `NEXUS_FREE_MODELS` — JSON lista providerów
- `OPENROUTER_API_KEY`
- opcjonalnie: `OPENAI_API_KEY`, `XAI_API_KEY`, `GOOGLE_API_KEY`, `GROQ_API_KEY`
- `NEXUS_JUDGE_PROVIDER` — `name` providera do syntezy (musi być wśród **załadowanych**)

### Przykład JSON (wartości kluczy tylko w panelu Render)

```json
[
  {
    "name": "openrouter-free",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key_env": "OPENROUTER_API_KEY",
    "model": "openrouter/free",
    "free_tier_only": true,
    "timeout_seconds": 45
  },
  {
    "name": "openai-gpt4o-mini",
    "base_url": "https://api.openai.com/v1",
    "api_key_env": "OPENAI_API_KEY",
    "model": "gpt-4o-mini",
    "free_tier_only": false,
    "supports_vision": true,
    "timeout_seconds": 60
  },
  {
    "name": "xai-grok",
    "base_url": "https://api.x.ai/v1",
    "api_key_env": "XAI_API_KEY",
    "model": "grok-2-latest",
    "free_tier_only": false,
    "timeout_seconds": 60
  },
  {
    "name": "gemini-flash",
    "base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    "api_key_env": "GOOGLE_API_KEY",
    "model": "gemini-2.0-flash",
    "free_tier_only": false,
    "supports_vision": true,
    "timeout_seconds": 60
  }
]
```

## Aplikacja Android

- `GET /models` → `SettingsMixin.refresh_available_models`
- Spinner zapisuje `preferred_model` (id providera)
- `POST /chat` wysyła `preferred_model` — CORE używa wyłącznie tego providera

## Czego nie weryfikujemy automatycznie

Połączenia live do OpenAI / xAI / Gemini wymagają prawdziwych kluczy i nie są częścią CI.
