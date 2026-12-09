# NEXUS AI status

## Integrated

- NEXUS CORE runs a **pool of verified free models** (Groq + Cloudflare + optional OpenRouter) with:
  - **fast** (default hedged): primary first; backup only if slow; first answer wins.
  - **precise**: race up to 4 healthy models in parallel, wait for multiple answers, then synthesize (original accuracy goal).
- Phone setting **Dokładność AI**: Szybki / Dokładny (`quality=fast|precise` on `/chat`).
- HTTP 429 → provider cooldown; short in-memory answer cache (separate keys per quality).
- Backend chat uses NEXUS CORE only (no paid OpenAI fallback). Keys stay in server env.
- Soft-skip drops invalid/missing providers so half-config (e.g. Groq-only) stays up.
- Optional `/chat` access key via `NEXUS_API_KEY`. Per-IP rate limit via `NEXUS_RATE_LIMIT_PER_MINUTE`.
- `/health` and `/capabilities` report readiness, free-model pool, `quality_modes`, stream, Local Instant Brain, cooldown counts.
- `POST /chat/stream` SSE: `status`, `delta`, `final`, `error`. Disconnect cancels the chat task.
- Keep-warm helper: `scripts/keep_warm.sh` + `.github/workflows/keep-warm.yml` (needs `NEXUS_BACKEND_HEALTH_URL`).
- **Local Instant Brain** (phone + server): time/date, safe math, identity, quota help, `nexus diag` — **zero free-quota**.
- Phone client: stream + Stop cancel, wake-ahead `/health` on open, provenance footer (`via local:instant` / winning model).
- Classic chat UX: Ponów / Kopiuj / Edytuj / Wyczyść, sugestie startowe, Historia z usuwaniem, Ustawienia w sekcjach + Testuj połączenie.
- Unique on-device: pinezki faktów, paszport odpowiedzi, strażnik quoty, draft autosave; settings merge on upgrade.
- **Personalizacja** w ustawieniach: motywy kolorów (live), rozmiar tekstu, forma zwracania, tempo mowy, emoji — lokalnie na telefonie.

## Packaging

- Canonical client: `phone/` (`__version__=0.4.1`, package `app.nexusai`).
- ZIP artifact: `nexus_ai_phone_build.zip` (kept in sync via `scripts/sync_phone_zip.py`).
- APK CI copies `phone/main.py` + everyday modules (`local_brain`, notes, intents, …) into the Buildozer tree.
- Everyday tools (0.4.1): Open-Meteo weather (PL locative cities), NBP currency, PL holidays/namedays, unit convert (area), intent router; on-device notes/todos, AlarmClock intents, calmer chat UI.

## Not on mainline

- Ghost Hand and alternate phone UIs live on other branches (do not merge over packaging).
- `render.yaml` describes a free Render service; it does not deploy by itself.
- CI checks APK structure; it does not boot an emulator.

## Next steps

1. Deploy backend 0.4.0 to Render after merge (no env var changes required).
2. Install green 0.4.0 APK; smoke notes/todos, chips, weather/currency via tools.
3. Set `NEXUS_BACKEND_HEALTH_URL`; suspend unused Free services (~750h cap).
4. Default client URL is already the Render HTTPS backend (optional `NEXUS_API_KEY` if enabled).
