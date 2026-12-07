# NEXUS AI status

## Verified on the live backend

- Render `/health`: `status=ok`, 9 configured model entries, 9 with keys, `models_ready=true`.
- `/capabilities` and the real `Local Instant Brain` chat path pass production smoke checks.
- Live fast SSE returned a real free-model answer.
- Live precise mode successfully synthesized two independent Groq answers once. A second request against the currently deployed mainline returned only one answer before its old 18-second collection deadline. The current PR candidate extends precise collection to 32 seconds, requires two answers for synthesis, caps the race at three, and keeps the fastest subset deterministic. This candidate behavior still needs a post-deploy live smoke.

## Integrated on the current PR stack

- NEXUS CORE uses verified free-tier providers only. There is no paid OpenAI fallback.
- Fast mode keeps the hedged first-answer path.
- Precise mode uses a deterministic fastest-provider subset, waits for at least two independent answers when available, then synthesizes.
- HTTP 429 triggers provider cooldown; answer cache keys are separate by quality.
- Public model diagnostics are projected to safe labels. Health exposes a missing-key count, not environment-variable names.
- `POST /chat/stream` emits `status`, `delta`, `final`, and `error`; disconnect cancels the chat task.
- Local Instant Brain handles time/date, safe math, identity, quota help, and `nexus diag` without using model quota.
- Phone client uses the canonical `phone/` source, stream + Stop cancel, wake-ahead health checks, provenance footer, conversation history, and local settings.
- Default visual direction: Nexus Noir, black with restrained violet accents. Themes and personalization remain adjustable in settings.

## Packaging and signing

- Canonical client: `phone/` (`0.3.4`, package `app.nexusai`).
- `nexus_ai_phone_build.zip` is synchronized from canonical phone sources during CI.
- APK workflow builds ARM64 and x86_64, verifies package/version/architectures, and runs an x86_64 emulator launch smoke.
- GitHub Actions debug signing is ephemeral. Debug APKs from separate runs are not guaranteed to update an existing installation.
- A persistent release-signing workflow now verifies the certificate fingerprint. It is not active until the owner runs `bash scripts/setup_android_signing.sh` from authenticated GitHub Codespaces and configures the two repository secrets plus the certificate fingerprint variable.
- The first stable APK may still require a one-time uninstall of an old debug-signed install. Back up local app data before doing that. Do not uninstall yet.

## PR stack and boundaries

- PR #52: original Android startup/storage fix.
- PR #55: transport/security and stream fixes, stacked on #52.
- PR #56: black/violet UI redesign, stacked on #55.
- PR #57: public diagnostics hardening, precise-mode stability, Android signing, and production smoke checks; remains draft and stacked on #56.
- PR #53: separate Ghost Hand diagnostics-only foundation. It is not integrated into mainline and does not perform automatic patch application, test-gated repair, or publishing.

No PR has been merged to `main` by this work. Render production still runs the existing `main` deployment until the parent stack is reviewed and merged.

## Current release gates

1. Finish the current APK build and emulator launch smoke on the latest PR head.
2. Configure persistent Android signing before handing over an update-compatible APK.
3. After the stack is approved, deploy the backend changes and rerun the opt-in live precise multi-model smoke.
4. Keep Ghost Hand disabled until its repository access, durable storage, worker isolation, full regression gate, and approval flow are implemented.
