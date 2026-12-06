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
- Android client (`nexus_ai_phone_build.zip`) posts `/chat` and reads `reply`; in-flight send is guarded.
- Render Blueprint (`render.yaml`) is prepared; secrets stay out of the repository.

## Current free provider configuration

- Groq Free: GPT-OSS 120B, GPT-OSS 20B, Qwen 3.8 27B.
- Cloudflare Workers AI Free: GLM 4.7 Flash, Gemma 4 26B A4B IT, Nemotron 3 120B A12B.
- OpenRouter is optional and accepts only `:free` model IDs or `openrouter/free`.

No paid fallback is implemented. Free quotas and provider model availability can change.

## Not on main (yet)

- Ghost Hand / AutoRepair exists on feature branches only, not in this tree or the phone ZIP.
- Richer modular UI (`nexus_ui`) exists on feature branches; main ships the ZIP Kivy client.
- Public `/chat` has no API-key auth or rate limit yet.

## Next steps

1. Confirm APK CI produces `bin/*.apk` after the pinned Android SDK / `android.skip_update` fix.
2. Create Render Blueprint from `render.yaml`, set secrets, verify HTTPS `/health`.
3. Set the deployed HTTPS backend URL in the Android app settings.
4. Optionally add authenticated access to `/chat` before a public Render URL is shared widely.
