# NEXUS AI — uruchomienie na Windows (dla początkujących)

Nie potrzebujesz Gita. Wystarczy rozpakowany folder projektu, Python 3.11 i klucz API (OpenRouter lub Groq).

## Co masz zrobić

1. Rozpakuj archiwum projektu do folderu, np. `C:\NEXUS`.
2. Otwórz PowerShell **w tym folderze** (Shift + prawy przycisk myszy → „Otwórz okno PowerShell tutaj”).
3. Uruchom:

```powershell
powershell -ExecutionPolicy Bypass -File .\START-NEXUS.ps1
```

4. W menu wybierz **1** (DIAGNOSTYKA), jeśli chat zwraca błąd 502.
5. Wklej klucz API, gdy skrypt o niego poprosi (znaki są ukryte).
6. Po zakończeniu otwórz w Notatniku:

`scripts\reports\provider_diagnostics.log`

Szukaj w logu: `HTTP 401` (zły klucz), `HTTP 429` (limit), `HTTP 402` (kredyty).

## Inne opcje menu

| Numer | Działanie |
|-------|-----------|
| 1 | Diagnostyka 502 → zapis do pliku logu |
| 2 | Tylko backend na `http://127.0.0.1:8765` |
| 3 | Test 14 scenariuszy osobowości (backend już działa) |
| 4 | Sprawdzenie Pythona i plików |

## Ważne

- Klucza API **nie wklejaj** do czatu ani do plików projektu.
- Skrypty **nie zapisują** klucza na dysk.
- Produkcyjny serwer Render **nie** jest domyślnym celem testów lokalnych.

## Aplikacja Android

APK buduje się przez GitHub Actions (`build-apk.yml`) lub Buildozer. Lokalny test osobowości **nie** wymaga telefonu.
