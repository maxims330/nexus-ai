# Lokalny test osobowości NEXUS (izolacja od produkcji)

## Stan infrastruktury (ustalone w audycie)

- W repozytorium **nie ma** osobnego środowiska staging.
- Jedyna usługa w `render.yaml` to `nexus-ai-backend`, gałąź deployu: **`feature/nexus-mobile-integration`** (to nie jest gałąź osobowości).
- Produkcyjny URL aplikacji (`https://nexus-ai-backend-4z66.onrender.com`) **nie** powinien być celem tych testów osobowości.
- CI (`.github/workflows/nexus-core-tests.yml`) odpala tylko unit testy i jest podpięte pod `feature/nexus-mobile-integration`.

## Cel

Przetestować prompt z `feature/nexus-personality-v1` na **żywym modelu**, bez zmiany Render i bez ryzyka nadpisania produkcji.

## Bezpieczna ścieżka: lokalny backend

### 1. Kod

```bash
git fetch origin
git checkout feature/nexus-personality-v1
```

### 2. Zależności

```bash
python -m pip install -r backend/requirements.txt
```

### 3. Zmienne środowiskowe (tylko na Twojej maszynie)

Ustaw **jednego** darmowego providera (przykład OpenRouter free — zgodny z allowlistą w kodzie):

```bash
export OPENROUTER_API_KEY="…"   # wklej lokalnie, nie commituj, nie wklejaj na czacie

export NEXUS_FREE_MODELS='[
  {
    "name": "openrouter-free",
    "base_url": "https://openrouter.ai/api/v1",
    "api_key_env": "OPENROUTER_API_KEY",
    "model": "openrouter/free",
    "free_tier_only": true,
    "timeout_seconds": 45
  }
]'
export NEXUS_JUDGE_PROVIDER=openrouter-free
```

Alternatywa (Groq free z allowlisty):

```bash
export GROQ_API_KEY="…"
export NEXUS_FREE_MODELS='[
  {
    "name": "groq-oss-20b",
    "base_url": "https://api.groq.com/openai/v1",
    "api_key_env": "GROQ_API_KEY",
    "model": "openai/gpt-oss-20b",
    "free_tier_only": true,
    "timeout_seconds": 45
  }
]'
export NEXUS_JUDGE_PROVIDER=groq-oss-20b
```

**Nie** wklejaj wartości kluczy do repo, ticketów ani rozmowy z asystentem.

### 4. Start backendu (localhost)

```bash
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Sprawdzenie:

```bash
curl -s http://127.0.0.1:8765/health
```

### 5. Siedem scenariuszy

W drugim terminalu (ten sam katalog repo):

```bash
python scripts/live_personality_check.py
```

Opcjonalnie inny host/port:

```bash
export NEXUS_TEST_BASE_URL=http://127.0.0.1:8765
python scripts/live_personality_check.py
```

Skrypt wypisze odpowiedzi modelu. **Ocena naturalności jest ręczna** — skrypt sprawdza tylko dostępność i niepustą `reply`.

## Czego ten harness nie robi

- nie zmienia `render.yaml`
- nie deployuje na Render
- nie czyta ani nie nadpisuje sekretów w chmurze
- nie commituje kluczy
- nie wywołuje domyślnie URL-a produkcyjnego

## Opcja późniejsza (tylko za Twoją zgodą)

Osobna usługa Render typu *Blueprint/staging* z inną nazwą i gałęzią `feature/nexus-personality-v1` — **wymaga jawnej decyzji i nie jest częścią tego kroku**. Obecny `render.yaml` zostaje nietknięty.
