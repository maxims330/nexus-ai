# AI_WORK_GUIDE.md — Przewodnik dla modeli AI pracujących nad NEXUS AI

**Status dokumentu:** Wygenerowany na podstawie kodu z gałęzi `feature/nexus-safe-autorepair` (SHA 082243a) oraz powiązanych PR #71/#72/#73.  
**Data:** 2026-12-09  
**Zasada:** Informacje oznaczono statusami. Nie opisuj funkcji jako działających, jeśli kod nie potwierdza pełnej implementacji.

## 1. Architektura projektu

NEXUS AI to polski asystent na Androida (Kivy) + backend FastAPI z silnikiem **NEXUS CORE**.

- **Klient mobilny** (`phone/`): Kivy UI, Local Instant Brain, notes/todos, Android intents (alarmy), stream czatu.
- **Backend** (`backend/`): FastAPI, endpointy `/chat`, `/chat/stream`, `/health`, `/capabilities`, `/tools/*`, `/dev/*` (na tej gałęzi).
- **Silnik** (`nexus_core/`): Orchestracja darmowych modeli (Groq, Cloudflare, opcjonalnie OpenRouter), hedged/precise, cooldown, cache.
- **NEXUS DEV / Ghost Hand foundation** (`nexus_dev/`): Bezpieczne snapshoty projektu, diagnostyka, repair/rollback, sandbox (ograniczony), test isolation. **Nie jest pełnym autonomicznym Ghost Hand.**

Wersja na tej linii: **0.4.3**.

## 2. Struktura katalogów i najważniejsze pliki

```
.
├── backend/                 # FastAPI app, security, tools (weather, currency, holidays, convert)
│   ├── app.py
│   ├── security.py
│   ├── tools/
│   └── dev_api.py           # /dev/* routes (na feature/nexus-safe-autorepair)
├── nexus_core/
│   ├── engine.py            # NEXUS CORE multi-model
│   └── local_brain.py       # Instant local responses
├── nexus_dev/               # DEV engine (snapshots, diagnostics, repair, sandbox)
├── phone/                   # Canonical Android client source
│   ├── main.py              # Główny UI Kivy
│   ├── notes_store.py
│   ├── android_intents.py
│   └── local_brain.py
├── tests/                   # unittest discovery
├── scripts/                 # sync_phone_zip, emulator_ui_smoke, keep_warm
├── .github/workflows/       # build-apk, nexus-core-tests, keep-warm
├── nexus_ai_phone_build.zip # Packaging artifact
├── buildozer.spec
├── render.yaml              # Opis free Render (nie wdraża sam)
├── NEXUS_STATUS.md
├── NEXUS_CORE_FREE_ONLINE.md
└── NEXUS_BACKEND_DEPLOY_PL.md
```

## 3. Backend i aplikacja Android

- Backend: Python 3.11, FastAPI, uvicorn. Klucze providerów wyłącznie w env (NIGDY w APK/repo).
- Android: Kivy + Buildozer. Canonical source w `phone/`. ZIP synchronizowany przez `scripts/sync_phone_zip.py`.
- Pakiet: `app.nexusai.nexusai`.

## 4. Komunikacja aplikacja ↔ backend

- Client → `POST /chat` lub `POST /chat/stream` (SSE: status/delta/final/error).
- Optional `NEXUS_API_KEY` header.
- Rate limit per IP (`NEXUS_RATE_LIMIT_PER_MINUTE`).
- Local Instant Brain działa offline / bez quota.
- Tools: `/tools/weather`, `/tools/currency`, `/tools/holidays`, `/tools/convert`.

## 5. System modeli AI i dostawców

**IMPLEMENTED + TESTED** (na podstawie `nexus_core/engine.py` i testów):

- Pool verified free models: Groq (`openai/gpt-oss-120b`, `gpt-oss-20b`, `qwen/qwen3.8-27b`), Cloudflare (`@cf/zai-org/glm-4.7-flash`, `@cf/google/gemma-4-26b-a4b-it`, `@cf/mistralai/mistral-small-3.1-24b-instruct`).
- OpenRouter opcjonalny (`:free`).
- Quality modes: `fast` (hedged, first wins) / `precise` (parallel + synthesize).
- HTTP 429 → provider cooldown.
- Soft-skip invalid providers.
- User-Agent fix dla Groq/Cloudflare.
- Local Instant Brain (czas, math, identity, diag).

**BLOCKED / PARTIALLY TESTED:**

- Pełny live Render deploy i klucze — wymaga osobnej konfiguracji env (nie w repo).
- Emulator full smoke — CI sprawdza strukturę APK, nie bootuje emulatora standardowo.

## 6. Ghost Hand i mechanizmy samonaprawy

