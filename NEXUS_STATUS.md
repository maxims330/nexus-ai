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
- `/health` and `/capabilities` report readiness, free-model pool, `quality_modes`, stream, Local Instant Brain, Ghost Hand flags, cooldown counts.
- **Ghost Hand** (`POST /ghost-hand`): optional self-repair via `nexus_ghost` when `NEXUS_GHOST_WORKSPACE` points at a writable git checkout. Plans need confirmation; changes stay on isolated worktrees (never `main`). Publish of repair APKs needs `NEXUS_GITHUB_TOKEN` + `NEXUS_GITHUB_REPOSITORY`. Phone routes `napraw …` / `ghost hand` to the endpoint and shows `ghost_hand=tak/nie` in connection status.
- `POST /chat/stream` SSE: `status`, `delta`, `final`, `error`. Disconnect cancels the chat task.
- Keep-warm helper: `scripts/keep_warm.sh` + `.github/workflows/keep-warm.yml` (needs `NEXUS_BACKEND_HEALTH_URL`).
- **Local Instant Brain** (phone + server): time/date, safe math, identity, quota help, `nexus diag` — **zero free-quota**.
- Phone client: stream + Stop cancel, wake-ahead `/health` on open, provenance footer (`via local:instant` / winning model).
- Classic chat UX: Ponów / Kopiuj / Edytuj / Wyczyść, sugestie startowe, Historia z usuwaniem, Ustawienia w sekcjach + Testuj połączenie.
- Unique on-device: pinezki faktów, paszport odpowiedzi, strażnik quoty, draft autosave; settings merge on upgrade.
- **Personalizacja** w ustawieniach: motywy kolorów (live), rozmiar tekstu, forma zwracania, tempo mowy, emoji — lokalnie na telefonie.

## Packaging

- Canonical client: `phone/` (`__version__=0.4.3`, package `app.nexusai`).
- ZIP artifact: `nexus_ai_phone_build.zip` (kept in sync via `scripts/sync_phone_zip.py`).
- APK CI copies `phone/main.py` + everyday modules (`local_brain`, notes, intents, …) into the Buildozer tree.
- Everyday tools (0.4.3): Open-Meteo weather (PL locative cities), NBP currency, PL holidays/namedays, unit convert (area), intent router; on-device notes/todos, AlarmClock intents; richer empty chat + quick chips + louder brand icon/splash.

## Ops notes

- Ghost Hand stays off until Render (or local) sets `NEXUS_GHOST_WORKSPACE`. Without it `/health.ghost_hand` is false and `/ghost-hand` returns 503.
- `render.yaml` describes a free Render service; it does not deploy by itself.
- CI checks APK structure; it does not boot an emulator.

## Security note (2026-12-09 audit)

- Host `subprocess` is **not** security isolation. `/dev/tests` stays **BLOCKED** until a real container/sandbox runner is registered.
- `/dev/*` is **fail-closed** without `NEXUS_DEV_API_KEY` (+ header `X-Nexus-Dev-Key`). Chat may stay open without `NEXUS_API_KEY`.
- Ghost Hand diagnose uses `quality=` (fixed TypeError from invalid `preferred_model`).
- Autonaprawa rejects `nexus_ui/`, `phone/assets/`, `phone/appearance.py`, and image/layout paths before `git apply`.
- Live `nexus-ai-backend-042` may still report old behaviour until redeployed — no production deploy was done.
- Verification report: `docs/FINAL_PR74_VERIFICATION_REPORT.md`.

## Next steps

1. Redeploy backend 042 onto audited SHA (user approval) so `/dev/status.test_execution_ready` becomes false.
2. Install green 0.4.3 APK after UI+tech commits; smoke notes/todos, chips, weather/currency, and `napraw …`.
3. Set `NEXUS_BACKEND_HEALTH_URL`; suspend unused Free services (~750h cap).
4. Optional: `NEXUS_API_KEY` on 042; `NEXUS_GITHUB_TOKEN` for Ghost Hand publish; Render Sandboxes credentials only if unlocking real isolation.
