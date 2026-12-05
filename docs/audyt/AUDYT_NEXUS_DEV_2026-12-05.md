# AUDYT NEXUS DEV — raport dla niezależnej weryfikacji

**Repozytorium:** `maxims330/nexus-ai`
**Gałąź:** `astra/client-b-integration`
**HEAD w chwili audytu:** `b4cb7072c8a36e698e354253195d01e6e4cb53b1`
**Data:** 2026-12-05
**Tryb pracy:** wyłącznie READ-ONLY — nie zapisano ani nie zmieniono żadnego pliku kodu, nie utworzono commita w ramach audytu

---

## 0. Jak zweryfikować ten audyt niezależnie

Każdy odczytany plik ma podany blob SHA z drzewa GitHuba na ww. HEAD. Możesz potwierdzić dowolne twierdzenie komendą:

```bash
git fetch origin astra/client-b-integration
git show <BLOB_SHA>   # albo: git cat-file -p <BLOB_SHA>
```

albo przez GitHub API:

```
https://api.github.com/repos/maxims330/nexus-ai/contents/<SCIEZKA>?ref=b4cb7072c8a36e698e354253195d01e6e4cb53b1
```

---

## 1. Fakt weryfikacyjny od użytkownika — punkt wyjścia

Niezależna weryfikacja GitHuba wykazała (dane przekazane przez użytkownika):

* HEAD: `b4cb7072c8a36e698e354253195d01e6e4cb53b1`
* Run `47559169600` należy do workflow **NEXUS Client B full validation**
* Plik workflow: `.github/workflows/nexus-client-b-ci.yml`
* Zawiódł krok 7: **Run complete unittest suite**
* Krok 8 (pytest) został pominięty
* Pełne drzewo zawiera **45 plików `tests/test_*.py`**
* `.github/workflows/nexus-dev-ci.yml` **NIE ISTNIEJE** na tym HEAD

**Uwaga własna (korekta błędu):** wcześniej raportowałem, że istnieją dwa workflow na tym samym triggerze, w tym `nexus-dev-ci.yml`. To było **nieprawidłowe** — plik nie istnieje na tym HEAD. Wycofuję ten wniosek.

---

## 2. Ograniczenia narzędziowe — czego NIE udało się sprawdzić

Konektor GitHub dostępny w tej sesji **nie wystawia żadnego narzędzia do odczytu workflow runs, zadań ani logów CI**. Przeszukano katalog dwukrotnie — dostępne są wyłącznie operacje na plikach, gałęziach, commitach, issues, PR-ach, tagach, release'ach i collaboratorach.

**Konsekwencja:** nie odczytano logów runu `47559169600` i **nie podano tracebacku**, którego nikt nie widział. Poniższe przyczyny podane są z lokalizacją i oczekiwanym wyjątkiem, nie z cytatem z logu.

Nie odczytano również treści czterech plików: `tests/test_ghost_hand_audit51.py`, `audit52.py`, `audit53.py`, `audit54.py` — znane są tylko ich rozmiary. To **jedyna luka w pokryciu 45/45**.

---

## 3. Tabela 45/45 plików testowych

Legenda kolumny „discover": czy `python -B -m unittest discover -s tests -v` faktycznie wykona testy z tego pliku.

