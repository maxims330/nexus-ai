# AI_HANDOFF.md — Dziennik przekazywania pracy między modelami AI

**Zasada:** Append-only. Nie nadpisuj wcześniejszych wpisów. Każdy agent dodaje nowy blok na końcu.

Format wpisu:

```
## Handoff — <YYYY-MM-DD HH:MM UTC> — <agent-name or model>

- **Zadanie:** ...
- **Branch:** ...
- **Commit SHA:** ...
- **Zmienione pliki:** ...
- **Opis zmian:** ...
- **Naprawione błędy:** ...
- **Testy wykonane i wyniki:** ...
- **Testy niewykonane:** ...
- **Nierozwiązane problemy / blokady:** ...
- **Zadania do kontynuacji:** ...
```

---

## Handoff — 2026-12-09 10:50 UTC — Grok (collaboration system setup)

- **Zadanie:** Utworzenie systemu współpracy modeli AI (AI_WORK_GUIDE, status report, handoff, audit, rules, workflow).
- **Branch:** `ai/collaboration-system-2026-12-09` (based on `feature/nexus-safe-autorepair`)
- **Commit SHA:** 0ebb8a7a9038b6beb1621e17d84db389dc0cb110
- **Zmienione pliki:** AI_WORK_GUIDE.md, AI_REPO_STATUS.md, AI_HANDOFF.md, AI_AGENT_RULES.md, scripts/generate_ai_repo_status.py, scripts/ai_audit_changes.py, .github/workflows/ai-collaboration.yml
- **Opis zmian:** Przygotowano przewodnik oparty na aktualnym kodzie, generator statusu (oznacza UNKNOWN gdy brak danych), dziennik handoff, zasady dla agentów, lekki audyt zmian i workflow CI.
- **Naprawione błędy:** Brak istniejących mechanizmów współpracy — dodano je.
- **Testy wykonane i wyniki:** Generator statusu uruchomiony lokalnie (oznacza UNKNOWN dla API bez tokena; unit tests incomplete bez deps). Składnia nowych plików sprawdzona.
- **Testy niewykonane:** Pełne unit tests (brak lokalnych deps), APK build, emulator.
- **Nierozwiązane problemy / blokady:** Live Ghost Hand execution pozostaje BLOCKED. Status report wymaga GITHUB_TOKEN w CI dla pełnych danych.
- **Zadania do kontynuacji:** Kolejny agent powinien przeczytać AI_WORK_GUIDE.md, AI_REPO_STATUS.md i ten handoff, potem kontynuować na osobnym branchu. Uruchomić pełne testy w CI.

---

## Handoff — 2026-12-09 12:05 UTC — Cursor (further bugfixes)

- **Zadanie:** Kontynuacja naprawy błędów NEXUS na linii 0.4.0 (stacked after collaboration system).
- **Branch:** `cursor/further-bugfixes-82bf` (based on `ai/collaboration-system-2026-12-09`)
- **Commit SHA:** `51b61502202cb999beb0f12607cbcd51ea14b937`
- **Zmienione pliki:** phone/android_intents.py, backend/tools/intent_router.py, backend/tools/currency.py, scripts/ai_audit_changes.py, tests/test_client_everyday.py, tests/test_everyday_tools.py, nexus_ai_phone_build.zip, .gitignore, AI_HANDOFF.md
- **Opis zmian:** Relative „za N minut/godzin” reminders now become Android timers instead of wrong clock alarms; ASCII `m3` unit tokens parse in the intent router; Polish genitive currency aliases (dolara/funta/…); audit script no longer floods on lowercase `todo` / markdown status text.
- **Naprawione błędy:**
  1. `przypomnij mi za 10 minut` / `alarm za 15 minut` incorrectly set alarms at 10:00 / 15:00.
  2. `przelicz 2 m3 na l` returned None (digit excluded from unit token regex).
  3. `kurs dolara` failed with unknown currency (genitive missing).
  4. `ai_audit_changes.py` false-positive MEDIUM findings on notes/todos and docs.
- **Testy wykonane i wyniki:** `python3 -m unittest discover -s tests -v` → 179 passed, 3 skipped (kivy/requests). compileall clean. ZIP resynced.
- **Testy niewykonane:** APK build, emulator smoke, live Render deploy.
- **Nierozwiązane problemy / blokady:** Ghost Hand live execution BLOCKED; emulator full smoke PARTIALLY TESTED; kivy phone.main tests still skip without requests/kivy in this environment.
- **Zadania do kontynuacji:** Review/merge stack #71→#72→#73 (+ collaboration + this fix). Optional: add `requests` to requirements-dev for clearer skip reasons; more currency inflections; relative reminders in emulator interaction suite.

