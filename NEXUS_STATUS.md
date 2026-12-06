# NEXUS AI status

## Integrated

- NEXUS CORE runs configured free-tier models in parallel and synthesizes one final answer.
- Backend chat endpoint uses NEXUS CORE instead of the paid OpenAI API path.
- Conversation history and assistant personality are passed through to the models.
- The API can return the final answer plus model-by-model results and synthesis metadata.
- Provider validation restricts requests to HTTPS and approved free model IDs.
- Provider keys are read from backend environment variables only.
- Provider calls retry once on transient HTTP/network failures.
- Provider error snippets returned to clients are redacted before leaving the API.
- Optional backend access key via `NEXUS_API_KEY` + APK settings field (`X-Nexus-Api-Key`).
- Per-IP `/chat` rate limit via `NEXUS_RATE_LIMIT_PER_MINUTE` (default 30).
- `/health` reports readiness (`models_configured`, `auth_required`) without secrets.
- `/capabilities` honestly reports that Ghost Hand is not on this mainline.
- Android client (`nexus_ai_phone_build.zip`) posts `/chat` and reads `reply`; in-flight send is guarded.
- Render Blueprint (`render.yaml`) is prepared; secrets stay out of the repository.
- Application id uses `app.nexusai.nexusai` (replacing placeholder `org.example.nexusai`).

## Current free provider configuration

- Groq Free: GPT-OSS 120B, GPT-OSS 20B, Qwen 3.8 27B.
- Cloudflare Workers AI Free: GLM 4.7 Flash, Gemma 4 26B A4B IT, Nemotron 3 120B A12B.
- OpenRouter is optional and accepts only `:free` model IDs or `openrouter/free`.

No paid fallback is implemented. Free quotas and provider model availability can change.

## Not on main (yet)

- Ghost Hand / AutoRepair exists on feature branches only (`feature/nexus-models-ghost-hand` and related). Merging it is a separate integration project, not a drop-in fix.
- Richer modular UI (`nexus_ui`) exists on feature branches; main ships the ZIP Kivy client.
- Live Render HTTPS deploy is intentionally manual (Blueprint Sync + secrets in Dashboard).
- Full Android emulator install/launch smoke is not part of this CI; CI verifies APK package structure and permissions.

## Next steps

1. Confirm APK CI produces `bin/*.apk` after the pinned Android SDK / `android.skip_update` fix.
2. Create Render Blueprint from `render.yaml`, set secrets (optionally `NEXUS_API_KEY`), verify HTTPS `/health`.
3. Set the deployed HTTPS backend URL (and optional access key) in the Android app settings.
4. Plan a dedicated PR to port Ghost Hand from feature branches once APK + backend on main are green.
