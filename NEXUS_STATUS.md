# NEXUS AI status

## Integrated

- NEXUS CORE runs configured free-tier models in parallel and synthesizes one final answer.
- Backend chat endpoint uses NEXUS CORE instead of the paid OpenAI API path.
- Conversation history and assistant personality are passed through to the models.
- The API can return the final answer plus model-by-model results and synthesis metadata.
- Provider validation restricts requests to HTTPS and approved free model IDs.
- Provider keys are read from backend environment variables only.
- Provider calls retry once on transient HTTP or network failures and do not follow redirects.
- Provider response bodies are not returned to clients. Error text is redacted again at the API.
- Optional `/chat` access key via `NEXUS_API_KEY` (header `X-Nexus-Api-Key`). Empty means open access.
- Per-IP `/chat` rate limit via `NEXUS_RATE_LIMIT_PER_MINUTE` (default 30). Behind Render, `NEXUS_TRUST_PROXY=true` uses the last `X-Forwarded-For` hop.
- `/health` reports readiness without secrets. `/capabilities` reports Ghost Hand as unavailable and `stream: true` for `POST /chat/stream`.
- `POST /chat/stream` sends SSE events `status`, `delta`, `final`, and `error`. Disconnect cancels the chat task. Provider error bodies stay off the stream.
- Android client lives in `nexus_ai_phone_build.zip` (version 0.2.1, package `app.nexusai.nexusai`).

## Current free provider configuration

Default deploy template keeps a **pool of six** free models and uses a **hedged** path:

- Start the fastest healthy model first; start a backup only if it is still pending after ~1.2s.
- First answer wins (no judge) → typically one free API call per question.
- Short in-memory answer cache (~90s) for identical retries.
- HTTP 429 → provider cooldown; next turn uses someone else from the pool.
- Groq Free + Cloudflare Workers AI Free remain the verified pool; OpenRouter `:free` is optional.

No paid fallback. Free quotas still exist — hedging and cooldown only reduce how often they hurt.

## Not on main

- Ghost Hand and the alternate phone UIs live on other branches. They are separate integrations.
- `render.yaml` only describes a free Render service. It does not deploy anything by itself.
- CI checks the APK package structure. It does not boot an emulator.
- Keep-warm helper (`scripts/keep_warm.sh` / workflow) lands via PR when merged; enable after Render deploy.

## Next steps

1. Confirm the APK workflow produces `bin/*.apk` with build-tools 35.0.0 pinned.
2. Create the Render Blueprint from `render.yaml`, set the six-model / hedged secrets, and check HTTPS `/health`.
3. Put that HTTPS URL in the Android app settings. Add the optional access key only if `NEXUS_API_KEY` is set.
4. Enable keep-warm (`scripts/keep_warm.sh` or workflow secret `NEXUS_BACKEND_HEALTH_URL`); suspend any old unused Render service.
5. Land restored phone client + stream/cancel UI (`#35`/`#36`) onto main after rebase.
