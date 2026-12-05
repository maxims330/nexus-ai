# AUDYT NEXUS DEV — raport dla niezależnej weryfikacji

**Repozytorium:** `maxims330/nexus-ai`
**Gałąź:** `astra/client-b-integration`
**HEAD, na którym prowadzono odczysty kodu:** `b4cb7072c8a36e698e354253195d01e6e4cb53b1`
**Data:** 2026-12-05
**Tryb pracy:** wyłącznie READ-ONLY — nie zmieniono żadnego pliku kodu, nie zmieniono żadnego testu, nie wykonano patcha
**Wersja raportu:** 2.0 (finalizacja — domknięcie luki 45/45 i weryfikacja planu patcha)

---

## 0. Jak zweryfikować ten audyt niezależnie

Każdy odczytany plik ma podany blob SHA z drzewa GitHuba. Możesz potwierdzić dowolne twierdzenie:

```bash
git fetch origin astra/client-b-integration
git cat-file -p <BLOB_SHA>
```

albo przez GitHub API:

```
https://api.github.com/repos/maxims330/nexus-ai/contents/<SCIEZKA>?ref=b4cb7072c8a36e698e354253195d01e6e4cb53b1
```

---

## 1. Punkt wyjścia — fakt weryfikacyjny użytkownika

* HEAD: `b4cb7072c8a36e698e354253195d01e6e4cb53b1`
* Run `47559169600` należy do workflow **NEXUS Client B full validation**
* Plik workflow: `.github/workflows/nexus-client-b-ci.yml`
* Zawiódł krok 7: **Run complete unittest suite**
* Krok 8 (pytest) został pominięty
* Pełne drzewo zawiera **45 plików `tests/test_*.py`**
* `.github/workflows/nexus-dev-ci.yml` **NIE ISTNIEJE** na tym HEAD

---

## 2. Ograniczenia narzędziowe

Konektor GitHub w tej sesji **nie wystawia narzędzia do odczytu workflow runs, zadań ani logów CI**. Dostępne są wyłącznie operacje na plikach, gałęziach, commitach, issues, PR-ach, tagach, release'ach i collaboratorach.

**Konsekwencja:** nie odczytano logów runu `47559169600`. Nie podano tracebacku, którego nikt nie widział — przyczyny mają lokalizację i oczekiwany wyjątek, nie cytat z logu.

**Pokrycie odczytu: 45/45 plików testowych.**

---

## 3. Tabela 45/45 plików testowych

Kolumna „discover" = czy `python -B -m unittest discover -s tests -v` faktycznie wykona testy z tego pliku.

