# NEXUS AI status

## Integrated

- NEXUS CORE runs configured free-tier models in parallel and synthesizes one final answer.
- Backend chat endpoint uses NEXUS CORE instead of the paid OpenAI API path.
- Conversation history and assistant personality are passed through to the models.
- The API can return the final answer plus model-by-model results and synthesis metadata.
- Provider validation restricts requests to HTTPS and approved free model IDs.
- Provider keys are read from backend environment variables only.

## Current free provider configuration

- Groq Free: GPT-OSS 120B, GPT-OSS 20B, Qwen 3.8 27B.
- Cloudflare Workers AI Free: GLM 4.7 Flash, Gemma 4 26B A4B IT, Nemotron 3 120B A12B.
- OpenRouter is optional and accepts only `:free` model IDs or `openrouter/free`.

No paid fallback is implemented. Free quotas and provider model availability can change.

## Next steps

1. Verify the Android app starts in an emulator and on the target phone. APK builds are serialized so only the newest build remains active.
2. Deploy the FastAPI backend using `render.yaml` or another free host.
3. Add Groq and Cloudflare credentials as backend environment variables, never in the APK or repository.
4. Set the deployed HTTPS backend URL in the Android app settings.
