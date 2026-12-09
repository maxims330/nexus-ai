# AI_AGENT_RULES.md — Zasady współpracy modeli AI nad NEXUS AI

Każdy agent (ChatGPT, Grok, Copilot, Cursor, inne) **musi**:

1. Przeczytać `AI_WORK_GUIDE.md`.
2. Sprawdzić `AI_REPO_STATUS.md` (aktualny stan).
3. Przeczytać ostatni wpis w `AI_HANDOFF.md`.
4. Sprawdzić aktualny branch i commit SHA (`git rev-parse HEAD` / `git status`).
5. **Nie nadpisywać** cudzych zmian. Pracować na **osobnej gałęzi** utworzonej z aktualnego tipu odpowiedniej linii roboczej.
6. Tworzyć Pull Requesty (nie push bezpośrednio do main lub istniejących PR heads bez zgody).
7. Uruchamiać odpowiednie testy (`unittest discover` + compileall). Jeśli nie można — wyraźnie oznaczyć jako niewykonane.
8. Po zakończeniu zadania **dopisać** nowy wpis do `AI_HANDOFF.md` (nie nadpisywać historii).
9. Zgłaszać blokady zamiast udawać, że zadanie zostało wykonane.
10. Nie modyfikować gałęzi `main`. Nie scalać PR. Nie usuwać branchy/workflow. Nie zmieniać sekretów ani konfiguracji działającego backendu. Nie wyłączać zabezpieczeń.
11. Nie umieszczać tokenów, haseł ani kluczy w kodzie ani commitach.
12. Zachować zależności istniejących PR (aktualnie #71 → #72 → #73).
13. Oznaczać status funkcji jako IMPLEMENTED / TESTED / PARTIALLY TESTED / BLOCKED / NOT IMPLEMENTED zgodnie z kodem.

**Audyt:** Przed zakończeniem uruchom `python scripts/ai_audit_changes.py` (lub pozwól workflow to zrobić) i napraw wykryte problemy wysokiej ważności.

**Status report:** Po istotnych zmianach uruchom `python scripts/generate_ai_repo_status.py` (w CI robi to automatycznie gdy token dostępny).
