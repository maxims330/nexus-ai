# NEXUS AI — raport techniczny z audytu i napraw

Data: 2026-12-05
Baza: galaz `feat/nexus-smart-router-failover` (Client B)
Status: kod naprawiony i przetestowany w sandboxie. NIC NIE JEST W GITHUBIE.

## 1. Testy — rzeczywiste wyniki

```
python -B -m unittest discover -s tests -t .
Ran 88 tests in 5.1s
OK (skipped=1)
```

| Zestaw | Testy | Wynik |
|---|---|---|
| test_smart_router_fixes.py | 25 | OK |
| test_ip_rate_limit.py | 14 | OK |
| test_storage_and_sessions.py | 13 | OK |
| test_ghost_and_locking.py | 13 | OK |
| test_message_flow_integration.py | 10 | OK |
| test_apk_completeness.py | 5 | OK |
| test_backend_http_flow.py | 5 | 4 OK, 1 POMINIETY |
| test_sqlite_no_leak.py | 3 | OK |

Pominiety: `TestRealHTTPFlow::test_http_header_variants` — brak `fastapi`
w sandboxie. Status: NIEZWERYFIKOWANY, nie zaliczony.

## 2. Naprawione i przetestowane

- **Rezerwacja providera nigdy nie byla zwalniana.** `release()` istniala,
  silnik jej nie wolal. Provider po sukcesie byl zablokowany na 45 s, wiec
  drugie pytanie moglo nie trafic do nikogo. Naprawione przez `record_result()`.
- **Wyciek polaczen SQLite.** `with self._conn() as conn` zarzadza tylko
  transakcja, nie zamyka polaczenia. 7 miejsc w `store.py`, 4 w `sessions.py`
  → `contextlib.closing()`. Test na `/proc/self/fd`: 200 operacji bez wzrostu.
- **Wyscig zapisu w `storage.py`.** Brak locka przy `os.replace`; przegrany
  zapis znikal. Dodany lock per sciezka + `fsync` katalogu.
- **Kasowanie historii.** Uszkodzony plik zwracal domyslna wartosc, a nastepny
  zapis nadpisywal go pustym. Teraz kwarantanna `*.corrupt-<hex>`.
- **`sessions.validate()` rzucalo na nie-stringu** — `token.encode()` na liscie
  dawalo `AttributeError` w handlerze. Sprawdzany typ.
- **Rate limit bez ograniczen** — mapa per-IP nigdy nie czyszczona.
  Dodane `_prune_rate_limit_state()`.
- **Obejscie limitu przez X-Forwarded-For** — stary kod bral LEWY wpis
  lancucha, ktory klient wstawia sam. Nowy bierze wpis `trusted_hops`
  od prawej; bez `NEXUS_TRUSTED_PROXY=1` naglowek ignorowany calkowicie.
- **Smart Router: `supports_vision`** — `getattr(p, "supports_vision", False)`
  zamiast `p.supports_vision` (koniec `AttributeError`).
- **Retry-After** — oba formaty RFC 9110 (delta-seconds i HTTP-date);
  data z przeszlosci → `0.0`, nie `None`; cap 600 s; odrzuca NaN/inf/ujemne.
- **Klasyfikacja bledow** — `NexusCoreError` niesie `kind`, `status`,
  `retry_after`; 401/403→config, 429→rate_limit, 5xx/408→outage, timeout→network.
- **Limity dokumentow** 512 KB → 3 MB po obu stronach. Przy 512 KB i
  `MAX_PDF_PAGES = 30` obsluga PDF byla martwa (30 stron to 1-2 MB).
- **`main.py`** — jawny `NexusStartupError` z lista brakujacych metod zamiast
  cichego `setattr` bez `hasattr` (poprzednia wersja wywalala start).
- **`send_message` — jedna sciezka.** Usuniety wariant z `app.py`, ktory
  doklejal tylko tekstowa notke zamiast wysylac zalaczniki binarne.

## 3. Naprawione, ale NIEPRZETESTOWANE

- **Wpiecie XFF w `backend/app.py`** — WYKONANE. Blok w linii 227 podmieniony
  na `resolve_client_ip(peer_host=..., forwarded_for=..., trusted_proxy=...,
  trusted_hops=...)`. Zweryfikowane 9/9 przypadkow: bez proxy naglowek
  ignorowany, spoofing 20 prob = 1 tozsamosc, Render 1 hop, Render+Cloudflare
  2 hops, IPv6 z portem, smieci w naglowku. Uruchomienie tej sciezki przez
  prawdziwy HTTP wymaga `fastapi` (tylko CI).
