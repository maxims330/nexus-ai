# NEXUS AI status (2.0 track)

## Verified on PR #30 (`d9d01f8`)

- Unit tests CI: SUCCESS (`47587397017`)
- APK build CI: SUCCESS (`47587204664` cancelled by newer run; `47587397042` SUCCESS)
- APK artifact downloaded and inspected: `nexusai-0.1.0-arm64-v8a-debug.apk` (~21 MB), no `backend/`/`nexus_core/` leakage

## Verified on PR #31 (`8a1a063`)

- Unit tests CI: SUCCESS (`47588917071`)
- APK build CI: SUCCESS (`47588917066`)
- APK artifact: `nexusai-0.2.1-arm64-v8a-debug.apk` (~21 MB), no `backend/`/`nexus_core/` leakage in package listing

## Audit findings after user dual-icon report (fixed in 0.2.2)

- Root cause of two icons: package ID changed `org.example.nexusai` → `app.nexusai.nexusai` (separate apps)
- Gray icon/splash: Buildozer defaults (Kivy logo + “Loading...”) — no `icon.filename` / `presplash.filename`
- “Update” without visible change: 0.2.1 updated `app.nexusai.nexusai`, while the original launcher stayed on `org.example.nexusai`
- `cp -an` in APK workflow is no-clobber: proven to keep stale files when root already has them; replaced with `cp -f phone/main.py`
- Canonical client source is now `phone/`; ZIP is synced via `scripts/sync_phone_zip.py --check`

## Integrated on NEXUS 2.0 branch

- Multi-model parallel calls with local quality scoring and optional synthesis skip
- Provider circuit breaker (process-local)
- Controlled history budgeting
- Optional API key auth + rate limit (key-aware; X-Forwarded-For only if `NEXUS_TRUST_PROXY=1`)
- Ghost Hand STAGE 1 diagnostics (read-only; no patch/publish/shell)
- Android UI: black/deep-crimson theme, splash mark animation, multi-conversation history
- Emulator cleartext limited via `network_security_config` (not global HTTP)
- Grok API explicitly not enabled (no free API tier)

## Added after approval (streaming + diagnostics depth)

- Backend `POST /chat/stream` SSE (`status` / `delta` / `final`) sharing pipeline with classic `/chat`
- Android client prefers `/chat/stream`, falls back to `/chat` on 404/405/network
- Ghost diagnostics lists provider inventory (names/models + key presence, no secret values)
- Phone ZIP / Buildozer version `0.2.1`

## Not claimed without device proof

- Emulator/device install + live chat against Render
- Full Ghost Hand AutoRepair (feature branch only)
- Progressive on-screen typing of delta chunks (status updates only for now)


## UI 0.3.0 dark cyberpunk (branch cursor/nexus-cyberpunk-ui-3847)

- Palette: #050507 / #A855F7 / #00E5FF
- HUD chat: ONLINE from /health, collapsible models, avatar states, cancel generation
- Splash scan + init status; settings: reduce_animations, diagnostics
