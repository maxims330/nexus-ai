# Contributing to NEXUS AI

## Szybki start
1. Sklonuj repo.
2. `pip install -r requirements.txt` (lub odpowiedni plik dla backendu/telefonu).
3. Uruchom testy: `python -m pytest tests/ -q`

## Zasady
- Zero-cost: tylko darmowe modele i usługi.
- Nie commituj sekretów, kluczy API ani tokenów.
- Zachowaj kompatybilność API Android ↔ backend.
- Każda istotna zmiana powinna mieć test.

## Gałęzie
- Pracuj na feature branchach.
- Aktualna robocza: `security/block-public-http-034`

## Zgłaszanie
- Bugi: użyj szablonu Bug report (z raportem `nexus diag` jeśli możesz).
- Nowe funkcje: szablon Feature request.

## Build APK
Workflow `Build NEXUS AI APK` uruchamia się na PR i ręcznie (`workflow_dispatch`).