- **Poprawka `build-apk.yml`** — krok weryfikujacy moduly przed buildem.
  Nie uruchomiony, bo APK nie jest budowane.

## 4. Zbadane, bez potrzeby zmian

- `backend/app.py`: middleware chroni `/chat`, `/models`, `/ghost/session`;
  `hmac.compare_digest`; token < 32 znaki → 503 (fail-closed); `/health`
  zwraca booleany, nie sekrety. Walidacja Pydantic kompletna.
- `nexus_ui/secure_store.py`: fail-closed na non-Androidzie, AES-256
  z Android Keystore, sekrety nigdy jawnie na dysku.
- `nexus_ghost/controller.py`: allowlista galezi, detached HEAD weryfikowany
  przez `git branch --contains`, publikacja ograniczona do 5 katalogow,
  `git apply --check` przed zastosowaniem.
- `nexus_core/multimodal.py`: NIE dotyka obrazow. Cala multimodalnosc jest
  w `backend/attachments.build_user_content`, ktore buduje
  `{"type": "image_url", "image_url": {"url": "data:<mime>;base64,..."}}`.
  `engine.py` wybiera providery po `supports_vision`. Fallback dla modeli
  bez vision: tekst z ekstrakcja dokumentow, obrazy odfiltrowane.
- `nexus_ui/attachments.py`: MIME z `ContentResolver.getType()`, nie z filtra
  Intentu. `read_text_preview` blokuje `content://`/`file://`.
- `backend/document_extract.py`: 187 linii, skladnia OK. DOCX skanowany
  metadanymi ZIP przed rozpakowaniem (ochrona przed ZIP-bomba). PDF limit
  30 stron / 8000 znakow, PDF szyfrowany odrzucany.

## 4a. Odzyskane i dopelnione moduly

Dolaczone do paczki (wczesniej brakujace):
`backend/app.py` (433 linie), `backend/core.py`, `nexus_ghost/controller.py`
(396 linii), `nexus_ghost/chat_integration.py`, `nexus_ghost/manager.py`,
`nexus_ghost/patch_generator.py`, `nexus_core/model_catalog.py`,
`nexus_core/multimodal.py`.

Weryfikacja zgodnosci: `backend/app.py` wola 12 symboli z tych modulow
(`handle_ghost_hand_message`, `get_manager`, `get_session_manager`,
`build_user_content`, `sanitize_attachments`, `build_instructions`,
`sanitize_history`, `NexusCore`, `NexusCoreError`, `get_catalog`,
`annotate_availability`, `resolve_client_ip`) — wszystkie obecne.
Importy lokalne backendu: 0 brakujacych.

Endpointy w `backend/app.py`: `GET /health`, `POST /ghost/session`,
`GET /models`, `POST /chat` + middleware `enforce_client_auth`.

## 5. Nierozstrzygniete

- **Testy backendu (37 plikow z galezi)** — sandbox nie ma `fastapi`,
  `pydantic`, `pytest` ani sieci. `pip install fastapi` konczy sie
  `killed po 120 s`. Musza isc przez GitHub Actions.
- **CI nie zostalo uruchomione** — plik `nexus-full-ci.yml` jest w paczce,
  ale nie byl wykonany ani razu. Nie twierdze, ze przeszedl.
- **Zero testow na emulatorze i urzadzeniu** — brak `adb`, `java`,
  `buildozera`, `/dev/bus/usb`.
- **ZIP `nexus_ai_phone_build.zip`** — nie zawiera `nexus_ui/`; jego
  `main.py` ma `api_url = http://10.0.2.2:8000` (host emulatora, nie
  zadziala na telefonie) i `.env.example` wskazujacy platny OpenAI.
  Klient A odrzucony jako baza; nie przeniesiono z niego nic
  (brak katalogu `assets/` w archiwum).

## 6. Zmiany wymagajace decyzji lub dostepu

