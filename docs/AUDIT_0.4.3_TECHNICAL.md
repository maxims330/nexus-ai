# Audyt techniczny NEXUS AI 0.4.3

Data: 2026-12-09  
Gałąź: `cursor/further-bugfixes-82bf`  
PR: #74  
SHA bazowy: `e3a71c12026a53fc61c3ea1818d7a55ad9e4ac02`  
SHA końcowy (tip gałęzi po raporcie): patrz `git rev-parse origin/cursor/further-bugfixes-82bf`  
SHA naprawczy (fail-closed + phone data): `20094079088f2d547cf4d0498a2983dad2d8ef9a`  

Zakres: sprawność i bezpieczeństwo. **Bez zmian designu / UI Ari.**

## 1. Wykryte błędy

| ID | Problem | Status |
|---|---|---|
| I1 | `WorkspaceIsolatedRunner.executes_isolated=True` + lifespan rejestracja → host `subprocess.run` udawał izolację; `/dev/tests` odblokowane | **FIXED** (fail-closed) |
| I2 | Live Render `nexus-ai-backend-042` nadal raportuje `test_execution_ready=true` / `workspace-subprocess` | **BLOCKED** (wymaga redeploy — nie wykonano) |
| D1 | Uszkodzone wpisy historii (`[null]`) → crash przy `c.get` | **FIXED** |
| D2 | Po corrupt JSON „usuń wszystkie rozmowy” nie czyściło guardu → persist nadal zablokowany | **FIXED** |
| D3 | Cancel + nowy send: stary worker mógł dostać się do `_show_reply` | **FIXED** (`_request_generation`) |
| D4 | `persist()` OSError mógł wywalić ścieżkę send | **FIXED** |
| S1 | Render Sandboxes jako prawdziwa izolacja | **BLOCKED** (architektura w stubie, brak credentials/probe) |
| B1 | Stary backend `4z66` timeout na `/health` w czasie audytu | **PARTIALLY TESTED** |
| B2 | `042` `/dev/status` `auth_enforced=false` (brak `NEXUS_API_KEY`) | **VERIFIED** (ryzyko; bez zmiany prod) |
| B3 | Ghost Hand plan na `042` zwrócił TypeError w raporcie diagnostycznym | **PARTIALLY TESTED** |
| A1 | Emulator interaction suite | **NOT TESTED** |
| A2 | Pełny build APK po tych poprawkach | **NOT TESTED** (celowo: najpierw kod+testy) |

## 2. Zastosowane poprawki

- `nexus_dev/isolated_runner.py` — runner hostowy `executes_isolated=False`; `register_default_isolated_runner()` = no-op.
- `nexus_dev/test_engine.py` — lista zabronionych mechanizmów (`workspace-subprocess`, `subprocess`, …).
- `nexus_dev/render_sandbox_runner.py` — stub architektury Render Sandboxes, zawsze BLOCKED.
- `backend/app.py` lifespan — nie odblokowuje `/dev/tests`; czyści runner przy shutdown.
- `phone/main.py` — sanitizacja historii/paszportów, delete-all odblokowuje zapis, generation id, OSError w persist. **Bez zmian layoutu/kolorów/ikon.**
- Testy: `tests/test_isolation_fail_closed.py`, `tests/test_phone_history_safety.py`; poprawka `test_api_request_boundaries.py`.

## 3. Wyniki testów

| Suite | Wynik |
|---|---|
| `python3 -m unittest discover -s tests` | **PASSED** — 263 tests, 0 failed |
| Emulator UI | **NOT TESTED** |
| APK CI build (ten commit) | **NOT TESTED** |

## 4. Backend live (bez deployu)

| Endpoint / usługa | Wynik |
|---|---|
| `042` `/health` | **VERIFIED** ok, version `0.4.2` (nie 0.4.3), models_ready, ghost_hand true, publish false |
| `042` `/capabilities` | **VERIFIED** |
| `042` `/chat` local instant | **VERIFIED** (`2+2` → 4) |
| `042` `/chat/stream` | **VERIFIED** SSE status/delta/final |
| `042` `/tools/weather` | **VERIFIED** |
| `042` `/ghost-hand` | **PARTIALLY TESTED** — 200 awaiting_confirmation, treść z TypeError |
| `042` `/dev/status` | **VERIFIED** obecnie `test_execution_ready=true` (stary kod) — po deployu musi być false |
| `4z66` `/health` | **FAILED**/timeout w trakcie audytu; `/capabilities` działało wcześniej |
| Telefon default URL | **VERIFIED** `https://nexus-ai-backend-042.onrender.com` |

## 5. Stan izolacji / sandboxa

| Element | Status |
|---|---|
| Fałszywa izolacja host subprocess | **FIXED** w kodzie gałęzi |
| `/dev/tests` bez prawdziwego sandboxa | **BLOCKED** (fail-closed) |
| Render Sandboxes integration | **BLOCKED** |
| Ghost Hand worktree + compileall only | **VERIFIED** w testach jednostkowych |
| Live `/dev` na 042 po fix | **NOT TESTED** (brak deploy) |

## 6. Android / dane

| Obszar | Status |
|---|---|
| Atomic JSON settings/conversations/notes | **VERIFIED** (testy + kod) |
| Corrupt JSON preserve | **VERIFIED** |
| Historia non-dict / delete-all / stale reply | **PASSED** (nowe testy) |
| Draft on pause / pinned_facts atomic | **PARTIALLY TESTED** (znane luki, nie naprawiane teraz) |
| Wygląd / ikony / splash | **NIE ZMIENIANE** w tym audycie |

## 7. Blokady pozostałe

1. Redeploy `nexus-ai-backend-042` na SHA z fail-closed — **wymaga zgody użytkownika**.
2. Prawdziwy sandbox (Render) — brak `RENDER_API_KEY` / `RENDER_WORKSPACE_ID` + brak wdrożonego probe.
3. `NEXUS_API_KEY` nie ustawiony na 042 → `/dev/*` bez wymuszonego auth.
4. `ghost_hand_publish=false` — brak `NEXUS_GITHUB_TOKEN`.
5. Emulator / APK po tym audycie — celowo odłożone.

## 8. Kryterium „GOTOWE”

Nie użyto statusu GOTOWE. Kod gałęzi jest **gotowy do niezależnego audytu** po review tego diffu i zielonych testach lokalnych; live backend nadal wymaga deployu, żeby izolacja była zgodna z kodem.