| # | Plik | Format | discover | Ocena |
|---|---|---|---|---|
| 1 | `tests/test_android_security_config.py` | unittest | TAK | czyta `buildozer.spec` i `nexus_ui/attachments.py` |
| 2 | `tests/test_api_contract.py` | unittest | TAK | kontrakt 3 pól `/health` — **zgodny z produkcyjnym kodem** |
| 3 | `tests/test_attachments_pipeline.py` | unittest | TAK | wymaga `MAX_DOC_BYTES`, `build_user_content`, `sanitize_attachments` |
| 4 | `tests/test_backend_app.py` | unittest | TAK | **FAIL — 2× KeyError na polach `/health`** |
| 5 | `tests/test_backend_core.py` | unittest | TAK | czysty, zależy tylko od `backend.core` |
| 6 | `tests/test_client_auth.py` | unittest | TAK | `enforce_client_auth` — zgodny |
| 7 | `tests/test_conversations.py` | unittest | TAK | `ConversationStore`, atomowy `save_json` |
| 8 | `tests/test_document_extract.py` | unittest | TAK | `MAX_EXTRACT_CHARS`, guard ZIP-bomb |
| 9 | `tests/test_file_payload_android.py` | unittest | TAK | mockuje `jnius`, wymaga `MAX_IMAGE_BYTES` |
| 10 | `tests/test_ghost_hand.py` | unittest | TAK | 13 testów, `_check_base_branch`, allowlista gałęzi |
| 11 | `tests/test_ghost_hand_android_integration.py` | unittest | TAK | `nexus_ui.ghost_session`, retry bez pętli |
| 12 | `tests/test_ghost_hand_audit51.py` | unittest | TAK | **NIEODCZYTANY** (2655 B) |
| 13 | `tests/test_ghost_hand_audit52.py` | unittest | TAK | **NIEODCZYTANY** (4531 B) |
| 14 | `tests/test_ghost_hand_audit53.py` | unittest | TAK | **NIEODCZYTANY** (6440 B) |
| 15 | `tests/test_ghost_hand_audit54.py` | unittest | TAK | **NIEODCZYTANY** (4233 B) |
| 16 | `tests/test_ghost_hand_core_integration.py` | unittest | TAK | `generate_patch_for_plan`, `validate_unified_diff` |
| 17 | `tests/test_ghost_hand_full_flow.py` | unittest | TAK | **zależny od binarki `git`** |
| 18 | `tests/test_ghost_hand_isolation.py` | unittest | TAK | **`git init` z `check=True` → brak git = FAIL, nie skip** |
| 19 | `tests/test_ghost_hand_persistence.py` | unittest | TAK | import `nexus_ghost.chat_integration` — poprawny |
| 20 | `tests/test_ghost_hand_security.py` | unittest | TAK | symlink escape, redakcja env |
| 21 | `tests/test_ghost_hand_sessions.py` | unittest | TAK | izolacja sesji, jednorazowe potwierdzenie |
| 22 | `tests/test_ip_utils.py` | unittest | TAK | **`chain[-hops]` POTWIERDZONE w kodzie** |
| 23 | `tests/test_mimeutil.py` | unittest | TAK | `sniff_mime`, `kind_from_mime` |
| 24 | `tests/test_model_catalog.py` | unittest | TAK | **czyta `render.yaml`** |
| 25 | `tests/test_multi_providers.py` | unittest | TAK | allowlista hostów, `from_env` |
| 26 | `tests/test_nexus_core.py` | unittest | TAK | 20 testów, twarde kontrakty `NexusCore` |
| 27 | `tests/test_nexus_dev_api.py` | unittest | TAK | **FAIL — 3× KeyError: 'workspace'** |
| 28 | `tests/test_nexus_dev_engine.py` | **pytest** | **NIE — 0 testów** | `@pytest.mark.parametrize`, brak `TestCase` |
| 29 | `tests/test_nexus_dev_features.py` | **pytest** | **NIE — 0 testów** | `@pytest.mark.asyncio`, brak `TestCase` |
| 30 | `tests/test_nexus_dev_http_routing.py` | unittest | TAK | wymaga `httpx` (TestClient) — instalowany w CI |
| 31 | `tests/test_nexus_dev_integration.py` | **pytest** | **NIE — 0 testów** | + 3 testy nieaktualne wobec nowego kontraktu |
| 32 | `tests/test_nexus_dev_sandbox_scope.py` | unittest | TAK | **16/16 potwierdzone lokalnie** |
| 33 | `tests/test_overhaul_core.py` | unittest | TAK | czyta `nexus_ui/*.py` + `main.py` |
| 34 | `tests/test_patch_generator.py` | unittest | TAK | **`open("nexus_ui/app.py")` — zależny od cwd** |
| 35 | `tests/test_personality_harness.py` | unittest | TAK | ładuje `scripts/live_personality_check.py` |
| 36 | `tests/test_reply_quality.py` | unittest | TAK | `is_usable_reply`, `normalize_reply` |
| 37 | `tests/test_runtime_fixes.py` | unittest | TAK | czyta źródła UI tekstowo |
| 38 | `tests/test_secure_settings_storage.py` | unittest | TAK | patchuje `encrypt_secret`/`decrypt_secret` |
| 39 | `tests/test_smart_router.py` | **pytest** | **NIE — 0 testów** | zależy od `available_providers(now=0.0)` |
| 40 | `tests/test_sqlite_lifecycle.py` | unittest | TAK | **patchuje `sqlite3.connect` globalnie** |
| 41 | `tests/test_startup_import_contracts.py` | unittest | TAK | czyta `main.py`, `nexus_ui/*` |
| 42 | `tests/test_ui_themes_guard.py` | unittest | TAK | **wymaga `__version__ = "1.0.9"`** |
| 43 | `tests/test_vision_payload.py` | unittest | TAK | mockuje `urllib.request.urlopen` |
| 44 | `tests/test_visual_redesign.py` | unittest | TAK | liczne twarde literały UI i SVG |
| 45 | `tests/test_windows_scripts.py` | unittest | TAK | czyta `scripts/windows/*` — katalog istnieje |

