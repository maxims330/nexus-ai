# NEXUS AI — komplet poprawek po audycie

Baza: galaz `feat/nexus-smart-router-failover` (Client B).
Wszystkie pliki gotowe do przeniesienia do repozytorium.

## Zawartosc

```
main.py                      jawny instalator mixinow (NexusStartupError)
buildozer.spec               minapi 24, kivy 2.3.2, __pycache__ wykluczone
nexus_ui/                    17 modulow klienta Kivy
nexus_core/                  engine.py + smart_router.py
nexus_ghost/                 sessions.py + store.py
backend/                     attachments.py, document_extract.py, ip_utils.py
tests/                       8 plikow, 88 testow
.github/workflows/           nexus-full-ci.yml
docs/                        raport, instrukcja przeniesienia, instrukcja APK
```

## Szybki start

```bash
pip install -r backend/requirements.txt
python -B -m unittest discover -s tests -t . -v
```

Oczekiwane: `Ran 88 tests ... OK (skipped=1)`.

## Status

Kod naprawiony i przetestowany w sandboxie (88 testow).
**Nic nie jest w GitHubie** — dostep byl read-only.

Nie zweryfikowane: testy backendu (brak `fastapi` w sandboxie), CI
(nieuruchomione), Android na urzadzeniu/emulatorze (brak ADB i Javy),
wpiecie XFF w `backend/app.py` (plik nie zostal pobrany — patrz
`docs/INSTRUKCJA_PRZENIESIENIA.md`, sekcja 3).

Szczegoly: `docs/RAPORT_TECHNICZNY.md`.