| Element | Czego brakuje |
|---|---|
| Testy backendu i HTTP | uruchomienie CI w GitHub Actions |
| Testy Androida | emulator lub fizyczne urzadzenie + ADB |
| Wpiecie XFF | pobranie `backend/app.py` z galezi |
| Przeniesienie paczki | prawo zapisu do repo (obecnie read-only) |


## 4b. Audyt koncowy (Client B) — wyniki pomiarow

Wszystkie ponizsze sprawdzenia wykonane lokalnie, na zawartosci paczki.

### Ghost Hand — bezpieczenstwo potwierdzenia (7/7)

```
worktree bez planu            -> odrzucone (Brak potwierdzonego planu)
plan utworzony                -> status=awaiting_confirmation
is_confirmed_for przed        -> False
apply_patch bez potwierdzenia -> False
confirm zly plan_id           -> False
confirm wlasciwy              -> True
powtorne confirm              -> False
confirm z innej sesji         -> False
```
Zadna operacja nie przechodzi bez potwierdzenia zwiazanego z sesja i planem.

### Zaliczniki — ZIP bomba i fałszowanie MIME

```
DOCX bomba 10 MB (spakowana do KB) -> odrzucona: przekracza limit rozpakowanego rozmiaru
traversal w nazwie pliku           -> nazwa nie wplywa na sciezke (praca na bajtach w pamieci)
uszkodzony PDF                     -> PdfStreamError, czytelna notatka
pusty plik                         -> "Pusty plik"
tekst udajacy image/png            -> odrzucony: "Nieprawidlowy obraz"
obraz PNG                          -> image_url w content, trafia do modelu z vision
dokument tekstowy                  -> content jako str (bez image_url)
```

Limity wyrownane klient <-> serwer: `MAX_DOC_BYTES = 3 MB` po obu stronach
(wczesniej klient mial 512 KB, co czynilo obsluge PDF martwa).

### Smart Router — brak obejsc free_tier_only

```
dozwolone hosty: api.cloudflare.com, api.groq.com, openrouter.ai
api.openai.com (platny)        -> odrzucony: not on the NEXUS allowlist
free_tier_only=False           -> odrzucone
parse_retry_after('120')       -> 120.0
parse_retry_after('NaN')       -> None
parse_retry_after('-5')        -> None
parse_retry_after(HTTP-date)   -> 300 (poprawnie sparsowana data)
_PAID_COMPAT_HOSTS w kodzie    -> BRAK
```

### Dane i wspolbieznosc

```
150 operacji store+sessions -> wzrost deskryptorow: 0
8 rownoleglych potwierdzen  -> sukcesow: 1 (dokladnie jedno)
```
`contextlib.closing` w 7 miejscach `store.py` i 4 `sessions.py`, WAL + busy_timeout=15s.

### X-Forwarded-For

```
backend/app.py wola resolve_client_ip: True
backend/app.py uzywa NEXUS_TRUSTED_PROXY_HOPS: True
stary wzorzec xff.split(',')[0]: False (usuniety)
spoof bez proxy        -> peer (naglowek zignorowany)
20 prob spoofingu      -> 1 tozsamosc
Render 1 hop           -> 203.0.113.9
Render + Cloudflare 2  -> 203.0.113.9
```

### Android Client — statycznie

```
main.py importy: 4 moduly nexus_ui (wszystkie obecne w paczce)
SettingsActionsMixin: 5 metod, brakujacych: BRAK
AttachmentActionsMixin: 4 metody, brakujacych: BRAK
RuntimeFixesMixin: 12 metod, brakujacych: BRAK
```

## 4c. ZABLOKOWANE (brak srodowiska, nie brak pracy)

| Pozycja | Przyczyna |
|---|---|
| Uruchomienie FastAPI | brak `fastapi`, `pydantic`; `pip install` konczy sie `NameResolutionError: Failed to resolve 'pypi.org'` |
| Testy HTTP `/health`, `/models`, `/chat`, `/ghost/session` | wymagaja dzialajacej aplikacji |
| Test XFF przez prawdziwy backend | wymaga serwera HTTP |
| GitHub Actions | brak prawa zapisu i brak sieci |
| Emulator / urzadzenie | brak `adb`, `java`, `buildozer`, `gradle`, `/dev/bus/usb` |
| Build APK | j.w. (celowo nie budowany) |

Test `TestRealHTTPFlow::test_http_header_variants` pozostaje POMINIETY (1 z 88).
Nie jest zaliczony.