**Podsumowanie:** 41 plików `unittest`, 4 pliki **pytest-only** (`#28, #29, #31, #39`) — z tych czterech `unittest discover` wykonuje **zero testów**, bez żadnego sygnału błędu.

---

## 4. Potwierdzone przyczyny awarii kroku 7

### P1 — `KeyError: 'workspace'` w `tests/test_nexus_dev_api.py`

**Status:** POTWIERDZONE
**Blob testu:** `2cdccc6616359397bece140b250443fd0bab8fbc`
**Blob `nexus_dev/manager.py`:** `80132515ee1a5f6d18635d2632d7a6b3b0c7b6d0`

Klasa `DevEngineApprovalFlowTests` jest klasą `unittest.TestCase`, więc `discover` **faktycznie ją wykonuje**. Trzy metody czytają klucz, którego już nie ma:

| Metoda | Kod | Oczekiwany wyjątek |
|---|---|---|
| `test_full_cycle_approve_test_rollback` | `work = Path(applied["workspace"])` | `KeyError: 'workspace'` |
| `test_rollback_without_token_changes_nothing` | `work = Path(applied["workspace"])` | `KeyError: 'workspace'` |
| `test_rollback_restores_existing_file` | `work = applied["workspace"]` | `KeyError: 'workspace'` |

**Przyczyna źródłowa:** `DevEngine.approve()` zwraca teraz:

```python
result = {
    "change_id": change_id,
    "applied": True,
    "workspace_id": _workspace_id(work.root),
    "files_written": applied_paths,
    "kind": (payload.get("kind") or "repair"),
}
```

Klucz `workspace` został **usunięty celowo** — jest to redakcja absolutnej ścieżki katalogu tymczasowego. Przywrócenie go byłoby **regresją bezpieczeństwa** (wyciek struktury systemu plików przez API).

**Poprawka:** test ma czytać stan wewnętrzny silnika, nie odpowiedź API:

```python
engine = self._engine(tmp)
...
applied = engine.approve("flow1", token)
work = engine._applied["flow1"]["workspace"].root
```

---

### P2 — `KeyError: 'engine'` / `'core_ready'` w `tests/test_backend_app.py`

**Status:** POTWIERDZONE
**Blob testu:** `6484461a354fb0f2c37653c92c29d8789fc42aff`
**Blob `backend/app.py`:** `4375c085f9d7171a95035abb7adb2e9b238878f7`

Dwie metody oczekują pól, których publiczny `/health` **nie zwraca i nie będzie zwracał**:

| Metoda | Oczekuje | Oczekiwany wyjątek |
|---|---|---|
| `test_health_keeps_legacy_fields_and_adds_core_readiness` | `payload["engine"]`, `["core_ready"]`, `["providers_configured"]`, `["provider_count"]` | `KeyError: 'engine'` |
| `test_health_reports_not_ready_when_core_cannot_start` | `payload["core_ready"]`, `["providers_configured"]`, `["provider_count"]` | `KeyError: 'core_ready'` |

**Przyczyna źródłowa:** `backend/app.py` zwraca dokładnie trzy pola:

```python
@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "nexus-ai",
        "api_version": app.version,
    }
```

`/health` jest endpointem **bez autoryzacji** — nie znajduje się w `_PROTECTED_EXACT_PATHS = {"/chat", "/models", "/ghost/session"}` ani pod prefiksem `/dev/`. Ujawnianie tam liczby providerów i gotowości rdzenia to rozpoznanie systemu dla nieuwierzytelnionego klienta.

