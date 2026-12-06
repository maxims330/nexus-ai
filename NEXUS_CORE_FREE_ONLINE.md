# NEXUS CORE: darmowy silnik wielomodelowy online

NEXUS CORE działa po stronie backendu, nie w APK. Każde pytanie wysyła równolegle do skonfigurowanych modeli, zbiera odpowiedzi i tworzy jedną końcową odpowiedź. Przekazuje też historię rozmowy oraz osobowość asystenta.

## Dostawcy i zabezpieczenia kosztów

- **Groq Free**: dozwolone są wyłącznie modele `openai/gpt-oss-120b`, `openai/gpt-oss-20b` i `qwen/qwen3.8-27b`. Konto musi pozostać na planie Free bez podpiętej metody płatności. Przejście na Developer wymaga dodania metody płatności.
- **Cloudflare Workers AI Free**: dozwolone są wyłącznie `@cf/zai-org/glm-4.7-flash`, `@cf/google/gemma-4-26b-a4b-it` i `@cf/nvidia/nemotron-3-120b-a12b`. Plan Workers Free obejmuje 10 000 Neurons dziennie. Po przekroczeniu limitu żądania mają być odrzucane, a nie przełączane na płatne rozliczenie.
- **OpenRouter** jest opcjonalny: kod przyjmuje wyłącznie `:free` lub `openrouter/free`. Darmowe warianty mają wspólny limit dzienny i limit na minutę. Polityka prywatności zależy od modelu i jego dostawcy, dlatego nie dodajemy go do domyślnej konfiguracji rozmów osobistych bez sprawdzenia warunków konkretnego modelu.

SambaNova zostało usunięte z listy produkcyjnej, ponieważ ich dokumentacja określa udostępniane modele jako Preview do testów i eksperymentów. Mistral nie jest dozwolony, bo darmowy dostęp do API nie został wystarczająco potwierdzony. Gemini wymaga osobnego adaptera i nie jest obecnie obsługiwane.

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
    "name": "cloudflare-nemotron",
    "base_url": "https://api.cloudflare.com/client/v4/accounts/YOUR_ACCOUNT_ID/ai/v1",
    "api_key_env": "CLOUDFLARE_API_TOKEN",
    "model": "@cf/nvidia/nemotron-3-120b-a12b",
    "free_tier_only": true,
    "timeout_seconds": 35
  }
]'
NEXUS_JUDGE_PROVIDER=groq-oss-120b
NEXUS_RACE_SIZE=2
NEXUS_SOFT_DEADLINE_SECONDS=12
NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS=1
NEXUS_EXTRA_ANSWER_WAIT_SECONDS=2
NEXUS_PROVIDER_COOLDOWN_SECONDS=60
GROQ_API_KEY=...
CLOUDFLARE_API_TOKEN=...
```

Nie wklejaj kluczy do kodu, commitów ani APK. Wstawia się je później jako sekrety/zmienne środowiskowe na serwerze.

## Jak działa pojedyncza odpowiedź

Pula może mieć 6 darmowych modeli, ale każde pytanie odpala tylko `NEXUS_RACE_SIZE` zdrowych (domyślnie 2). Dzięki temu czat jest szybszy i limity mniej bolą. Gdy odpowie tylko jeden model, synteza jest pomijana. Przy dwóch lub więcej odpowiedziach jeden model-sędzia łączy wynik. Nie ma płatnego fallbacku.

**Soft deadline + grace:** po pierwszej odpowiedzi NEXUS czeka jeszcze krótko (`NEXUS_EXTRA_ANSWER_WAIT_SECONDS`) na drugą, ale nie dłużej niż `NEXUS_SOFT_DEADLINE_SECONDS`. Wolniejsze modele dostają `soft-deadline skip`.

**Cooldownity (429):** model dostaje cooldown (`NEXUS_PROVIDER_COOLDOWN_SECONDS`). Kolejne pytanie bierze innych z puli; jeśli pierwsza fala padnie, jest fala zapasowa. Limity darmowe nadal istnieją — NEXUS tylko stara się, żeby jeden 429 nie blokował całej aplikacji.

Chwilowe błędy HTTP (408, 429, 500, 502, 503, 504) i błędy sieci są ponawiane raz. Przekierowania są odrzucane, żeby klucz API nie poszedł na inny adres. Treść odpowiedzi błędu dostawcy nie wraca do aplikacji — klient dostaje krótki status. Gdy synteza się nie uda, zostaje bezpośrednia odpowiedź modelu-sędziego, a nie najdłuższy tekst.

## Integracja

Endpoint FastAPI `/chat` korzysta z `NexusCore.from_env()`. Zachowuje poprzednie wiadomości i osobowość asystenta, a końcową odpowiedź zwraca w dotychczasowym polu `reply`, którego oczekuje aplikacja Android.

## Testy

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

