# Wdrożenie backendu NEXUS (Render)

## Problem

`render.yaml` w repozytorium ma:

```yaml
branch: feature/nexus-mobile-integration
```

Aplikacja Android i poprawki (załączniki, multimodal, PDF/DOCX) są na:

```text
fix/nexus-complete-overhaul
```

Dopóki Render buduje starą gałąź, produkcyjny `/chat` **nie** ma nowej logiki załączników.

## Bezpieczna procedura dla właściciela usługi

1. W panelu Render → usługa `nexus-ai-backend` → Settings → **Branch**.
2. Zmień branch na `fix/nexus-complete-overhaul` **albo** zmerguj tę gałąź do aktualnie wdrażanej i zostaw auto-deploy.
3. Upewnij się, że build instaluje zależności:
   ```text
   pip install -r backend/requirements.txt
   ```
   Muszą pojawić się m.in. `pypdf` i `python-docx`.
4. Zmienne środowiskowe (wartości sekretów tylko w panelu Render, nie w git):
   - `OPENROUTER_API_KEY` — klucz OpenRouter
   - `NEXUS_FREE_MODELS` — JSON providerów (jak w render.yaml)
   - opcjonalnie osobny model vision, jeśli `openrouter/free` nie obsługuje obrazów w danym momencie
5. Po deployu sprawdź:
   - `GET /health` → `status=ok`, `core_ready=true` gdy klucz i modele OK
   - `GET /models` → lista skonfigurowanych id
   - `POST /chat` z samym tekstem (regresja)
   - `POST /chat` z małym PNG w `attachments[]` (vision — zależy od modelu)

## Uwagi o vision

`openrouter/free` to identyfikator routera darmowych modeli, **nie gwarancja** vision.
Jeśli obraz zwraca błąd providera, w `NEXUS_FREE_MODELS` ustaw model z obsługą obrazów (zgodnie z dokumentacją OpenRouter) i oznacz `free_tier_only: true` tylko gdy model jest na allowliście NEXUS CORE.

## Tego pliku nie wdraża automatycznie nikt bez Twojej zgody

Zmiana brancha produkcyjnego to decyzja właściciela konta Render.
