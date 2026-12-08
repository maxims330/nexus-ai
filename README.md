# NEXUS AI

Polski asystent na Androida (Kivy) i backend FastAPI z silnikiem NEXUS CORE.

Aplikacja z `nexus_ai_phone_build.zip` wysyła czat na `POST /chat`. Backend pyta wyłącznie skonfigurowane darmowe modele (Groq, Cloudflare, opcjonalnie OpenRouter `:free`) i składa jedną odpowiedź. Płatnego fallbacku nie ma.

Klucze dostawców są tylko w zmiennych środowiskowych backendu. Nie wolno ich wkładać do APK ani commitować do repozytorium.

Wersja aplikacji i API: **0.3.4**. Identyfikator pakietu Androida: `app.nexusai.nexusai`.
Local Instant Brain (czas/math/diag) działa bez spalania darmowego quota.

## Dokumenty

- `NEXUS_CORE_FREE_ONLINE.md` — silnik i dozwolone modele
- `NEXUS_BACKEND_DEPLOY_PL.md` — przygotowanie Render (sam plik nic nie wdraża)
- `NEXUS_STATUS.md` — co jest na gałęzi main
- `DEVELOPMENT.md` — szybki przewodnik dla ludzi i asystentów AI (ChatGPT, Grok…)
- `.github/CONTRIBUTING.md` — zasady współpracy

## Testy

```bash
python -m pip install -r requirements-dev.txt
python -m unittest discover -s tests -v
```

## APK

Workflow `Build NEXUS AI APK` rozpakowuje ZIP klienta i buduje debug APK.
Buildozer 1.6 przy włączonych aktualizacjach SDK wybiera najnowsze build-tools i zamienia `38.0.0-rc1` na `38.0.0rc1`, którego `sdkmanager` nie znajduje (`Aidl not found`).
Workflow instaluje stabilne `build-tools;35.0.0`, a `buildozer.spec` ma `android.skip_update = True`.
