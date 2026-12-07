# NEXUS CORE: darmowy silnik wielomodelowy online

NEXUS CORE działa po stronie backendu, nie w APK. Trzyma pulę darmowych modeli. Domyślnie używa **hedged free path** (`quality=fast`): jeden szybki model, backup tylko gdy trzeba. Tryb **dokładny** (`quality=precise`) odpala kilka modeli równolegle i syntezuje najlepszą odpowiedź. Kolektor ma twardy limit 80 sekund, dzielony między pierwszą falę i modele zapasowe, aby obsłużyć darmowe endpointy z timeoutem do 40 sekund. Przekazuje historię rozmowy oraz osobowość asystenta.

## Dostawcy i zabezpieczenia kosztów

- **Groq Free**: dozwolone są wyłącznie modele `openai/gpt-oss-120b`, `openai/gpt-oss-20b` i `qwen/qwen3.8-27b`. Konto musi pozostać na planie Free bez podpiętej metody płatności. Przejście na Developer wymaga dodania metody płatności.
- **Cloudflare Workers AI Free**: dozwolone są wyłącznie `@cf/zai-org/glm-4.7-flash`, `@cf/google/gemma-4-26b-a4b-it` i `@cf/mistralai/mistral-small-3.1-24b-instruct` (zastępuje wycofany `@cf/mistralai/mistral-small-3.1-24b-instruct`). Plan Workers Free obejmuje 10 000 Neurons dziennie. Po przekroczeniu limitu żądania mają być odrzucane, a nie przełączane na płatne rozliczenie.
- **OpenRouter** jest opcjonalny: kod przyjmuje wyłącznie `:free` lub `openrouter/free`. Szablon `.env.example` / deploy zawiera `openrouter-free` i `openrouter-llama` — soft-skip pomija je bez klucza. Darmowe warianty mają wspólny limit dzienny i limit na minutę; polityka prywatności zależy od modelu.

SambaNova zostało usunięte z listy produkcyjnej, ponieważ ich dokumentacja określa udostępniane modele jako Preview do testów i eksperymentów. Mistral API (poza Cloudflare Workers AI) nie jest na allowliście. Gemini wymaga osobnego adaptera i nie jest obecnie obsługiwane.

## Prywatność

- Groq podaje, że domyślnie nie przechowuje danych wejściowych i wyjściowych dla zwykłych zapytań inferencyjnych; dostępna jest też opcja Zero Data Retention.
- Cloudflare deklaruje brak trenowania na treści klientów oraz brak przechowywania promptów i odpowiedzi po zakończeniu obsługi standardowego żądania.
- Klucze API są odczytywane wyłącznie ze zmiennych środowiskowych backendu. Nie trafiają do APK ani repozytorium.

## Konfiguracja backendu

Domyślna konfiguracja obejmuje **6** zweryfikowanych darmowych modeli (3 Groq + 3 Cloudflare). Identyfikatory są ograniczone walidacją kodu.

```bash
NEXUS_FREE_MODELS='[
  {
    "name": "groq-oss-120b",
    "base_url": "https://api.groq.com/openai/v1",
    "api_key_env": "GROQ_API_KEY",
    "model": "openai/gpt-oss-120b",
    "free_tier_only": true,
    "timeout_seconds": 25
  },
  {
    "name": "groq-oss-20b",
    "base_url": "https://api.groq.com/openai/v1",
    "api_key_env": "GROQ_API_KEY",
    "model": "openai/gpt-oss-20b",
    "free_tier_only": true,
    "timeout_seconds": 20
  },
  {
    "name": "groq-qwen",
    "base_url": "https://api.groq.com/openai/v1",
    "api_key_env": "GROQ_API_KEY",
    "model": "qwen/qwen3.8-27b",
    "free_tier_only": true,
    "timeout_seconds": 25
  },
  {
    "name": "cloudflare-glm",
    "base_url": "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1",
    "api_key_env": "CLOUDFLARE_API_TOKEN",
    "model": "@cf/zai-org/glm-4.7-flash",
    "free_tier_only": true,
    "timeout_seconds": 30
  },
  {
    "name": "cloudflare-gemma",
    "base_url": "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1",
    "api_key_env": "CLOUDFLARE_API_TOKEN",
    "model": "@cf/google/gemma-4-26b-a4b-it",
    "free_tier_only": true,
    "timeout_seconds": 30
  },
  {
    "name": "cloudflare-mistral",
    "base_url": "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1",
    "api_key_env": "CLOUDFLARE_API_TOKEN",
    "model": "@cf/mistralai/mistral-small-3.1-24b-instruct",
    "free_tier_only": true,
    "timeout_seconds": 30
  },
  {
    "name": "openrouter-free",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key_env": "OPENROUTER_API_KEY",
    "model": "openrouter/free",
    "free_tier_only": true,
    "timeout_seconds": 35
  },
  {
    "name": "openrouter-llama",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key_env": "OPENROUTER_API_KEY",
    "model": "meta-llama/llama-3.3-70b-instruct:free",
    "free_tier_only": true,
    "timeout_seconds": 40
  }
]'
NEXUS_JUDGE_PROVIDER=groq-oss-120b
NEXUS_RACE_SIZE=2
NEXUS_HEDGE_DELAY_SECONDS=1.2
NEXUS_SOFT_DEADLINE_SECONDS=12
NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS=1
NEXUS_EXTRA_ANSWER_WAIT_SECONDS=0
NEXUS_PROVIDER_COOLDOWN_SECONDS=60
NEXUS_ANSWER_CACHE_TTL_SECONDS=90
GROQ_API_KEY=...
CLOUDFLARE_API_TOKEN=...
```

Nie wklejaj kluczy do kodu, commitów ani APK. Wstawia się je później jako sekrety/zmienne środowiskowe na serwerze.

## Jak działa pojedyncza odpowiedź

**Hedged free path:** startuje najszybszy zdrowy model. Backup startuje dopiero po `NEXUS_HEDGE_DELAY_SECONDS`, i tylko gdy primary jeszcze nie odpowiedział. Pierwsza odpowiedź wygrywa (bez sędziego) → zwykle **1** darmowe API call. Nie ma płatnego fallbacku.

**Limity (429):** model dostaje cooldown; kolejne pytanie bierze innych z puli; jest fala zapasowa. Krótki cache chroni przed podwójnym kliknięciem tego samego pytania.

**Render Free:** po bezczynności usługa usypia się — pierwsze pytanie może czekać ~1 min (cold start). Ping `/health` (cron) trzyma ją ciepłą w ramach darmowych godzin.

Chwilowe błędy HTTP (408, 500, 502, 503, 504) i błędy sieci są ponawiane raz; 429 nie jest ponawiane (od razu cooldown). Przekierowania są odrzucane. Treść błędu dostawcy nie wraca do aplikacji.

## Integracja

Endpoint FastAPI `/chat` korzysta z `NexusCore.from_env()`. Zachowuje poprzednie wiadomości i osobowość asystenta, a końcową odpowiedź zwraca w dotychczasowym polu `reply`, którego oczekuje aplikacja Android.

## Testy

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```