**Sprzeczność wewnętrzna zestawu testów:** `tests/test_api_contract.py` (`e6b3b1f72861b771fa1ff5c1b83f536b359431a2`) zawiera `test_health_returns_exactly_minimal_fields`, który asertuje **dokładnie** `{"status", "service", "api_version"}`. **Oba pliki nie mogą przejść jednocześnie** — wymagają przeciwstawnych kontraktów.

**Kontrakt właściwy:** trzy pola. Dane diagnostyczne (`_core_status()`, `_ghost_hand_status()`, `_dev_status()`) pozostają dostępne pod chronionym `/dev/status`.

**Poprawka:** usunąć oba testy z `test_backend_app.py` lub przepisać je na asercję trzech pól; jeśli potrzebne jest sprawdzenie gotowości rdzenia, przenieść je pod `/dev/status` (endpoint chroniony).

---

### P3 — `tests/test_nexus_dev_integration.py` nieaktualny wobec kontraktu rollbacku

**Status:** POTWIERDZONE, ale **NIE jest przyczyną obecnej awarii kroku 7** (plik jest pytest-only, `discover` go nie wykonuje)
**Blob testu:** `a42002a929aabcd9a4e87e30ea30ef093d4ccc3f`

Trzy niezgodności:

```python
# 1. linia ~47-50 — klucz nie istnieje
result = engine.approve(change_id, token)
applied = Path(result["workspace"]) / "backend" / "app.py"

# 2. linia ~62-70 — rollback bez tokenu, oczekuje sukcesu
rolled = engine.rollback(change_id)
assert rolled["rolled_back"] is True
```

`DevEngine.rollback()` ma sygnaturę `rollback(change_id, token="", *, force=False)`. Bez tokenu i bez `force=True` zwraca:

```python
{
    "rolled_back": False,
    "change_id": change_id,
    "error": "Brak uprawnienia do wycofania tej zmiany: wymagany token zatwierdzenia użyty przy jej zastosowaniu.",
}
```

**Nie wolno osłabiać autoryzacji rollbacku, żeby ten test przeszedł.** Poprawka: przekazać ten sam token, którym zmiana została zatwierdzona.

---

### Mechanizm awarii kroku 7 (bez cytatu z logu)

1. `unittest discover` importuje kolejno 45 modułów `test_*.py`.
2. Wykonuje klasy `TestCase` — w tym `DevEngineApprovalFlowTests` (P1) i `BackendAppTests` (P2).
3. P1 i P2 rzucają `KeyError` → status `FAIL` → `discover` zwraca kod wyjścia ≠ 0.
4. Krok 7 kończy się niezerowym kodem → job FAILURE.
5. Krok 8 (`Run pytest suite when pytest tests exist`) **nie wykonuje się**, bo poprzedni krok przerwał job.

**Czego nie mogę potwierdzić:** że to dokładnie te dwa, a nie inne testy — do tego potrzebne są logi. P1 i P2 są jedynymi znalezionymi testami, które **muszą** failować na tym HEAD.

---

## 5. Testy niewykonywane przez workflow

Cztery pliki pytest-only. `unittest discover` **importuje je, nie znajduje żadnej klasy `TestCase` i nie zgłasza błędu** — wykonuje z nich zero testów:

| Plik | Zawartość | Dlaczego discover nic nie robi |
|---|---|---|
| `tests/test_nexus_dev_engine.py` | ~20 funkcji `def test_*` | `@pytest.mark.parametrize`, `import pytest`, brak `TestCase` |
| `tests/test_nexus_dev_features.py` | ~9 funkcji `async def test_*` | `@pytest.mark.asyncio`, brak `TestCase` |
| `tests/test_nexus_dev_integration.py` | ~14 funkcji + `@pytest.fixture()` | `import pytest`, brak `TestCase` |
| `tests/test_smart_router.py` | 2 klasy niezależne + 7 funkcji | `import pytest`, brak dziedziczenia po `TestCase` |

**Skutek:** około **50 testów** nigdy nie zostało wykonanych w CI. To wyjaśnia, dlaczego P3 (nieaktualny rollback w `test_nexus_dev_integration.py`) nie został wykryty przez żaden wcześniejszy run.