Na gałęzi `feature/nexus-safe-autorepair` (PR #73):

- `nexus_dev/`: approval, diagnostics, feature_builder, gateway, manager, repair, reports, rollback, sandbox, test_engine, validator.
- `/dev/*` API z API-key + rate-limit guards.
- Snapshot projektu z wykluczeniem sekretów, .env, VCS, symlinks, private keys.
- Test isolation status reportowany uczciwie jako unavailable, jeśli brak realnego isolated runnera.

**Status:**

- Snapshot / restore / secret exclusion: **IMPLEMENTED + TESTED** (testy regresyjne istnieją).
- Full autonomous Ghost Hand / live sandbox execution: **BLOCKED** (wymaga skonfigurowanego isolated runnera i autoryzacji workspace).
- Nie opisuj jako działającego pełnego self-repair bez weryfikacji.

## 7. System testów i budowania APK

- Testy: `python -m unittest discover -s tests -v` (po `pip install -r requirements-dev.txt`).
- Compileall dla nexus_core, backend, nexus_dev.
- Workflow `nexus-core-tests.yml`: unit tests na PR/push.
- Workflow `build-apk.yml`: Buildozer debug APK (na zmiany phone/android). Wymaga stabilnych build-tools (35.0.0).
- Emulator smoke: `scripts/emulator_ui_smoke.py` (nie uruchamiany automatycznie w standardowym CI bez emulatora).

## 8. Instrukcje uruchamiania testów

```bash
python -m pip install -r requirements-dev.txt
python -m compileall -q nexus_core backend nexus_dev
python -m unittest discover -s tests -v
```

Dla zmian w phone: sprawdź `scripts/sync_phone_zip.py` i ewentualnie build-apk workflow.

## 9. Zasady pracy z GitHub Actions

- Istniejące workflow: nie wyłączaj, nie usuwaj.
- Nowe workflow powinny być lekkie (bez płatnych runnerów, bez niepotrzebnych buildów).
- Używaj wyłącznie `GITHUB_TOKEN` (automatyczny) lub skonfigurowanych Secrets. **Nigdy** nie commituj tokenów/kluczy.
- Status checki są widoczne w PR. Nie scalaj automatycznie.

## 10. Zależności i konfiguracja

- Backend: fastapi, uvicorn, pydantic.
- Dev tests: httpx.
- Android: Buildozer, Kivy (spec w buildozer.spec).
- Render: `render.yaml` opisuje free service — **nie wdraża sam**.
- Env (tylko na serwerze): klucze providerów, `NEXUS_API_KEY`, `NEXUS_BACKEND_HEALTH_URL`, itd.

## 11. Znane problemy i ograniczenia

- Emulator nie jest bootowany w standardowym CI → full UI smoke **PARTIALLY TESTED**.
- Ghost Hand: code restored; enable with `NEXUS_GHOST_WORKSPACE` (+ optional GitHub token for publish).
- Buildozer + najnowsze SDK może mieć problemy z build-tools (workaround w workflow).
- Free tier quota / cooldown — runtime behavior.
- Nie modyfikuj `main` bezpośrednio. Nie scalaj PR bez zielonych checków i zgody.

## 12. Funkcje — status rzeczywisty

| Funkcja | Status |
|---------|--------|
| Multi-model free pool (Groq/Cloudflare) | IMPLEMENTED + TESTED |
| Fast / Precise quality modes | IMPLEMENTED + TESTED |
| Local Instant Brain | IMPLEMENTED + TESTED |
| Chat + SSE stream | IMPLEMENTED + TESTED |
| Everyday tools (weather, currency, holidays, convert) | IMPLEMENTED + TESTED (na linii 0.4.0) |
| Notes / todos / alarms / chips / share | IMPLEMENTED + TESTED (PR #71) |
| Notes data protection + provider diagnostics | IMPLEMENTED (PR #72) |
| Safe project snapshots + /dev diagnostics | IMPLEMENTED + TESTED (PR #73) |
| Ghost Hand (plan→confirm→worktree; publish optional) | IMPLEMENTED (needs NEXUS_GHOST_WORKSPACE) |
| Live Render sandbox execution | BLOCKED |
| Host subprocess as “isolated” `/dev/tests` | FIXED fail-closed (0.4.3 audit) — registration rejected |
| `/dev` without `NEXUS_DEV_API_KEY` | FIXED fail-closed (404) |
| Ghost Hand `preferred_model` TypeError | FIXED (`quality=fast`) |
| Full autonomous repair + Render Sandboxes | BLOCKED |
| Emulator full UI smoke in CI | PARTIALLY TESTED / NOT IMPLEMENTED (brak boot w standard CI) |
| APK build | IMPLEMENTED (workflow) |

**Nie opisuj planowanych funkcji jako działających.**

## 13. Aktualny łańcuch PR (na 2026-12-09)

- PR #71: `cursor/everyday-0.4.0-3847` → `main` (everyday tools 0.4.0)
- PR #72: `fix/nexus-0.4.0-data-provider-diagnostics` → #71 head
- PR #73: `feature/nexus-safe-autorepair` → #72 head (safe snapshots + /dev)

Zachowuj zależności. Nie zmieniaj baz bez uzasadnienia.

---

**Następny agent:** Przeczytaj też `AI_REPO_STATUS.md` i ostatni wpis w `AI_HANDOFF.md`.
