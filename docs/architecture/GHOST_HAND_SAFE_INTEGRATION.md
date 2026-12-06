# Ghost Hand: safe integration plan

## Current product boundary

The production product is the `main` branch. It owns the Android client under
`phone/`, the multi-model engine, Local Instant Brain, API authentication and
rate limiting, `/capabilities`, and SSE streaming at `/chat/stream`.

The Ghost Hand branch is a separate implementation line. It must be treated as
a source of selected modules, not merged wholesale into `main`.

## Phase 1: intent contract

This PR adds a dependency-free shared classifier at the repository root. It is
a tested foundation only: no production Android or backend code imports it yet,
and no Ghost Hand execution path is enabled by this PR.

Executable repair and feature intents require both a software scope and an
explicit NEXUS context. Generic programming requests about Python, Django,
Arduino, Photoshop, Gradle, or another third-party project must remain ordinary
chat unless the user clearly identifies NEXUS as the target.

The classifier deliberately distinguishes:

- `capability`: informational questions; never start diagnostics or patching;
- `confirmation`: exact `potwierdź plan_id: <hex>` syntax, checked before capability;
- `repair`: explicit NEXUS-scoped repair requests;
- `feature`: explicit NEXUS-scoped feature requests;
- `None`: ordinary conversation.

Generic words such as `bug`, `error`, `napraw`, and `nie działa` are not
sufficient by themselves. Everyday topics (a bicycle, relationship, car, recipe,
shopping list) must remain ordinary chat.

## Android packaging boundary

The current APK workflow stages `phone/main.py`, `phone/local_brain.py`,
`phone/appearance.py`, fonts, and image assets at the Buildozer source root.
The repository-root classifier is not imported by the phone client, and this PR
does not add a package/import assertion for it. Its presence in the checkout or
Buildozer source tree must not be treated as proof that the APK uses it.
The architecture must choose one canonical import path before Android/backend
integration; do not add a second implementation under `nexus_ui/`.

Markdown documentation is not part of the configured `source.include_exts`
set. APK contents must still be verified from the built artifact whenever the
packaging configuration changes.

## Phase 2: port Ghost Hand as a bounded feature

When the controller is ported, preserve all mainline contracts and controls:

1. Keep `backend.security` dependencies on every public chat endpoint.
2. Keep `/capabilities`, `/chat/stream`, the existing ChatRequest fields,
   `nexus_core.engine`, `nexus_core.local_brain`, and `phone/`.
3. Put Ghost Hand routing behind the same authentication and rate-limit
   dependencies. Capability questions must be answered from actual runtime
   capability state, not from a language-model guess.
4. Adapt patch generation to the mainline `NexusCore.answer(..., quality=...)`
   contract. Do not copy `preferred_model="auto"` calls without an adapter.
5. Keep repair execution disabled (dry-run only) until branch allowlisting,
   isolation, concurrency, storage durability, and least-privilege publishing
   have dedicated tests.
6. Never expose a repository-write token to the public chat process. Publishing
   should be a separate, restricted worker or a reviewed pull request.
7. A patch is not publishable until the full required regression suite and
   Android build pass. Syntax compilation alone is not a release gate.
8. Keep GitHub Actions and Render configuration unchanged during the code port.
   Deployment changes require a separate reviewed change.

## Explicit non-goals

This phase does not add a Ghost Hand endpoint, issue session tokens, create
worktrees, apply patches, push branches, change secrets, or deploy anything.
It establishes and tests the routing contract before executable functionality
is introduced.


## Verified port audit

The source-level blockers found in the Ghost Hand implementation are recorded in
[`docs/audits/GHOST_HAND_PORT_AUDIT_2026-12-06.md`](../audits/GHOST_HAND_PORT_AUDIT_2026-12-06.md).
Do not merge or deploy the legacy controller until those blockers have been
addressed and the full regression and Android build gates pass.