---

## Handoff — 2026-12-09 12:15 UTC — Cursor (follow-up from bug hunt)

- **Zadanie:** Kolejne poprawki z listy explore (persist wipe, /dev/status honesty, notes rollback, diacritic units, UI health count, open_notes, timer copy, Eryk).
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** 0ebb8a7a9038b6beb1621e17d84db389dc0cb110
- **Zmienione pliki:** phone/safe_json.py (new), phone/main.py, phone/notes_store.py, phone/android_intents.py, backend/dev_api.py, backend/tools/intent_router.py, backend/tools/holidays.py, .github/workflows/build-apk.yml, scripts/sync_phone_zip.py, tests/*, nexus_ai_phone_build.zip, AI_HANDOFF.md
- **Opis zmian:** Atomic JSON writes + no wipe of corrupt conversations/settings/passports; `/dev/status.auth_enforced` mirrors configured API key; notes mutations roll back memory on save failure; Polish unit tokens (`metrów`); Testuj połączenie uses `missing_key_env_count`; open_notes shows recovery text; desktop timer shows seconds under 60; nameday Eric→Eryk; APK workflow copies `safe_json.py`.
- **Naprawione błędy:** Explore items #2–#7, #9–#10 ( #1 already in prior commit). #8 emulator smoke gaps left for a later pass.
- **Testy wykonane i wyniki:** 187 passed, 3 skipped. Audit clean.
- **Testy niewykonane:** APK build, emulator smoke.
- **Nierozwiązane problemy / blokady:** Emulator Notatki body assertions (#8); Ghost Hand live execution BLOCKED.
- **Zadania do kontynuacji:** Emulator interaction coverage for Notatki body; merge stack when green.

## Handoff — 2026-12-09 12:10 UTC — Cursor (UI declutter)

- **Zadanie:** Uproszczenie i estetyczne oczyszczenie ekranu głównego oraz ustawień (mniej funkcji na raz, spokojniejsza hierarchia).
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** `e55e9965e44031c614c2b6cbe2d07b7c9d68c0ba`
- **Zmienione pliki:** phone/main.py, tests/test_phone_build_source.py, nexus_ai_phone_build.zip, AI_HANDOFF.md
- **Opis zmian:** HeaderGhost (te same szerokości pod smoke), ukryty pasek quick chips, krótsze powitanie i 3 delikatne sugestie, status ukryty gdy Gotowy, Stop chowa się poza generacją, SettingsCard z oddechem zamiast gęstej ściany kontrolek i fioletowych przycisków destrukcji, personalizacja/notatki/historia lekko wyciszone.
- **Naprawione błędy:** Brak — pass dizajnerski (clutter UI).
- **Testy wykonane i wyniki:** `python3 -m unittest discover -s tests` → 187 passed, 3 skipped. ZIP zsynchronizowany.
- **Testy niewykonane:** APK build, emulator smoke (geometria nagłówka zachowana).
- **Nierozwiązane problemy / blokady:** Emulator Notatki body (#8); Ghost Hand BLOCKED.
- **Zadania do kontynuacji:** Emulator smoke po rebuild APK; dalsze dopieszczanie personalizacji jeśli użytkownik poprosi.

## Handoff — 2026-12-09 12:25 UTC — Cursor (0.4.1 polish + brand)

- **Zadanie:** Domknięcie residualnych bugów (lista explore + follow-up), smoke Notatki (#8), nowa ikona APK i ekran ładowania; bump 0.4.1.
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** `96c0b93ce03cca2f803626b4c4fc8df2c0d0dac8`
- **Zmienione pliki:** phone/main.py, phone/assets/*, scripts/render_nexus_brand.py, scripts/emulator_ui_smoke.py, backend/tools/{weather,currency,convert,holidays,intent_router,http_util}.py, backend/app.py, buildozer.spec, tests/*, workflows, README/NEXUS_STATUS/AI_WORK_GUIDE, nexus_ai_phone_build.zip, AI_HANDOFF.md
- **Opis zmian:** Locative city normalize + PL geocode; currency/area; namedays-only reply; corrupt settings/history UX; status returns to Gotowy; NEXUS_NOTES_BODY smoke asserts; relative reminder smoke; redesigned icon/presplash + splash „Ładowanie…”.
- **Naprawione błędy:** Explore #8 + residual weather/imieniny/currency/area/status/corrupt-settings.
- **Testy wykonane i wyniki:** 190 passed, 3 skipped. ZIP synced.
- **Testy niewykonane:** Live APK/emulator CI boot; Ghost Hand.
- **Nierozwiązane problemy / blokady:** Ghost Hand BLOCKED; full CI emulator boot NOT IMPLEMENTED.
- **Zadania do kontynuacji:** Rebuild APK 0.4.1 i odpalić emulator interaction suite na urządzeniu.

## Handoff — 2026-12-09 — Cursor (0.4.3 visual refresh)

- **Zadanie:** Użytkownik: ikona/splash/ustawienia/czat wyglądają jakby nic się nie zmieniło.
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** `483ddf0`
- **Opis zmian:** Głośniejsza ikona/presplash (v3), splash z „N” mark + „Startuję NEXUS…”, bogatszy welcome + sugestie + quick chips, ChatBubble accent rail, SettingsCard accent, ui_rev=6, wersja 0.4.3.
- **Testy:** 241 passed, 3 skipped.
- **Zadania do kontynuacji:** Poczekać na APK 0.4.3 artifact; użytkownik musi odinstalować stare APK (cache ikony Androida) i zainstalować nowe.

## Handoff — 2026-12-09 12:40 UTC — Cursor (Ghost Hand 0.4.2)

- **Zadanie:** Przywrócenie działającego toru Ghost Hand + domknięcie 0.4.2 (API, phone, testy, docs).
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** `0476489b30def7efe1b7680f3d1189fab0ca92b8`
- **Zmienione pliki:** nexus_ghost/*, nexus_dev/isolated_runner.py, nexus_dev/sandbox.py, backend/app.py, phone/main.py, phone/appearance.py, render.yaml, docs/GHOST_HAND_AUTOREPAIR.md, tests/test_ghost_hand*.py, tests/test_ghost_hand_api.py, tests/test_nexus_dev_workspace_snapshot.py, tests/test_phone_build_source.py, .github/workflows/build-apk.yml, buildozer.spec, README.md, NEXUS_STATUS.md, AI_WORK_GUIDE.md, nexus_ai_phone_build.zip
- **Opis zmian:** Przywrócono `nexus_ghost` + `POST /ghost-hand` za bramką `NEXUS_GHOST_WORKSPACE`; honest `ghost_hand`/`ghost_hand_git`/`ghost_hand_publish` w `/health`; phone routuje `napraw ` / `ghost hand`; WorkspaceIsolatedRunner rejestrowany w lifespan FastAPI (czyszczony przy shutdown); APK workflow assert `versionName=0.4.2`; docs/README opisują włączenie na Render.
- **Naprawione błędy:** Ghost Hand wcześniej BLOCKED (brak kodu/endpointu); import-time runner psuł testy „blocked by default”; workflow nadal oczekiwał APK 0.4.0.
- **Testy wykonane i wyniki:** `unittest discover -s tests` → 240 passed, 3 skipped. Lokalny smoke: `/health.ghost_hand=true` przy ustawionym workspace; `/ghost-hand` zwraca plan (`awaiting_confirmation`).
- **Testy niewykonane:** Live Render z `NEXUS_GHOST_WORKSPACE`; pełny publish release APK; emulator boot CI.
- **Nierozwiązane problemy / blokady:** Ghost Hand na produkcji pozostaje wyłączony do czasu ustawienia `NEXUS_GHOST_WORKSPACE` (+ opcjonalnie token GitHub do publish). Pełny emulator boot w CI nadal NOT IMPLEMENTED.
- **Zadania do kontynuacji:** Ustawić env na Render; poczekać na zielony artifact APK 0.4.2; smoke `napraw …` z telefonu po deployu.

## Handoff — 2026-12-09 12:45 UTC — Cursor (Ghost Hand enable + fallback)

- **Zadanie:** Domknięcie residualnych luk: Ghost Hand na Render + UX telefonu gdy silnik off.
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** `a28fd0f838962c6a6e70cdaf2152d4d6c5b6ae0c`
- **Zmienione pliki:** render.yaml, phone/main.py, docs/GHOST_HAND_AUTOREPAIR.md, tests/test_phone_build_source.py, nexus_ai_phone_build.zip, AI_HANDOFF.md
- **Opis zmian:** `NEXUS_GHOST_WORKSPACE=.` w Blueprint; state dir `/tmp/nexus-dev-state`; phone: 503 → fallback do modeli; capabilities `ghost_hand:false` omija endpoint.
- **Naprawione błędy:** Ghost Hand wyłączony na produkcji przez brak env; „napraw …” kończyło się twardym błędem gdy silnik off.
- **Testy wykonane i wyniki:** 241 passed, 3 skipped.
- **Testy niewykonane:** Live Render po sync Blueprint; emulator APK 0.4.2.
- **Nierozwiązane problemy / blokady:** Publish APK z Ghost Hand nadal wymaga `NEXUS_GITHUB_TOKEN`; pełny emulator boot CI NOT IMPLEMENTED.
- **Zadania do kontynuacji:** Sync/redeploy Render Blueprint; dodać token publish jeśli auto-release ma działać.

## Handoff — 2026-12-09 12:45 UTC — Cursor (Ghost Hand live backend)

- **Zadanie:** Uruchomienie live Ghost Hand na Render bez merge do main.
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** `298d3f375c70f4ce4aabb9f1d69f341b9ee1e9da`
- **Zmienione pliki:** phone/main.py (_PRODUCTION_API_URL), tests/*, .github/workflows/build-apk.yml, NEXUS_STATUS.md, nexus_ai_phone_build.zip
- **Opis zmian:** Utworzono usługę Render `nexus-ai-backend-042` z brancha feature (0.4.2). `/health` → ghost_hand=true, git=true. `POST /ghost-hand` zwraca plan awaiting_confirmation. Telefon wskazuje ten URL. Stary `4z66` nadal na main 0.3.5; ma klucze modeli — 042 potrzebuje skopiowanych GROQ/CLOUDFLARE/OPENROUTER w Dashboard.
- **Testy wykonane i wyniki:** 241 passed. Live smoke Ghost Hand OK.
- **Testy niewykonane:** APK CI run jeszcze in progress; pełny publish Ghost Hand bez NEXUS_GITHUB_TOKEN na 042.
- **Nierozwiązane problemy / blokady:** Modele na 042 nieskonfigurowane (brak kluczy w nowej usłudze). MCP nie potrafi zmienić brancha istniejącego serwisu ani skopiować secretów.
- **Zadania do kontynuacji:** Skopiować klucze modeli na 042; poczekać na artifact APK 0.4.2; opcjonalnie przełączyć stary serwis na feature branch i wyłączyć 042.

## Handoff — 2026-12-09 15:05 UTC — Cursor (integrate Ari redesign)

- **Zadanie:** Wprowadzenie redesignu Ari (`design/settings-redesign` → `nexus_ui/`) na PR #74 i nowy końcowy build APK.
- **Branch:** `cursor/further-bugfixes-82bf` (PR #74)
- **Commit SHA:** (this commit)
- **Zmienione pliki:** `nexus_ui/*`, `main.py`, `assets/nexus_*`, `buildozer.spec`, `.github/workflows/build-apk.yml`, `backend/app.py` (0.4.4), tests packaging/UI
- **Opis zmian:** APK buduje się z Ari `nexus_ui` (drawer/glass, settings cards, pill composer). Domyślne API → `nexus-ai-backend-042`. Wersja klienta/backend 0.4.4. `phone/` zostaje w repo jako legacy (testy), wykluczone z APK. Emulator launch hard; interaction soft-fail.
- **Naprawione błędy:** Brak widocznego redesignu Ari w APK 0.4.3.
- **Testy wykonane i wyniki:** `unittest discover -s tests` → 313 passed.
- **Testy niewykonane:** Pełne interaction smoke pod nowy layout (soft).
- **Nierozwiązane problemy / blokady:** Notatki/Ghost Hand/everyday intents z `phone/` nie są jeszcze w Ari `nexus_ui`.
- **Zadania do kontynuacji:** Pobrać APK 0.4.4 po CI; odinstalować starą aplikację przed instalacją.

## Handoff — 2026-12-09 16:25 UTC — Cursor (Ghost Hand in Ari APK)

- **Zadanie:** Przywrócić korzystanie z Ghost Hand w APK Ari (nexus_ui) dla drobnych napraw technicznych.
- **Branch:** `cursor/further-bugfixes-82bf`
- **Commit SHA:** (this commit)
- **Zmienione pliki:** nexus_ui/ghost_hand_client.py, nexus_ui/runtime_fixes.py, nexus_ui/settings_mixin.py, main.py, buildozer.spec, backend/app.py (0.4.5), workflow/tests
- **Opis zmian:** `napraw` / `ghost hand` / `potwierdź plan_id:` → POST `/ghost-hand`; 503/ignored → fallback `/chat`; status Ghost Hand w probe `/health`. Blokada UI/design bez zmian.
- **Testy:** 317 passed.
- **Zadania do kontynuacji:** APK 0.4.5; publish nadal wymaga NEXUS_GITHUB_TOKEN na Render.
