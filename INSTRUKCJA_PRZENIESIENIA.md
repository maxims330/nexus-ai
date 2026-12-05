# Instrukcja przeniesienia poprawek do repozytorium

Repozytorium: `maxims330/nexus-ai`
Galaz robocza: `astra/nexus-full-audit-and-repair` (utworz nowa, nie pracuj na main)

## 1. Utworz galaz robocza

```bash
git clone https://github.com/maxims330/nexus-ai.git
cd nexus-ai
git checkout feat/nexus-smart-router-failover
git checkout -b astra/nexus-full-audit-and-repair
```

## 2. Skopiuj pliki z paczki

Nadpisz / dodaj (sciezki wzgledem korzenia repo):

| Plik z paczki | Cel w repo | Zmiana |
|---|---|---|
| `main.py` | `main.py` | jawny `NexusStartupError` zamiast cichego `setattr` |
| `buildozer.spec` | `buildozer.spec` | minapi 24, kivy 2.3.2, exclude `__pycache__` |
| `backend/ip_utils.py` | `backend/ip_utils.py` | NOWY — parser X-Forwarded-For |
| `backend/attachments.py` | `backend/attachments.py` | limit dokumentu 512 KB → 3 MB |
| `backend/document_extract.py` | `backend/document_extract.py` | komentarz o naturze limitow |
| `backend/requirements.txt` | `backend/requirements.txt` | + pypdf, python-docx, requests |
| `nexus_core/smart_router.py` | `nexus_core/smart_router.py` | Retry-After, rezerwacje, lock |
| `nexus_core/engine.py` | `nexus_core/engine.py` | klasyfikacja bledow, release rezerwacji |
| `nexus_ghost/sessions.py` | `nexus_ghost/sessions.py` | `contextlib.closing`, typ tokenu |
| `nexus_ghost/store.py` | `nexus_ghost/store.py` | `closing`, TTL, WAL, prune |
| `nexus_ui/storage.py` | `nexus_ui/storage.py` | lock per plik, fsync, kwarantanna |
| `nexus_ui/app.py` | `nexus_ui/app.py` | usunieta zdublowana sciezka send_message |
| `nexus_ui/*.py` (reszta) | `nexus_ui/` | odzyskane moduly + porzadki importow |
| `tests/*.py` | `tests/` | 8 plikow testow (88 testow) |
| `.github/workflows/nexus-full-ci.yml` | `.github/workflows/` | NOWY |

## 3. Wpiecie XFF w backend/app.py (WYMAGA RECZNEJ ZMIANY)

To jedyna poprawka, ktorej **nie naniesiono** — plik nie zostal pobrany.

Znajdz w `backend/app.py` funkcje `issue_ghost_session` i zastap blok:

```python
    if os.environ.get("NEXUS_TRUSTED_PROXY") == "1":
        xff = request.headers.get("x-forwarded-for", "")
        client_ip = xff.split(",")[0].strip() if xff else (request.client.host if request.client else "unknown")
    else:
        client_ip = request.client.host if request.client else "unknown"
```

kodem:

```python
    from backend.ip_utils import resolve_client_ip

    client_ip = resolve_client_ip(
        peer_host=request.client.host if request.client else None,
        forwarded_for=request.headers.get("x-forwarded-for"),
        trusted_proxy=os.environ.get("NEXUS_TRUSTED_PROXY") == "1",
        trusted_hops=int(os.environ.get("NEXUS_TRUSTED_PROXY_HOPS", "1") or "1"),
    )
```

## 4. Uruchom testy lokalnie

```bash
pip install -r backend/requirements.txt
python -B -m unittest discover -s tests -t . -v
```

Oczekiwany wynik: `Ran 88 tests ... OK (skipped=1)`.
Pominiety test to `TestRealHTTPFlow::test_http_header_variants` — wymaga
`fastapi`, ktore instaluje sie z `backend/requirements.txt`.

## 5. Wypchnij i uruchom CI

```bash
git add .
git commit -m "audyt: Smart Router, warstwa danych, Ghost Hand, XFF, limity dokumentow"
git push -u origin astra/nexus-full-audit-and-repair
```

Workflow `nexus-full-ci.yml` uruchomi sie automatycznie na push.
**Nie zostalo uruchomione ani razu** — nie zakladaj, ze przejdzie.

## 6. Czego NIE robic na tym etapie

- Nie scalaj do `main` bez przegladu.
- Nie zmieniaj `render.yaml` ani produkcji Render.
- Nie buduj finalnego APK.
- Multi-Brain zostaw wylaczony (`multi_brain: False` jest zahardkodowane
  w `runtime_fixes.py` i `settings_mixin.py` — celowo).