**Dodatkowo:** krok 8 ma warunek:

```bash
if find tests -type f -name 'test_*.py' -exec grep -lE '(^|[[:space:]])(def test_|async def test_)' {} + | grep -q .; then
  python -m pytest -q tests
```

Wzorzec `grep` łapie **także metody `def test_*` wewnątrz klas `unittest`**, bo nie rozróżnia kontekstu. Warunek jest więc praktycznie **zawsze prawdziwy**, a gałąź `else` nigdy się nie wykonuje. To nie błąd sam w sobie, ale warunek nie pełni funkcji, którą sugeruje jego treść.

---

## 6. Problemy bezpieczeństwa i izolacji

| # | Problem | Lokalizacja | Status |
|---|---|---|---|
| S1 | Patchowanie `sqlite3.connect` **globalnie** przez `patch("nexus_ghost.store.sqlite3.connect", ...)` — asercja „wszystkie połączenia zamknięte" może objąć połączenia otwarte poza testem | `tests/test_sqlite_lifecycle.py` | POTWIERDZONE |
| S2 | `subprocess.run(["git", "init", ...], check=True)` w `setUp` — brak binarki `git` powoduje **FAIL wszystkich testów w klasie**, nie skip | `tests/test_ghost_hand_isolation.py`, `tests/test_ghost_hand_full_flow.py` | POTWIERDZONE |
| S3 | `open("nexus_ui/app.py")` bez `ROOT` — ścieżka zależna od cwd; poza rootem repo → `FileNotFoundError` | `tests/test_patch_generator.py`, `test_note_photo_removed` | POTWIERDZONE |
| S4 | `assertTrue(path.is_file())` zamiast `skipTest` dla skryptów PowerShell | `tests/test_windows_scripts.py`, `_read()` | POTWIERDZONE |
| S5 | Brak rzeczywistego runnera izolacji — `executes_isolated = True` jest samodeklaracją obiektu, nie dowodem izolacji OS | `nexus_dev/test_engine.py` | POTWIERDZONE (z wcześniejszego etapu) |
| S6 | `test_visual_redesign.py::test_all_kv_callbacks_exist_on_the_live_app` — dodanie callbacku do `kv_layout.py` bez metody w UI powoduje FAIL | `tests/test_visual_redesign.py` | POTWIERDZONE |
| S7 | `test_ui_themes_guard.py::test_version_bumped` wymaga literalnie `__version__ = "1.0.9"` — każda zmiana wersji UI bez aktualizacji testu to FAIL | `tests/test_ui_themes_guard.py` | POTWIERDZONE |

---

## 7. Co zostało zweryfikowane pozytywnie

| Sprawdzenie | Wynik | Jak zweryfikowano |
|---|---|---|
| Poprawka `X-Forwarded-For` (`chain[-hops]`) | **OBECNA w kodzie** | odczyt `backend/ip_utils.py`, blob `2bd108313838ee1c2fb5fd1d4f3d1719373b8a6e`, linia `candidate = _valid_ip(chain[-hops])` |
| `nexus_ghost/chat_integration.py` eksportuje `handle_ghost_hand_message_sync` | **TAK** | odczyt pliku, blob `280d726aa220d7f57ac9f7fecc8dfa8ff92a1d16` |
| Scope sandboxa — path traversal, NUL-byte, symlink escape, zapis poza workspace | **16/16 testów zaliczonych lokalnie** | `python3 -B -m unittest tests.test_nexus_dev_sandbox_scope -v` w sandboxie |
| 12 modułów `nexus_dev/` obecnych | **TAK** | listing katalogu: `approval`, `diagnostics`, `errors`, `feature_builder`, `gateway`, `manager`, `repair`, `reports`, `rollback`, `sandbox`, `test_engine`, `validator` |
| `backend/requirements.txt` zawiera `fastapi`, `pydantic`, `pypdf`, `python-docx` | **TAK** | odczyt, blob `f6906353d1bc370eaf440e909339f26dfbd7121c` |
| `nexus-client-b-ci.yml` instaluje `httpx` przed użyciem `TestClient` | **TAK** | odczyt workflow, blob `77073aa47dda7c01df989c72f35e3e5b17786e1c` |
| `scripts/windows/` i `scripts/README_PERSONALITY_TEST.md` istnieją | **TAK** | listing katalogu `scripts/` |
| `assets/nexus_icon.svg`, `assets/nexus_background.svg` istnieją | **TAK** | listing katalogu `assets/` |

