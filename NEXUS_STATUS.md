# NEXUS AI status

## Integrated

- NEXUS CORE runs a **pool of six** free models with a **hedged** path (primary first; backup only if slow).
- First healthy answer wins for typical turns (no judge) → usually one free API call.
- HTTP 429 → provider cooldown; short in-memory answer cache for identical retries.
- Backend chat uses NEXUS CORE only (no paid OpenAI fallback). Keys stay in server env.
- Optional `/chat` access key via `NEXUS_API_KEY`. Per-IP rate limit via `NEXUS_RATE_LIMIT_PER_MINUTE`.
- `/health` and `/capabilities` report readiness, free-model pool names, missing key env names (no secrets), stream, Local Instant Brain, cooldown counts.
- `POST /chat/stream` SSE: `status`, `delta`, `final`, `error`. Disconnect cancels the chat task.
- Keep-warm helper: `scripts/keep_warm.sh` + `.github/workflows/keep-warm.yml` (needs `NEXUS_BACKEND_HEALTH_URL`).
- **Local Instant Brain** (phone + server): time/date, safe math, identity, quota help, `nexus diag` — **zero free-quota**.
- Phone client: stream + Stop cancel, wake-ahead `/health` on open, provenance footer (`via local:instant` / winning model).
- Classic chat UX: Ponów / Kopiuj / Edytuj / Wyczyść, sugestie startowe, Historia z usuwaniem, Ustawienia w sekcjach + Testuj połączenie.
- Unique on-device: pinezki faktów, paszport odpowiedzi, strażnik quoty, draft autosave; settings merge on upgrade.
- **Personalizacja** w ustawieniach: motywy kolorów (live), rozmiar tekstu, forma zwracania, tempo mowy, emoji — lokalnie na telefonie.

## Packaging

- Canonical client: `phone/` (`__version__=0.3.0`, package `app.nexusai`).
- ZIP artifact: `nexus_ai_phone_build.zip` (kept in sync via `scripts/sync_phone_zip.py`).
- APK CI copies `phone/main.py` + `phone/local_brain.py` into the Buildozer tree.

## Not on mainline

- Ghost Hand and alternate phone UIs live on other branches (do not merge over packaging).
- `render.yaml` describes a free Render service; it does not deploy by itself.
- CI checks APK structure; it does not boot an emulator.

## Next steps

1. Merge phone restore (#42) + signature features PR; rebuild APK 0.3.0.
2. Render Blueprint + six-model / hedged secrets; confirm HTTPS `/health`.
3. Set `NEXUS_BACKEND_HEALTH_URL`; suspend unused Free services (~750h cap).
4. Put the HTTPS URL in Android settings (optional `NEXUS_API_KEY` if enabled).
