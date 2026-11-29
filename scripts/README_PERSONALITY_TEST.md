# Lokalny test osobowości NEXUS (izolacja od produkcji)

## Stan infrastruktury

- W repozytorium **nie ma** osobnego środowiska staging.
- Jedyna usługa w `render.yaml` to `nexus-ai-backend`, gałąź deployu: **`feature/nexus-mobile-integration`** (to nie jest gałąź osobowości).
- Produkcyjny URL aplikacji **nie** powinien być celem tych testów.
- Skrypt `live_personality_check.py` domyślnie celuje w `http://127.0.0.1:8765` i **odmawia** hostów `onrender.com`, chyba że ustawisz `NEXUS_TEST_ALLOW_REMOTE=1`.

## Cel

Przetestować prompt z `feature/nexus-personality-v1` na **żywym modelu**, bez zmiany Render i bez ryzyka nadpisania produkcji.

Tester obejmuje:

- single-shot (naturalność, kontekst, rozumowanie, zachowanie),
- multi-turn (konsekwencja stylu, zmiana tematu, korekta, niezgoda, kroki techniczne),
- zapis raportu JSON do `scripts/reports/`,
- **ręczną** rubrykę oceny (bez automatycznego „score jakości”).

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

Ustaw **jednego** darmowego providera (przykład OpenRouter free):

```bash
export OPENROUTER_API_KEY="…"   # lokalnie; nie commituj; nie wklejaj na czacie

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

### 4. Start backendu (localhost)

```bash
uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

```bash
curl -s http://127.0.0.1:8765/health
```

Oczekuj m.in. `"core_ready": true` gdy konfiguracja modeli jest poprawna.

### 5. Uruchomienie testera

```bash
python scripts/live_personality_check.py
```

Raport: `scripts/reports/personality_report_*.json`

Opcjonalnie:

```bash
export NEXUS_TEST_BASE_URL=http://127.0.0.1:8765
export NEXUS_TEST_TIMEOUT=90
python scripts/live_personality_check.py
```

## Windows PowerShell

```powershell
git fetch origin
git checkout feature/nexus-personality-v1
python -m pip install -r backend/requirements.txt

$env:OPENROUTER_API_KEY = "…"   # tylko lokalnie
$env:NEXUS_FREE_MODELS = '[{"name":"openrouter-free","base_url":"https://openrouter.ai/api/v1","api_key_env":"OPENROUTER_API_KEY","model":"openrouter/free","free_tier_only":true,"timeout_seconds":45}]'
$env:NEXUS_JUDGE_PROVIDER = "openrouter-free"

# Terminal 1
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8765

# Terminal 2
$env:NEXUS_TEST_BASE_URL = "http://127.0.0.1:8765"
python scripts/live_personality_check.py
```

Jeśli uvicorn nie widzi zmiennych, ustaw je **w tym samym oknie**, w którym startujesz uvicorn.

## Porównanie dwóch przebiegów

1. Uruchom tester → zapisz `scripts/reports/personality_report_A.json`.
2. Zmień prompt / model (osobny etap) → drugi raport.
3. Porównaj `results[].turns[].reply` ręcznie według rubryki z pola `rubric` w JSON.

## Czego harness nie robi

- nie zmienia `render.yaml` / nie deployuje
- nie czyta sekretów z chmury
- nie commituje kluczy
- nie wystawia automatycznej oceny jakości (tylko status techniczny + rubryka ręczna)
- nie celuje domyślnie w produkcję

## Opcja późniejsza (tylko za Twoją zgodą)

Osobna usługa Render staging z gałęzią `feature/nexus-personality-v1` — **wymaga jawnej decyzji**. Obecny `render.yaml` zostaje nietknięty.
