# NEXUS AI: darmowy backend online

## Założona architektura

- APK Android komunikuje się z backendem przez HTTPS.
- Backend FastAPI działa na darmowej usłudze Render.
- NEXUS CORE trzyma pulę do sześciu darmowych modeli (3 Groq + 3 Cloudflare), ale na pytanie odpala krótki wyścig (`NEXUS_RACE_SIZE`, domyślnie 2).
- Soft deadline + krótki grace po pierwszej odpowiedzi: bez czekania na najwolniejszy model.
- Po HTTP 429 model dostaje cooldown, a kolejne pytanie idzie na innych z puli.
- Synteza tylko gdy jest więcej niż jedna odpowiedź; przy jednej — szybka ścieżka.
- Klucze API znajdują się wyłącznie w zmiennych środowiskowych backendu. Nie są umieszczane w APK ani repozytorium.

## Ważne ograniczenie darmowego hostingu

Render Free usypia usługę po 15 minutach bez ruchu. Pierwsze zapytanie po uśpieniu może czekać około minuty na uruchomienie. Darmowy plan ma też limit 750 godzin pracy usługi na miesiąc. Nie podpinamy płatności i nie przełączamy na płatny plan.

### Keep-warm (mniej czekania, nadal za darmo)

Po wdrożeniu pinguj `GET /health` co ~10 minut, żeby usługa nie zasypiała:

```bash
NEXUS_BACKEND_URL=https://<twoja-usluga>.onrender.com ./scripts/keep_warm.sh
```

Albo włącz workflow `.github/workflows/keep-warm.yml`: w sekretach repo ustaw `NEXUS_BACKEND_HEALTH_URL` na ten sam adres (bazowy albo `.../health`). Bez sekretu job się pomija.

Uwagi:
- Keep-warm 24/7 ≈ 720 h/mies. na jednej usłudze Free — mieści się w limicie ~750 h.
- **Zawieś / usuń starą zbędną usługę** (np. poprzedni region frankfurt), inaczej dwie instancje zjedzą limit.
- Skrypt wymaga HTTPS; nie wklejaj kluczy API do crona.

## Przygotowane wdrożenie

Plik `render.yaml` definiuje:
- darmową usługę `nexus-ai-backend`,
- instalację zależności z `backend/requirements.txt`,
- start FastAPI przez Uvicorn,
- test zdrowia pod adresem `/health`,
- sekrety/zmienne do uzupełnienia w panelu Render.

Szablon lokalny bez tajnych wartości: `.env.example` (nazwy zgodne z `NexusCore.from_env()`).

## Checklista przed pierwszym Blueprint Sync na Render

Te kroki wykonuje właściciel repozytorium w panelu Render. Sam commit `render.yaml` **nie** wdraża usługi.

1. Utwórz Blueprint z pliku `render.yaml` (plan Free), bez podpinania płatności.
2. Przy pierwszym tworzeniu uzupełnij w Dashboard wartości `sync: false`:
   - `NEXUS_FREE_MODELS` (JSON jak poniżej; zamień `YOUR_ACCOUNT_ID`),
   - `GROQ_API_KEY`,
   - `CLOUDFLARE_API_TOKEN`,
   - `OPENROUTER_API_KEY` (opcjonalnie — włącza modele OpenRouter `:free`),
   - `NEXUS_API_KEY` tylko wtedy, gdy `/chat` ma wymagać klucza; puste zostawia dostęp otwarty.
3. Potwierdź, że `NEXUS_JUDGE_PROVIDER` wskazuje istniejące `name` z listy modeli (domyślnie `groq-oss-120b`).
4. Po udanym deployu sprawdź `GET https://<host>/health`.
5. Dopiero po zielonym HTTPS wpisz adres usługi w Ustawieniach APK jako adres API.
6. Nie uznawaj Rendera za działający wyłącznie na podstawie obecności `render.yaml` w repozytorium.

## Zmienne środowiskowe

W panelu Render należy ustawić:

`NEXUS_FREE_MODELS` (pula darmowych modeli (Groq + Cloudflare + opcjonalny OpenRouter) — skopiuj z `.env.example` albo użyj JSON poniżej; zamień `YOUR_ACCOUNT_ID`):

```json
[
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
    "timeout_seconds": 35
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
]
```

Dodatkowo:
- `GROQ_API_KEY`: klucz z konta Groq pozostającego na Free Tier, bez metody płatności.
- `CLOUDFLARE_API_TOKEN`: token Cloudflare z uprawnieniem Workers AI. Konto ma pozostać na Workers Free.
- `NEXUS_JUDGE_PROVIDER`: `groq-oss-120b`.
- `NEXUS_RACE_SIZE`: max modeli w hedged path (domyślnie `2` = primary + ewentualny backup).
- `NEXUS_HEDGE_DELAY_SECONDS`: po tylu sekundach bez odpowiedzi startuje backup (domyślnie `1.2`).
- `NEXUS_SOFT_DEADLINE_SECONDS`: maksymalny czas czekania (domyślnie `12`).
- `NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS`: minimum odpowiedzi (domyślnie `1` = first wins).
- `NEXUS_EXTRA_ANSWER_WAIT_SECONDS`: grace po pierwszej odpowiedzi (domyślnie `0`).
- `NEXUS_PROVIDER_COOLDOWN_SECONDS`: cooldown po HTTP 429 (domyślnie `60`).
- `NEXUS_ANSWER_CACHE_TTL_SECONDS`: cache identycznych pytań (domyślnie `90`).
- `NEXUS_API_KEY` (opcjonalnie): gdy ustawiony, `/chat` wymaga nagłówka `X-Nexus-Api-Key` albo `Authorization: Bearer`. Puste = dostęp bez klucza, zgodny ze starszymi APK.
- `NEXUS_RATE_LIMIT_PER_MINUTE`: limit żądań `/chat` na adres IP (domyślnie `30`).
- `NEXUS_TRUST_PROXY`: w Blueprint ustawione na `true`, bo Render dopisuje adres klienta na końcu `X-Forwarded-For`. Lokalnie zostaw puste.

Wartości `YOUR_ACCOUNT_ID` nie wolno zostawić bez zastąpienia prawdziwym identyfikatorem konta Cloudflare. Kluczy API nie wysyła się w rozmowie ani nie zapisuje w plikach repozytorium.

## Po wdrożeniu

Render poda adres HTTPS usługi. Ten adres trzeba wpisać w aplikacji NEXUS w Ustawieniach jako adres API. Aplikacja ma już pole do zmiany adresu serwera, więc nie trzeba przebudowywać APK tylko po to, aby wskazać inny backend.

## Limity i koszty

Każde pytanie wysyła zwykle `NEXUS_RACE_SIZE` żądań (domyślnie 2), czasem syntezę, a przy totalnej porażce falę zapasową. To zużywa limity wolniej niż odpalanie całej szóstki naraz. Po wyczerpaniu limitu u wszystkich modeli NEXUS zwraca błąd — nigdy płatny fallback. Darmowe limity i dostępność modeli mogą się zmieniać.
