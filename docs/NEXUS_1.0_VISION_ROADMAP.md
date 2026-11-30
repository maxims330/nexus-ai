# NEXUS AI 1.0 Vision — phased roadmap

This document records an honest delivery plan. The full vision (Multi-Brain, Code Lab, GitHub self-repair, voice agent, offline models, etc.) cannot be completed and verified in a single change set without infrastructure, API keys, sandboxing, and device testing.

## Phase 0 — Foundation (in progress on `fix/nexus-complete-overhaul`)

- Modular `nexus_ui` package (not split `.txt` exec)
- Live themes via Kivy `ListProperty` (MINT, REACTOR, OBSIDIAN, EMBER, PHANTOM)
- Left settings drawer + send guard
- HTTPS-only backend URL validation (no `verify=False`)
- Backend probe + graceful `/models` 404 handling
- Dark presplash color in Buildozer
- Version 0.4.0 packaging

**Blocker for chat on production:** Render service still serves an older API (`/models` returns 404; `/health` lacks `core_ready`). App handles this, but full model list and CORE status require backend redeploy of current code with provider env keys.

## Phase 1 — Stable mobile chat + backend contract

- Complete remaining UI modules on GitHub (`kv_layout`, full integration tests)
- Green APK build artifact
- Deploy backend branch that exposes `/health` extras and `/models`
- Device test: keyboard, theme persistence, multi-send, offline errors

## Phase 2 — Free models catalog + router

- Backend: OpenRouter model discovery with free/paid flags (never mark paid as free)
- Categories + search + preferred model memory
- Automatic fallback to `openrouter/free` when primary fails
- Client UI for catalog (search, category filters)

## Phase 3 — Multi-Brain + verifier

- Extend existing NEXUS CORE multi-provider synthesis paths
- Modes: 1 / 2 / 3 models + advanced
- Independent verifier module with confidence score (not truth guarantee)

## Phase 4 — Agent + Code Lab (sandbox required)

- Isolated execution environment (no unrestricted phone FS/network)
- Project spaces with separate memory/files
- Code edit/test loop with user approval gates

## Phase 5 — GitHub integration + self-repair

- OAuth / GitHub App (tokens never in APK or git)
- Branch-only writes, PR for merge, no auto-merge to `main`
- Actions log analysis helpers

## Phase 6 — Voice, automations, offline

- Explicit mic permission UX
- Scheduled jobs with kill switch
- Optional Ollama/local models only where hardware allows

## Non-negotiables

- No fake buttons / no mock agent success
- No SSL verification disabled
- No secrets in client or repo
- User approval before merge, deploy, irreversible data ops
- Do not mark device tests passed without a device/emulator run