| # | Plik | Format | discover | Blob SHA | Ocena |
|---|---|---|---|---|---|
| 1 | `tests/test_android_security_config.py` | unittest | TAK | `4131010f` | czyta `buildozer.spec`, `nexus_ui/attachments.py` |
| 2 | `tests/test_api_contract.py` | unittest | TAK | `e6b3b1f7` | kontrakt 3 pól `/health` — ZGODNY z kodem |
| 3 | `tests/test_attachments_pipeline.py` | unittest | TAK | `4f7e27c4` | `MAX_DOC_BYTES`, `build_user_content` |
| 4 | `tests/test_backend_app.py` | unittest | TAK | `6484461a` | **FAIL — 2× KeyError na polach `/health`** |
| 5 | `tests/test_backend_core.py` | unittest | TAK | `5b1fc653` | czysty |
| 6 | `tests/test_client_auth.py` | unittest | TAK | `64bdc9dd` | `enforce_client_auth` — zgodny |
| 7 | `tests/test_conversations.py` | unittest | TAK | `b56f1769` | `ConversationStore`, atomowy `save_json` |
| 8 | `tests/test_document_extract.py` | unittest | TAK | `1473de91` | `MAX_EXTRACT_CHARS`, guard ZIP-bomb |
| 9 | `tests/test_file_payload_android.py` | unittest | TAK | `d92176b1` | mockuje `jnius` |
| 10 | `tests/test_ghost_hand.py` | unittest | TAK | `aee90454` | 13 testów |
| 11 | `tests/test_ghost_hand_android_integration.py` | unittest | TAK | `e4172913` | `nexus_ui.ghost_session` |
| 12 | `tests/test_ghost_hand_audit51.py` | unittest | TAK | `fe609187` | **ODCZYTANY — patrz §4** |
| 13 | `tests/test_ghost_hand_audit52.py` | unittest | TAK | `7232ec36` | **ODCZYTANY — wymaga `httpx`** |
| 14 | `tests/test_ghost_hand_audit53.py` | unittest | TAK | `ab18467d` | **ODCZYTANY — wymaga `httpx` + `git`** |
| 15 | `tests/test_ghost_hand_audit54.py` | unittest | TAK | `7aea3a24` | **ODCZYTANY — wymaga `git`, `patch("subprocess.run")`** |
| 16 | `tests/test_ghost_hand_core_integration.py` | unittest | TAK | `1d3059dd` | `validate_unified_diff` |
| 17 | `tests/test_ghost_hand_full_flow.py` | unittest | TAK | `99299857` | zależny od binarki `git` |
| 18 | `tests/test_ghost_hand_isolation.py` | unittest | TAK | `891480b7` | `git init` z `check=True` |
| 19 | `tests/test_ghost_hand_persistence.py` | unittest | TAK | `f4772587` | import poprawny |
| 20 | `tests/test_ghost_hand_security.py` | unittest | TAK | `d2a7d847` | symlink escape, redakcja env |
| 21 | `tests/test_ghost_hand_sessions.py` | unittest | TAK | `08d80253` | izolacja sesji |
| 22 | `tests/test_ip_utils.py` | unittest | TAK | `6cc1d3d9` | `chain[-hops]` POTWIERDZONE |
| 23 | `tests/test_mimeutil.py` | unittest | TAK | `deaaa84b` | `sniff_mime`, `kind_from_mime` |
| 24 | `tests/test_model_catalog.py` | unittest | TAK | `feccf6e4` | **czyta `render.yaml` — ZGODNY** |
| 25 | `tests/test_multi_providers.py` | unittest | TAK | `fd951697` | allowlista hostów |
| 26 | `tests/test_nexus_core.py` | unittest | TAK | `6e20ada5` | 20 testów, twarde kontrakty |
| 27 | `tests/test_nexus_dev_api.py` | unittest | TAK | `2cdccc66` | **FAIL — 3× KeyError: 'workspace'** |
| 28 | `tests/test_nexus_dev_engine.py` | **pytest** | **NIE — 0 testów** | `db409021` | `@pytest.mark.parametrize` |
| 29 | `tests/test_nexus_dev_features.py` | **pytest** | **NIE — 0 testów** | `d630660c` | `@pytest.mark.asyncio` |
| 30 | `tests/test_nexus_dev_http_routing.py` | unittest | TAK | `cd519d98` | wymaga `httpx` — instalowany |
| 31 | `tests/test_nexus_dev_integration.py` | **pytest** | **NIE — 0 testów** | `a42002a9` | + 3 testy nieaktualne |
| 32 | `tests/test_nexus_dev_sandbox_scope.py` | unittest | TAK | `e2c069a1` | **16/16 potwierdzone lokalnie** |
| 33 | `tests/test_overhaul_core.py` | unittest | TAK | `7320578d` | **motywy ZGODNE** |
| 34 | `tests/test_patch_generator.py` | unittest | TAK | `5cebab78` | `open("nexus_ui/app.py")` — zależny od cwd |
| 35 | `tests/test_personality_harness.py` | unittest | TAK | `cd403c2f` | ładuje `scripts/live_personality_check.py` |
| 36 | `tests/test_reply_quality.py` | unittest | TAK | `b8659819` | `is_usable_reply` |
| 37 | `tests/test_runtime_fixes.py` | unittest | TAK | `bcb40640` | czyta źródła UI |
| 38 | `tests/test_secure_settings_storage.py` | unittest | TAK | `17e6e9f7` | **ZGODNY z kodem** |
| 39 | `tests/test_smart_router.py` | **pytest** | **NIE — 0 testów** | `c80dd090` | `now=0.0` |
| 40 | `tests/test_sqlite_lifecycle.py` | unittest | TAK | `1684d06c` | **patchuje `sqlite3.connect` globalnie** |
| 41 | `tests/test_startup_import_contracts.py` | unittest | TAK | `d80ae28e` | czyta `main.py` |
| 42 | `tests/test_ui_themes_guard.py` | unittest | TAK | `9749dc83` | wymaga `__version__ = "1.0.9"` |
| 43 | `tests/test_vision_payload.py` | unittest | TAK | `d968da61` | mockuje `urlopen` |
| 44 | `tests/test_visual_redesign.py` | unittest | TAK | `beff39c6` | **motywy ZGODNE**, literały KV NIEUSTALONE |
| 45 | `tests/test_windows_scripts.py` | unittest | TAK | `dbec28cf` | czyta `scripts/windows/*` |

**Podsumowanie:** 41 plików `unittest`, 4 pliki **pytest-only** (`#28, #29, #31, #39`). Z tych czterech `unittest discover` wykonuje **zero testów**, bez żadnego sygnału błędu.

---

## 4. DOMKNIĘCIE LUKI — cztery pliki audit51–54 (odczytane w finalizacji)

Wszystkie cztery są `unittest` i **`discover` je wykonuje**. Wszystkie importują `fastapi.testclient` lub uruchamiają `git` — kolejne zależności środowiskowe.

### `tests/test_ghost_hand_audit51.py` — blob `fe6091878901cdae03efa96fe60b8f110dfed35b`

5 testów. Importy: `hashlib`, `sqlite3`, `tempfile`, `unittest`, `nexus_ghost.sessions`, `store`, `controller`. **Żadna zależność zewnętrzna.**