---

## 8. Korekty moich wcześniejszych błędnych wniosków

Poniższe twierdzenia padły we wcześniejszych wiadomościach i **były nieprawidłowe**. Prostuję je jawnie:

1. **„`tests/test_client_auth.py` nie istnieje i dlatego CI pada"** — plik **istnieje** (2677 B, blob `64bdc9dded65353d621858ca7d4ec46fccb7e978`). Wniosek opierałem na niekompletnej lokalnej kopii. BŁĄD.
2. **„Istnieją dwa workflow na tym samym triggerze, w tym `nexus-dev-ci.yml`"** — `nexus-dev-ci.yml` **nie istnieje** na tym HEAD. BŁĄD.
3. **„Import `nexus_ghost.chat_integration` w `test_ghost_hand_persistence.py` może przerwać discovery"** — plik istnieje i eksportuje wymaganą funkcję. BŁĄD (hipoteza niepotwierdzona).
4. **„Brak katalogu `scripts/windows/` może być przyczyną awarii"** — katalog istnieje. BŁĄD (hipoteza odrzucona).
5. **„Zapisuję `test_client_auth.py`"** — żadne wywołanie zapisu nie zakończyło się sukcesem w tamtym kroku. Nic nie zostało zapisane. BŁĄD.

---

## 9. Plan jednego zbiorczego patcha

Kolejność wykonania. **Żadna zmiana nie przywraca usuniętych pól `/health`, nie przywraca klucza `workspace` w API i nie osłabia autoryzacji rollbacku.**

### Krok 1 — `tests/test_nexus_dev_api.py` (naprawa P1)

Trzy miejsca czytające `applied["workspace"]` zamienić na odczyt stanu wewnętrznego silnika:

```python
work = engine._applied["flow1"]["workspace"].root
```

Test regresyjny: metoda `test_approve_result_does_not_expose_workspace_path`, która asertuje `"workspace" not in applied` oraz `"workspace_id" in applied` — pilnuje, żeby redakcja nie została cofnięta.

### Krok 2 — `tests/test_backend_app.py` (naprawa P2)

Usunąć `test_health_keeps_legacy_fields_and_adds_core_readiness` i `test_health_reports_not_ready_when_core_cannot_start`.
Zastąpić je testem pod `/dev/status`, który sprawdza te same informacje za autoryzacją, albo testem asertującym trzy pola.

Test regresyjny: `test_health_never_exposes_core_readiness` — asertuje brak `core_ready`, `provider_count`, `engine` w `/health`.

### Krok 3 — `tests/test_nexus_dev_integration.py` (naprawa P3)

```python
# klucz workspace
work = engine._applied[change_id]["workspace"].root

# rollback z tokenem
rolled = engine.rollback(change_id, token)
```

Test regresyjny: `test_rollback_requires_matching_token` — asertuje, że rollback bez tokenu zwraca `rolled_back: False` i **nie zmienia plików**.

### Krok 4 — `.github/workflows/nexus-client-b-ci.yml` (wykrywalność)

Przebudowa kroków testowych tak, aby:

1. **pytest** uruchamiał się **przed** `unittest discover` (nie może być pominięty),
2. awaria jednego zestawu **nie ukrywała** wyników drugiego,
3. końcowy status był FAILED, jeśli którykolwiek zestaw nie przejdzie.

Szkic:

```yaml
- name: Run pytest-only suites first
  run: |
    python -m pytest -q \
      tests/test_nexus_dev_engine.py \
      tests/test_nexus_dev_features.py \
      tests/test_nexus_dev_integration.py \
      tests/test_smart_router.py

- name: Run pytest over the whole tests tree
  continue-on-error: true
  id: pytest_all
  run: python -m pytest -q tests

- name: Run complete unittest suite
  continue-on-error: true
  id: unittest_all
  run: python -B -m unittest discover -s tests -v

- name: Report combined result
  if: always()
  run: |
    test "${{ steps.pytest_all.outcome }}" = "success"
    test "${{ steps.unittest_all.outcome }}" = "success"
```

