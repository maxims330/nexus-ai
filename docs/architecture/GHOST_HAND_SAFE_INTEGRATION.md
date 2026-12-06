# Ghost Hand: safe integration plan

## Current product boundary

The production product is the `main` branch. It owns the Android client under
`phone/`, the multi-model engine, Local Instant Brain, API authentication and
rate limiting, `/capabilities`, and SSE streaming at `/chat/stream`.

The Ghost Hand branch is a separate implementation line. It must be treated as
a source of selected modules, not merged wholesale into `main`.

## Phase 1: intent contract

This PR adds a dependency-free shared classifier at the repository root so both
the Android package and backend can import the same code in a later integration.
It deliberately distinguishes:

- `capability`: informational questions; never start diagnostics or patching;
- `confirmation`: exact `potwierdź plan_id: <hex>` syntax;
- `repair`: explicit software-scoped repair requests;
- `feature`: explicit software-scoped feature requests;
- `None`: ordinary conversation.

Generic words such as `bug`, `error`, `napraw`, and `nie działa` are not
sufficient by themselves. Everyday topics (a bicycle, relationship, car, recipe,
shopping list) must remain ordinary chat.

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