* `test_raw_token_not_in_database` — otwiera bazę **bezpośrednim `sqlite3.connect`** i czyta `SELECT token_hash FROM issued_sessions`. Asertuje `len(row[0]) == 64` (SHA-256 hex) i że surowy token nie występuje w bazie. **Test bezpieczeństwa — zdrowy i zgodny z architekturą.**
* `test_rate_limit` — 10 wywołań dla `client_ip="1.2.3.4"`, 11. oczekuje `RuntimeError`, potem inny IP działa. **Zgodny z `SessionManager`.**
* `test_revoke` — `validate` → `revoke` → `validate` zwraca `None`. Zgodny.
* `test_preflight_cannot_publish_without_patch_this_operation` — oczekuje `result["error"]` zawierającego `"kontroli składni"`. **Zależny od brzmienia komunikatu w `controller.publish_worktree`.** Status: NIEUSTALONE (nie odczytano `controller.py`).
* `test_preflight_is_not_a_full_test_pass` — **NIE TESTOJE KODU.** Asertuje dwie zmienne lokalne (`preflight_passed = True`, `full_ci_passed = False`). Test tautologiczny, zawsze przechodzi. **POTWIERDZONE: nie wykrywa regresji.**

### `tests/test_ghost_hand_audit52.py` — blob `7232ec3621afd21da2444d4b04ca355081c6b02c`

5 testów. Importuje **`from fastapi.testclient import TestClient`** — **wymaga `httpx`**. Instalowany w CI, więc import przejdzie.

* `setUp` ustawia `os.environ["NEXUS_CLIENT_TOKEN"] = "T" * 48` i `NEXUS_GHOST_DB_PATH`, `tearDown` przywraca. **Prawidłowe sprzątanie, ale modyfikuje globalne środowisko procesu.**
* `test_rate_limit_via_http_endpoint` — 10× `POST /ghost/session` oczekuje 200, 11. oczekuje **429**. **Zależy od stanu singletona `get_session_manager` — kolejność testów ma znaczenie.** POTWIERDZONE.
* `test_rate_limit_per_ip` — używa `X-Forwarded-For` i akceptuje `(200, 429)`. **Asercja tolerancyjna — nie wykrywa regresji per-IP.** POTWIERDZONE.
* `test_operation_persists_across_restart` — zgodny, sprawdza trwałość `current_operation_id`, `worktree_branch`, `base_commit`.
* `test_missing_worktree_returns_controlled_error` — oczekuje `status == "failed"` i `"missing" in error`. NIEUSTALONE (brzmienie komunikatu w `controller.py`).
* `test_worktree_preflight_does_not_execute_tests` — oczekuje `status == "preflight_passed"`. Zgodne z `controller.run_tests_in_worktree`.

### `tests/test_ghost_hand_audit53.py` — blob `ab18467db459c657bc2c726ee3bb7e55a1fb9ad6`

4 testy. Importuje `TestClient` (**httpx**) i **wywołuje `git init` z `check=True`** w trzech testach.

