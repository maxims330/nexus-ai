# Lokalny test osobowości NEXUS (Windows + izolacja od produkcji)

## Cel

Przetestować osobowość z gałęzi `feature/nexus-personality-v1` na **żywym modelu**, wyłącznie na Twoim komputerze (`http://127.0.0.1:8765`).

- **Nie** używamy produkcyjnego Render.
- Klucz API wpisujesz tylko lokalnie; skrypty **nie zapisują** go do repozytorium.
- Ocena naturalności jest **ręczna** (rubryka na końcu testera).

## Wymagania

1. Windows 10 lub 11.
2. Python **3.11** (dopuszczalne 3.10+). Instalator: https://www.python.org/downloads/  
   Zaznacz opcję **Add python.exe to PATH**.
3. Sklonowane repozytorium i gałąź `feature/nexus-personality-v1`.
4. Klucz API do **OpenRouter Free**. NEXUS odrzuca płatne provider-y.

## Szybka ścieżka Windows (zalecana)

Otwórz **PowerShell**. Przejdź do katalogu projektu (tam gdzie leży `backend` i `scripts`):

```powershell
cd ŚCIEŻKA\DO\nexus-ai
git checkout feature/nexus-personality-v1
```

### Krok A — sprawdzenie środowiska

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\check-env.ps1
```

Skrypt powie, czego brakuje (Python, pliki, pakiety, backend). **Nie pokazuje wartości kluczy.**

### Krok B — start backendu (okno 1)

```powershell
powershell -ExecutionPolicy Bypass -File scripts\windows\start-backend.ps1
```

1. Skrypt używa OpenRouter Free; nie wybiera płatnych providerów.
2. Gdy zapyta o klucz — **wklej klucz** (znaki będą ukryte).
3. Skrypt wygeneruje prywatny `NEXUS_CLIENT_TOKEN` i wyświetli go raz. Skopiuj go lokalnie.
4. Poczekaj na komunikat w stylu: `Uvicorn running on http://127.0.0.1:8765`.
5. **Zostaw to okno otwarte.**

Klucz istnieje tylko w pamięci tej sesji PowerShell. Po zamknięciu okna znika.

### Krok C — test osobowości (okno 2)

Otwórz **drugie** okno PowerShell w tym samym katalogu projektu:

```powershell
cd ŚCIEŻKA\DO\nexus-ai
powershell -ExecutionPolicy Bypass -File scripts\windows\run-personality-test.ps1
```

Tester poprosi o wklejenie tokenu klienta z pierwszego okna (wpis będzie ukryty). Tester:

- łączy się **tylko** z `http://127.0.0.1:8765`,
- odmawia adresów produkcyjnych,
- wypisuje odpowiedzi modelu,
- zapisuje raport w `scripts\reports\personality_report_*.json` (bez sekretów).

Na końcu zobaczysz **rubrykę oceny ręcznej** (A–F). Wypełnij ją sam — skrypt nie wystawia „oceny jakości”.

### Krok D — zatrzymanie

W oknie backendu: **Ctrl+C**.

---

## Gdzie wpisać klucz API?

**Tylko** gdy `start-backend.ps1` zapyta: `Klucz API` (ukryte wpisywanie).

- Nie wklejaj klucza do czatu, e-maila ani plików w repozytorium.
- Nie commituj plików `.env` z kluczem (ten flow ich nie tworzy).
- `start-backend.ps1` generuje token klienta na czas bieżącej sesji i pokazuje go lokalnie. Tester w drugim oknie poprosi o ten sam token.
- Jeśli aplikacja Android ma łączyć się z tym lokalnym backendem, wpisz ten sam token w Ustawieniach NEXUS.

---

## Co robi tester (skrót techniczny)

- Single-shot + **multi-turn** z narastającą `history` w formacie API:  
  `[{ "role": "user", "content": "..." }, { "role": "assistant", "content": "..." }, ...]`  
  (jak aplikacja Android; max 20 elementów).
- Payload `/chat`: `message`, `history`, `memory`, `assistant_name`, `personality`, `custom_instructions`.

---

## Ręczna ścieżka (bez skryptów Windows)

```powershell
python -m pip install -r backend\requirements.txt
$env:OPENROUTER_API_KEY = "…"   # tylko w tej sesji
$env:NEXUS_FREE_MODELS = '[{"name":"openrouter-free","base_url":"https://openrouter.ai/api/v1","api_key_env":"OPENROUTER_API_KEY","model":"openrouter/free","free_tier_only":true,"supports_vision":true,"timeout_seconds":45}]'
$env:NEXUS_JUDGE_PROVIDER = "openrouter-free"
python -m uvicorn backend.app:app --host 127.0.0.1 --port 8765
```

Drugie okno:

```powershell
$env:NEXUS_TEST_BASE_URL = "http://127.0.0.1:8765"
python scripts\live_personality_check.py
```

---

## Czego NIE robić

- Nie celować w URL Render / produkcję.
- Nie ustawiać `NEXUS_TEST_ALLOW_REMOTE=1` bez świadomej decyzji.
- Nie wklejać kluczy do GitHub / ticketów / czatu.
- Nie oczekiwać automatycznej „oceny osobowości” — tylko status techniczny + rubryka ręczna.

## Zależności a Python 3.11

`backend/requirements.txt`:

- `fastapi>=0.115,<1.0`
- `uvicorn[standard]>=0.30,<1.0`
- `pydantic>=2.0,<3.0`

Wszystkie wspierają Python **3.11** (także 3.10 i 3.12). Render w projekcie pinuje 3.11.11 — lokalnie trzymaj się 3.11, jeśli możesz.
