# NEXUS AI — Feature status (honest)

Branch: `fix/nexus-complete-overhaul`  
Baseline commit for this matrix wave: after multi-conversation store.

Legend:

- **A** = DZIALA I ZOSTALA PRZETESTOWANA (unit/CI)
- **B** = ZAIMPLEMENTOWANA CZESCIOWO / WYMAGA KONFIGURACJI LUB UI WIRE-UP
- **C** = NIEZREALIZOWANA (brak dzialajacej implementacji)

| Funkcja | Status | Dowod / uwaga |
|---------|--------|----------------|
| Modularny pakiet `nexus_ui` | A | test_overhaul_core, CI validate |
| 5 motywow (MINT default) | A | themes.py + tests |
| HTTPS-only URL validation | A | storage tests |
| Send guard / unlock | A | app.py + tests |
| Probe backend /models 404 safe | A | settings_mixin |
| Multi-conversation store (create/rename/pin/archive/search/persist) | A | conversations.py + test_conversations |
| Multi-conversation UI (lista rozmow w aplikacji) | B | store gotowy; ekran listy nie jest jeszcze podpiety pod KV |
| ChatGPT-like message actions (copy/retry/edit) | C | |
| Zalaczniki zdjec/plikow | C | wymaga uprawnien i pickerow Android |
| Pelnoekranowe ustawienia per kategoria | C | nadal drawer |
| Dynamiczna lista free/paid modeli z OpenRouter | C | produkcja `/models` = 404 |
| Multi-Brain UI | C | backend CORE ma czesciowa synteze |
| Image generation | C | brak klucza i integracji |
| Code Lab + sandbox | C | wymaga izolacji |
| GitHub OAuth / self-repair | C | wymaga App/OAuth |
| Agent wieloetapowy | C | |
| Glos | C | |
| Offline / Ollama | C | |
| Command Center / Black Box UI | C | |
| Zrzuty ekranu z emulatora | C | brak emulatora w srodowisku agenta |
| APK build | B | CI workflow; artefakt tylko po zielonym run |

## Backend production (verified probe)

- `GET /health` → 200, stary kontrakt (bez `core_ready` w typowej odpowiedzi)
- `GET /models` → **404**

Redeploy backendu z repo + sekrety providerow jest **wymagany** do pelnej listy modeli i stabilnego `/chat`.

## Zasada anty-atrapa

Nie dodano przyciskow GitHub / Code Lab / Multi-Brain / Image / Voice, ktore tylko pokazuja "wkrótce".  
Najpierw store i testy multi-chat; UI listy rozmow to nastepny konkretny krok wire-up.