* `test_rate_limit_distinct_ips` — nagłówek `host: a.example` **nie zmienia `client.host` w TestClient**, więc test mierzy w praktyce ten sam IP. Sam komentarz w kodzie to przyznaje („TestClient does not easily simulate different remote addresses"). **Test nie sprawdza tego, co deklaruje.** POTWIERDZONE.
* `test_real_worktree_resume`, `test_rollback_clears_active_operation`, `test_real_patch_then_fixed` — tworzą prawdziwe repo git (`git init`, `git commit` z `check=True`). **Brak binarki `git` = FAIL, nie skip.** W CI `ubuntu-latest` git jest, więc przejdą. POTWIERDZONE jako zależność środowiskowa.

### `tests/test_ghost_hand_audit54.py` — blob `7aea3a24f07f239fa3d215f2e57357188f0b56bb`

3 testy. Importuje `patch`, `MagicMock`, `GhostHandError`.

* `setUp` ustawia `NEXUS_GHOST_DB_PATH` i **zeruje singleton: `sm._session_manager = None`** — modyfikacja globalnego stanu modułu. **Ryzyko kolejności testów.** POTWIERDZONE.
* `test_rate_limit_distinct_client_addresses` — 10 dla `10.0.0.1`, 11. `RuntimeError`, inny IP działa. Zgodny.
* `test_create_worktree_handles_oserror` — patchuje **`subprocess.run` globalnie** (nie `nexus_ghost.controller.subprocess.run`) i w `selective_run` woła `original_run`. **Patch globalny może przechwycić wywołania z innych modułów.** POTWIERDZONE. Oczekuje `GhostHandError` z `"simulated worktree os error"` w treści i `history` z akcją `"worktree_failed"`.
* `test_apply_patch_handles_oserror` — patchuje `subprocess.run` globalnie, rozróżnia `--check` od właściwego apply. Oczekuje `False` i akcji `"patch_failed"`.

**Wniosek z §4:** cztery pliki audit51–54 **nie zawierają nowej przyczyny awarii kroku 7** — żaden nie asertuje pól `workspace` ani kontraktu `/health`. Wnoszą jednak pięć nowych problemów testowych (patrz §7, S8–S13).

---

## 5. Potwierdzone przyczyny awarii kroku 7

### P1 — `KeyError: 'workspace'` w `tests/test_nexus_dev_api.py`

**Status: POTWIERDZONE**
Blob testu: `2cdccc6616359397bece140b250443fd0bab8fbc`
Blob `nexus_dev/manager.py`: `80132515ee1a5f6d18635d2632d7a6b3b0c7b6d0`

Klasa `DevEngineApprovalFlowTests` jest `unittest.TestCase`, więc `discover` **ją wykonuje**. Trzy metody:

| Metoda | Kod | Oczekiwany wyjątek |
|---|---|---|
| `test_full_cycle_approve_test_rollback` | `work = Path(applied["workspace"])` | `KeyError: 'workspace'` |
| `test_rollback_without_token_changes_nothing` | `work = Path(applied["workspace"])` | `KeyError: 'workspace'` |
| `test_rollback_restores_existing_file` | `work = applied["workspace"]` | `KeyError: 'workspace'` |

`DevEngine.approve()` zwraca:

```python
result = {
    "change_id": change_id,
    "applied": True,
    "workspace_id": _workspace_id(work.root),
    "files_written": applied_paths,
    "kind": (payload.get("kind") or "repair"),
}
```

Klucz `workspace` usunięto **celowo** (redakcja ścieżki absolutnej). Przywrócenie go byłoby regresją bezpieczeństwa.

### P2 — `KeyError: 'engine'` / `'core_ready'` w `tests/test_backend_app.py`

**Status: POTWIERDZONE**
Blob testu: `6484461a354fb0f2c37653c92c29d8789fc42aff`
Blob `backend/app.py`: `4375c085f9d7171a95035abb7adb2e9b238878f7`

| Metoda | Oczekuje | Wyjątek |
|---|---|---|
| `test_health_keeps_legacy_fields_and_adds_core_readiness` | `payload["engine"]`, `["core_ready"]`, `["providers_configured"]`, `["provider_count"]` | `KeyError: 'engine'` |
| `test_health_reports_not_ready_when_core_cannot_start` | `payload["core_ready"]`, `["providers_configured"]`, `["provider_count"]` | `KeyError: 'core_ready'` |

`backend/app.py` zwraca dokładnie trzy pola (`status`, `service`, `api_version`). `/health` jest **poza** `_PROTECTED_EXACT_PATHS` i **poza** prefiksem `/dev/`.

**Sprzeczność wewnętrzna:** `tests/test_api_contract.py` (`e6b3b1f7`) asertuje **dokładnie** trzy pola w `test_health_returns_exactly_minimal_fields`. **Oba pliki nie mogą przejść jednocześnie.**

### P3 — `tests/test_nexus_dev_integration.py` (pytest-only)

**Status: POTWIERDZONE**, ale **nie jest przyczyną kroku 7** — plik jest pytest-only.
Blob: `a42002a929aabcd9a4e87e30ea30ef093d4ccc3f`

```python
# klucz nie istnieje
applied = Path(result["workspace"]) / "backend" / "app.py"
# rollback bez tokenu, oczekuje sukcesu
rolled = engine.rollback(change_id)
assert rolled["rolled_back"] is True
```

`rollback()` bez tokenu zwraca `rolled_back: False` z komunikatem o braku uprawnienia. **Nie wolno osłabiać autoryzacji.**

### Mechanizm awarii kroku 7

1. `discover` importuje 45 modułów `test_*.py`.
2. Wykonuje klasy `TestCase` — w tym `DevEngineApprovalFlowTests` (P1) i `BackendAppTests` (P2).
3. P1 i P2 rzucają `KeyError` → `FAIL` → `discover` zwraca kod ≠ 0.
4. Krok 7 kończy się niezerowym kodem → job FAILURE.
5. Krok 8 nie wykonuje się.

**Czego nie potwierdzam:** że to dokładnie te dwa testy — do tego potrzebne logi. P1 i P2 są jedynymi znalezionymi testami, które **muszą** failować na tym HEAD.

---

## 6. Testy niewykonywane przez workflow

Cztery pliki pytest-only. `unittest discover` importuje je, **nie znajduje klasy `TestCase` i nie zgłasza błędu** — wykonuje zero testów.

| Plik | Zawartość | Dlaczego discover nic nie robi |
|---|---|---|
| `tests/test_nexus_dev_engine.py` | ~20 funkcji `def test_*` | `@pytest.mark.parametrize`, brak `TestCase` |
| `tests/test_nexus_dev_features.py` | ~9 funkcji `async def test_*` | `@pytest.mark.asyncio` |
| `tests/test_nexus_dev_integration.py` | ~14 funkcji + `@pytest.fixture()` | `import pytest`, brak `TestCase` |
| `tests/test_smart_router.py` | 2 klasy bez `TestCase` + 7 funkcji | `import pytest` |

**Skutek:** ~50 testów nigdy nie wykonano w CI. To wyjaśnia, dlaczego P3 nie został wykryty.

Krok 8 ma warunek `find … grep -lE '(^|[[:space:]])(def test_|async def test_)'`, który łapie **także metody wewnątrz `TestCase`**, więc jest praktycznie **zawsze prawdziwy** — gałąź `else` nigdy się nie wykonuje.

---

## 7. Problemy bezpieczeństwa i izolacji

| # | Problem | Lokalizacja | Status |
|---|---|---|---|
| S1 | Patchowanie `sqlite3.connect` **globalnie** — asercja „wszystkie połączenia zamknięte" może objąć połączenia otwarte poza testem | `tests/test_sqlite_lifecycle.py` | POTWIERDZONE |
| S2 | `git init` z `check=True` w `setUp` — brak `git` = FAIL całej klasy, nie skip | `test_ghost_hand_isolation.py`, `full_flow.py`, `audit53.py`, `audit54.py` | POTWIERDZONE |
| S3 | `open("nexus_ui/app.py")` bez `ROOT` — zależny od cwd | `tests/test_patch_generator.py` | POTWIERDZONE |
| S4 | `assertTrue(path.is_file())` zamiast `skipTest` | `tests/test_windows_scripts.py` | POTWIERDZONE |
| S5 | Brak rzeczywistego runnera izolacji — `executes_isolated` to samodeklaracja | `nexus_dev/test_engine.py` | POTWIERDZONE |
| S6 | Dodanie callbacku do `kv_layout.py` bez metody w UI → FAIL | `tests/test_visual_redesign.py` | POTWIERDZONE |
| S7 | Wymaga literalnie `__version__ = "1.0.9"` | `tests/test_ui_themes_guard.py` | POTWIERDZONE |
| S8 | **Patchowanie `subprocess.run` globalnie (nie przez moduł)** — może przechwycić wywołania z innych modułów | `tests/test_ghost_hand_audit54.py` (2×) | **POTWIERDZONE (NOWE)** |
| S9 | **Zerowanie singletona `sm._session_manager = None`** w `setUp` — globalny stan modułu | `tests/test_ghost_hand_audit54.py` | **POTWIERDZONE (NOWE)** |
| S10 | **Modyfikacja `os.environ` w `setUp`/`tearDown`** — przy równoległym uruchamianiu kolizje | `audit52`, `audit53`, `audit54` | **POTWIERDZONE (NOWE)** |
| S11 | **Test tautologiczny** — asertuje zmienne lokalne zamiast zachowania kodu | `tests/test_ghost_hand_audit51.py`, `test_preflight_is_not_a_full_test_pass` | **POTWIERDZONE (NOWE)** |
| S12 | **Asercja tolerancyjna `assertIn(r.status_code, (200, 429))`** — nie wykrywa regresji | `tests/test_ghost_hand_audit52.py` | **POTWIERDZONE (NOWE)** |
| S13 | **Zależność od stanu singletona `get_session_manager`** — kolejność testów wpływa na wynik | `audit52`, `audit54` | **POTWIERDZONE (NOWE)** |

---

## 8. Weryfikacja kodu produkcyjnego (finalizacja)

### `render.yaml` — blob `c5959eb7ed132cdad021926fdf232ae38fd4b766`

`NEXUS_FREE_MODELS` zawiera **4 wpisy**, wszystkie `free_tier_only: true`, wszystkie `base_url: https://openrouter.ai/api/v1`, wszystkie `supports_vision: true`. Brak `GROQ_API_KEY`, brak `api.openai.com`, brak `generativelanguage.googleapis.com`, brak `api.x.ai`.

**Weryfikacja `test_model_catalog.py`:**

| Asercja testu | Wynik |
|---|---|
| `len(providers) == 4` | ZGODNE |
| `all(item["free_tier_only"])` | ZGODNE |
| `len(openrouter) == 4` | ZGODNE |
| `all(supports_vision)` | ZGODNE |
| modele `openrouter/free`, `gemma-4-26b`, `gemma-4-31b`, `nemotron-3.5-super-vl` | ZGODNE |
| `assertNotIn("      - key: GROQ_API_KEY", lines)` | ZGODNE |

**Uwaga bezpieczeństwa:** `render.yaml` deklaruje `branch: feature/nexus-models-ghost-hand` — **nie** `astra/client-b-integration`. Produkcyjny deploy Render śledzi inną gałąź niż ta, na której pracujemy. **Do decyzji użytkownika, nie zmieniane.**

### `nexus_ui/storage.py` — blob `07ad4cc87c4d2d5a46cc78a48e8432668b312cbe`

* `encrypt_secret` i `decrypt_secret` **są importowane z `nexus_ui.secure_store`** — `patch("nexus_ui.storage.encrypt_secret")` trafia we właściwą nazwę. **POTWIERDZONE: `test_secure_settings_storage.py` zgodny z kodem.**
* `load_json` przy `_is_settings_file` i obecności obu pól **woła `_decode_settings_secrets`** → migracja legacy plaintext i ponowny zapis. Zgodne z `test_legacy_plaintext_settings_are_migrated`.
* `_decode_settings_secrets` przy `SecureStoreUnavailable` ustawia pole na `""` i próbuje zapisać; przy niepowodzeniu zapisuje **bez** `*_encrypted`. Zgodne z `test_migration_failure_removes_plaintext_from_disk`.
* `_write_json_atomic` używa `uuid4().hex` + `.tmp` i `os.replace`, w `finally` usuwa plik tymczasowy. Zgodne z `test_conversations.py::test_json_persistence_leaves_valid_file_and_cleans_temp_file`.
* `is_valid_backend_url` odrzuca `http`, `user:pass@`, `query`, `fragment`, port ≠ `None`/443. Zgodne z `test_overhaul_core.py::test_https_only`.

### `nexus_ui/secure_store.py` — blob `fb1f29a86078d5ff725e1c131bcf4d9fced599cc`

* `SecureStoreUnavailable(RuntimeError)` — istnieje. ✅
* `_PREFIX = "keystore:v1:"`. `decrypt_secret` **odrzuca wartość bez prefiksu**. **Do planu patcha:** `test_load_decrypts_settings_secrets` patchuje `decrypt_secret`, więc prawdziwa funkcja nie jest wołana — gdyby patch usunięto, test failowałby **poprawnie**, bo `"cipher-client"` nie ma prefiksu.
* Brak fallbacku do plaintextu — `raise` w obu ścieżkach. Zgodne z deklaracją w docstringu.

### `nexus_ui/themes.py` — blob `b3697af830b61555dcd4b805839394334a9d7405`

| Asercja testu | Wynik |
|---|---|
| `len(THEMES) == 5`, `set(THEME_ORDER) == set(THEMES)` | ZGODNE |
| `normalize_theme(None)` → `"mint"`, `normalize_theme("nope")` → `"mint"` | ZGODNE |
| `normalize_theme("bloodline")` → `"ember"` | ZGODNE |
| `label_to_key("INDIGO CORE")` → `"mint"`, `("DEEP SPACE")` → `"phantom"` | ZGODNE |
| `accent` mint `(0.285, 0.185, 0.690, 1.0)`, b > g, b > r, b > 0.6 | ZGODNE (0.690 > 0.185 / 0.285 / 0.6) |
| literalne `'"accent":(0.285,0.185,0.690,1.0)'` w pliku | ZGODNE (bez spacji) |
| `"INDIGO CORE"` obecne w `themes.py` | ZGODNE |

**WNIOSEK:** `test_overhaul_core.py` i `test_visual_redesign.py` w zakresie motywów są **ZGODNE z kodem**.

### `nexus_core/engine.py` — NIE ODCZYTANY

Wszystkie kontrakty `NexusCore` (`test_nexus_core.py`, `test_multi_providers.py`, `test_smart_router.py`, `test_vision_payload.py`) pozostają **NIEUSTALONE**.

### `nexus_ui/kv_layout.py`, `nexus_ui/app.py` — NIE ODCZYTANE

Asercje twardych literałów KV i callbacków (`test_visual_redesign.py`) pozostają **NIEUSTALONE**.

---

## 9. Weryfikacja planu patcha

### 9.1. Czy `engine._applied[change_id]["workspace"].root` jest bezpieczne?

**Status: POTWIERDZONE — bezpieczne, z zastrzeżeniem.**

Z `nexus_dev/manager.py` (blob `80132515`):

```python
self._applied: dict[str, dict[str, Any]] = {}
...
self._applied[change_id] = {"workspace": work, "result": result}
```

* Klucz `"workspace"` **istnieje** w `_applied` i zawiera **obiekt `ControlledWorkspace`**.
* `.root` to atrybut tego obiektu — **istnieje**.
* Po restarcie `_restore_applied_from_store()` odtwarza wpis **z `workspace=None`**, jeśli katalog zniknął. **Dlatego test musi sprawdzić `is not None` przed użyciem `.root`.**

**Poprawna forma w testach:**

```python
entry = engine._applied["flow1"]["workspace"]
self.assertIsNotNone(entry)
work = entry.root
```

Bez asercji `is not None` test może rzucić `AttributeError: 'NoneType' object has no attribute 'root'` zamiast czytelnego komunikatu.

**Uwaga:** odczyt `_applied` to dostęp do stanu wewnętrznego — akceptowalny w teście jednostkowym silnika, **nie** w kodzie produkcyjnym ani w API.

### 9.2. Czy testy `/health` można poprawić bez naruszania publicznego kontraktu?

**Status: POTWIERDZONE — tak.**

Poprawka **nie wymaga** zmiany `backend/app.py`. Polega wyłącznie na **usunięciu dwóch sprzecznych testów** z `tests/test_backend_app.py` i **przeniesieniu ich pod `/dev/status`**.

`backend/dev_api.py::dev_status` zwraca `engine.status()` wzbogacone o `auth_enforced`. `engine.status()` zwraca `model_available`, `modules`, `pending_approvals`, `branch`, `head` — czyli **dane, których dotyczyły usunięte testy**. Test pod `/dev/status` jest właściwym miejscem na sprawdzenie gotowości silnika.

**Zakazane:** dodawanie `core_ready`, `provider_count`, `engine` z powrotem do `health()`.

### 9.3. Czy rollback w testach używa prawidłowego tokenu?

**Status: POTWIERDZONE — wymaga poprawki w jednym miejscu.**

| Plik | Obecnie | Poprawka |
|---|---|---|
| `tests/test_nexus_dev_api.py` | `engine.rollback("flow1", token)` ✅ | już poprawne |
| `tests/test_nexus_dev_integration.py` | `engine.rollback(change_id)` ❌ | `engine.rollback(change_id, token)` |

W `test_nexus_dev_api.py` token **jest** przekazywany — w `test_full_cycle_approve_test_rollback` i `test_rollback_without_token_changes_nothing` (ten drugi celowo używa złego tokenu i asertuje `False`). **Zgodne z autoryzacją.** ✅

### 9.4. Czy proponowany workflow nie uruchamia tych samych testów kilka razy?

**Status: POTWIERDZONE — pierwotny szkic uruchamiał je DWUKROTNIE.**

Krok `pytest -q tests` uruchamia **całe drzewo**, w tym cztery pliki wypisane jawnie w kroku poprzednim. To duplikacja.

**Poprawiona kolejność — bez duplikacji:**

1. **`unittest discover -s tests -v`** — wykonuje 41 plików unittestowych **raz**.
2. **`pytest`** — wykonuje **tylko cztery** pliki pytest-only.

Zbiory są rozłączne — **żaden test nie biegnie dwa razy**.

```yaml
- name: Run complete unittest suite
  id: unittest_all
  continue-on-error: true
  run: python -B -m unittest discover -s tests -v

- name: Run pytest-only suites
  id: pytest_only
  continue-on-error: true
  run: |
    python -m pytest -q \
      tests/test_nexus_dev_engine.py \
      tests/test_nexus_dev_features.py \
      tests/test_nexus_dev_integration.py \
      tests/test_smart_router.py

- name: Report combined result
  if: always()
  run: |
    echo "unittest: ${{ steps.unittest_all.outcome }}"
    echo "pytest:   ${{ steps.pytest_only.outcome }}"
    test "${{ steps.unittest_all.outcome }}" = "success"
    test "${{ steps.pytest_only.outcome }}" = "success"
```

### 9.5. Czy końcowy status CI będzie FAILED przy błędzie dowolnego zestawu?

**Status: POTWIERDZONE — tak.**

* `continue-on-error: true` na obu krokach sprawia, że **żaden nie przerywa joba**.
* Krok `Report combined result` ma `if: always()`, więc wykonuje się **zawsze**.
* Dwa `test "${{ steps.X.outcome }}" = "success"` wymuszają **niezerowy kod wyjścia**, jeśli którykolwiek zestaw zawiódł.
* **Wynik: job FAILURE, a oba zestawy i tak zaraportowały wyniki osobno.** Spełnia wymaganie „awaria jednego zestawu nie ukrywała wyników drugiego".

### 9.6. Poprawka do kroku 1 patcha — trzy miejsca, nie dwa

`test_rollback_restores_existing_file` używa `work = applied["workspace"]` **bez `Path()`** — poprawka musi objąć wszystkie trzy miejsca.

---

## 10. Korekty moich wcześniejszych ocen

1. **`test_ghost_hand_audit51–54` — NIEUSTALONE → ODCZYTANE.** Żaden nie przyczynia się do awarii kroku 7. Wnoszą 5 nowych problemów (S8–S13).
2. **`test_overhaul_core.py` i `test_visual_redesign.py` (motywy) — NIEUSTALONE → POTWIERDZONE (zgodne).** `themes.py` spełnia wszystkie asercje.
3. **`test_secure_settings_storage.py` — NIEUSTALONE → POTWIERDZONE (zgodne).** `storage.py` importuje `encrypt_secret`/`decrypt_secret` wprost.
4. **`test_model_catalog.py` — NIEUSTALONE → POTWIERDZONE (zgodne).** `render.yaml` spełnia wszystkie asercje.
5. **Plan patcha: krok 1 dotyczy TRZECH miejsc, nie dwóch.**

---

## 11. Plan jednego zbiorczego patcha (wersja finalna)

**Zasady:** żadna zmiana nie przywraca `workspace` do API, nie przywraca pól diagnostycznych do `/health`, nie osłabia autoryzacji rollbacku, nie usuwa testów bez zastąpienia ich testem pilnującym właściwego kontraktu.

### Plik 1: `tests/test_nexus_dev_api.py`

Trzy miejsca:

```python
# PRZED (KeyError)
work = Path(applied["workspace"])

# PO
entry = engine._applied["flow1"]["workspace"]
self.assertIsNotNone(entry)
work = entry.root
```

**Nowy test regresyjny:** `test_approve_result_does_not_expose_workspace_path` — asertuje `"workspace" not in applied` oraz `"workspace_id" in applied`.

### Plik 2: `tests/test_backend_app.py`

Usunąć `test_health_keeps_legacy_fields_and_adds_core_readiness` i `test_health_reports_not_ready_when_core_cannot_start`.

Dodać w zamian:

```python
def test_health_never_exposes_core_readiness(self):
    fake = FakeNexusCore(provider_count=2)
    with patch("backend.app.get_nexus_core", return_value=fake):
        payload = health()
    self.assertEqual(set(payload.keys()), {"status", "service", "api_version"})
    for forbidden in ("core_ready", "provider_count", "engine", "providers_configured"):
        self.assertNotIn(forbidden, payload)
```

Sprawdzenie gotowości rdzenia przenieść pod `/dev/status`.

### Plik 3: `tests/test_nexus_dev_integration.py`

```python
# PRZED
applied = Path(result["workspace"]) / "backend" / "app.py"
rolled = engine.rollback(change_id)

# PO
entry = engine._applied[change_id]["workspace"]
self.assertIsNotNone(entry)
applied = entry.root / "backend" / "app.py"
rolled = engine.rollback(change_id, token)
```

**Nowy test regresyjny:** `test_rollback_requires_matching_token` — rollback bez tokenu zwraca `rolled_back: False` i **nie zmienia plików**.

### Plik 4: `.github/workflows/nexus-client-b-ci.yml`

Zastąpić kroki 7–8 sekwencją z §9.4.

### Walidacja po patchu

```bash
python -B -m unittest discover -s tests -v
python -m pytest -q tests/test_nexus_dev_engine.py tests/test_nexus_dev_features.py \
  tests/test_nexus_dev_integration.py tests/test_smart_router.py
python -m pyflakes nexus_dev backend/*.py tests/test_nexus_dev_*.py
```

---

## 12. Czego NIE naprawiać

1. **Nie przywracać `workspace` w odpowiedziach API.** Klient dostaje `workspace_id`.
2. **Nie przywracać pól diagnostycznych w `/health`.** Endpoint publiczny.
3. **Nie osłabiać autoryzacji `/dev/rollback`.**
4. **Nie usuwać testów** w celu zielonego wyniku.
5. **Nie deklarować izolacji systemowej**, której nie ma.
6. **Nie zmieniać `render.yaml:branch`** bez decyzji użytkownika.

---

## 13. Blockery pozostające po finalizacji

1. **Brak rzeczywistego runnera izolacji** — `executes_isolated` to samodeklaracja.
2. **Brak dostępu do logów CI** — diagnoza z analizy statycznej.
3. **`nexus_core/engine.py`, `nexus_ui/kv_layout.py`, `nexus_ui/app.py` nieodczytane** — kontrakty `NexusCore` i literały KV pozostają NIEUSTALONE.
4. **Brak stanów transakcji** `applying`/`applied`/`rolling_back` w `nexus_dev/manager.py`.
5. **`render.yaml` śledzi `feature/nexus-models-ghost-hand`** — do decyzji.
6. **Pięć nowych problemów testowych (S8–S13)** — nie blokują CI, ale obniżają wiarygodność zestawu.

---

## 14. Uczciwa ocena gotowości

**Status: CZĘŚCIOWO GOTOWY.**

**Dlaczego nie „GOTOWY":**
* CI jest czerwone na tym HEAD, poprawka nie została jeszcze zastosowana ani zweryfikowana.
* Cztery pliki pytest-only nigdy nie były wykonane — ~50 testów bez pokrycia.
* Brak rzeczywistego runnera izolacji.

**Dlaczego nie „NIEGOTOWY":**
* Przyczyny awarii **zidentyfikowane i potwierdzone z kodu** (P1, P2), z lokalizacją i oczekiwanym wyjątkiem.
* Warstwa sandboxa: **16/16 lokalnie**.
* Poprawka `X-Forwarded-For` (`chain[-hops]`) **obecna w kodzie**.
* `storage.py`, `secure_store.py`, `themes.py`, `render.yaml` **zweryfikowane jako zgodne** z testami.
* Brak potwierdzonych luk w autoryzacji.

---

## 15. Zasady przestrzegane w tym audycie

* Gałąź: wyłącznie `astra/client-b-integration`
* `main`: **nietknięty**
* Brak merge, force-push, deploy, APK
* Brak zmiany widoczności repozytorium
* Brak placeholderów, markerów, plików próbnych
* Brak deklaracji o uruchomieniu testów, których nie uruchomiono
* Brak cytowania logów, których nie odczytano
* **45/45 plików testowych odczytanych**