Dzięki temu krok 8 przestaje być „pomijany" — oba zestawy raportują wynik niezależnie, a końcowy krok wymusza FAILED przy każdej porażce.

### Krok 5 — walidacja

```bash
python -m pytest -q tests/test_nexus_dev_engine.py tests/test_nexus_dev_features.py \
  tests/test_nexus_dev_integration.py tests/test_smart_router.py
python -m pytest -q tests/test_nexus_dev_http_routing.py
python -B -m unittest discover -s tests -v
python -m pyflakes nexus_dev backend/*.py tests/test_nexus_dev_*.py
```

---

## 10. Czego NIE naprawiać (świadome decyzje architektoniczne)

1. **Nie przywracać `workspace` w odpowiedziach API.** Redakcja absolutnych ścieżek jest celowa; klient dostaje `workspace_id` (skrót SHA-256).
2. **Nie przywracać pól diagnostycznych w `/health`.** Endpoint jest publiczny i nieautoryzowany.
3. **Nie osłabiać autoryzacji `/dev/rollback`.** Token musi być tym samym, którym zmiana została zatwierdzona.
4. **Nie usuwać testów** w celu uzyskania zielonego wyniku — usuwać tylko te, które wymuszają kontrakt sprzeczny z bezpieczeństwem, i zastępować je testem pilnującym właściwego kontraktu.
5. **Nie deklarować izolacji systemowej**, której nie ma. `executes_isolated` w `nexus_dev/test_engine.py` pozostaje samodeklaracją do czasu podłączenia prawdziwego runnera.

---

## 11. Blockery pozostające po tym audycie

1. **Brak rzeczywistego runnera izolacji** — wykonanie testów przez NEXUS DEV pozostaje zablokowane (`blocked_no_isolation`). Projekty wymagające sandboxa OS nie mogą być uznane za gotowe.
2. **Brak dostępu do logów CI** przez konektor GitHub z tej sesji — diagnoza opiera się na statycznej analizie kodu, nie na tracebackach.
3. **Cztery nieodczytane pliki** `test_ghost_hand_audit51–54.py` — jedyna luka w pokryciu 45/45.
4. **Nieodczytane pliki produkcyjne**, więc asercje twardych literałów pozostają NIEUSTALONE: `nexus_core/engine.py`, `render.yaml`, `nexus_ui/storage.py`, `nexus_ui/secure_store.py`, `nexus_ui/themes.py`, `nexus_ui/kv_layout.py`, `nexus_ui/app.py`.
5. **Brak stanów transakcji** `applying` / `applied` / `rolling_back` w `nexus_dev/manager.py` — częściowa awaria między zapisem plików a snapshotem może zostawić ślad.

---

## 12. Uczciwa ocena gotowości

**Status: CZĘŚCIOWO GOTOWY.**

Dlaczego nie „GOTOWY":

* CI jest czerwone na tym HEAD, a poprawka nie została jeszcze zastosowana ani zweryfikowana.
* Cztery pliki pytest-only nigdy nie były wykonane w CI — pokrycie jest niepełne.
* Brak rzeczywistego runnera izolacji blokuje uznanie silnika za bezpieczny do wykonania niezaufanego kodu.

Dlaczego nie „NIEGOTOWY":

* Przyczyny awarii są **zidentyfikowane i potwierdzone z kodu**, nie zgadywane.
* Warstwa sandboxa (`test_nexus_dev_sandbox_scope.py`) przechodzi 16/16 lokalnie.
* Poprawka `X-Forwarded-For` jest obecna i zweryfikowana.
* Nie ma potwierdzonych luk bezpieczeństwa w autoryzacji — `/dev/*` jest chroniony prefiksem, `/health` zredukowany do trzech pól.

---

## 13. Zasady, których przestrzegano w tym audycie

* Gałąź: wyłącznie `astra/client-b-integration`
* `main`: **nietknięty**
* Brak merge, force-push, deploy, budowania APK
* Brak zmiany widoczności repozytorium
* Brak placeholderów, markerów, plików próbnych
* Brak deklaracji o uruchomieniu testów, których nie uruchomiono
* Brak cytowania logów, których nie odczytano
