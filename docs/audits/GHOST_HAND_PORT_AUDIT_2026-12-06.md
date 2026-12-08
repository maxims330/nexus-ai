# Ghost Hand port audit — 2026-12-06

## Scope and method

Read-only source audit of the Ghost Hand implementation at commit
`d5e6fd647b9f030ad37144ce8510044df1b53d15` against the production
`main` implementation at commit `2b061cb82134db08e3356db9ad57f56652084029`.
The audit inspected the Ghost Hand controller, chat integration, patch
generator, session manager, SQLite store, and the mainline backend security,
chat endpoint, and NEXUS CORE interface.

This document records source-level findings. It does not claim that a Render
deployment or a physical Android device was tested.

## Result

**Do not merge or deploy the Ghost Hand implementation as-is.** The current
mainline backend must remain authoritative. The Ghost Hand modules contain
useful building blocks, but the existing integration path has blockers that
would either prevent execution on main or weaken production security and
reliability.

## Confirmed blockers

### 1. Mainline is rejected as a base branch

In `nexus_ghost/controller.py`, `ALLOWED_BASE_BRANCHES` contains
`feature/nexus-ui-redesign-phase1` and `feature/nexus-models-ghost-hand`,
but not `main`. The production Render service is configured to run main.
Therefore, the controller's base-branch check rejects the production branch.

**Required fix:** explicitly design and test a mainline allowlist policy before
any controller is enabled. Do not merely add `main` without also validating
the checked-out commit and isolation behavior.

### 2. Patch generator calls the wrong NEXUS CORE interface

In `nexus_ghost/patch_generator.py`, both patch generation and diagnosis call
`core.answer(prompt, preferred_model="auto")`.

The mainline `NexusCore.answer` signature accepts `question` and keyword
arguments `context`, `instructions`, and `quality`; it does not accept
`preferred_model`. A direct port therefore fails with a keyword-argument
`TypeError`, which the patch generator currently catches and converts to
`None`. The user would see a generic inability to generate a patch.

**Required fix:** add and test a small adapter for the mainline interface.
Use a deliberate quality mode and pass diagnostics as untrusted context, not
as executable instructions. Keep the legacy interface out of the production
path unless separately tested.

### 3. Ghost Hand backend bypasses mainline API security controls

The Ghost Hand branch's `POST /chat` and `POST /ghost/session` routes do not
use the mainline `enforce_api_key` and `enforce_rate_limit` dependencies.
Session issuance has its own per-IP issuance throttle, but that is not a
substitute for the mainline API authentication and request rate limit.

The production mainline routes apply both dependencies to `/chat` and
`/chat/stream`.

**Required fix:** any new Ghost Hand route must be added to mainline behind the
same authentication and rate-limit dependencies. Session issuance must also
be protected and abuse-tested.

### 4. Session tokens have no expiry

`nexus_ghost/sessions.py` stores creation and last-use timestamps and supports
revocation, but validation checks only whether a token exists and is not
revoked. It does not enforce an expiry or inactivity timeout.

**Required fix:** define absolute and idle expiration, enforce both during
validation, add cleanup, and test expired, revoked, malformed, and replayed
tokens. Raw tokens must never enter logs or persistent controller state.

### 5. SQLite location is not proven durable on Render

`nexus_ghost/manager.py` defaults the database to
`scripts/reports/ghost_hand.db` unless `NEXUS_GHOST_DB_PATH` is set.
A path inside an ordinary service checkout is not proof of durable storage
across Render restarts or redeploys. The current workspace has no confirmed
persistent database service or mounted disk for this feature.

**Required fix:** do not enable stateful sessions until a durable storage
strategy is explicitly provisioned and verified. If durable storage is
unavailable, fail closed rather than silently using ephemeral SQLite.

### 6. Public chat process owns repository-write credentials

`GhostHandController.publish_worktree()` reads
`NEXUS_GITHUB_TOKEN` from the backend process environment and uses it to push
a branch. This couples a public request-serving process to repository write
authority. The old backend's status endpoint also exposes whether publishing
is configured.

**Required fix:** remove publishing from the public chat process. Use a
separate restricted worker or a reviewed GitHub App/Actions flow with
least-privilege permissions. Until then, keep the feature dry-run only and do
not configure a write token in the chat service.

### 7. The test gate is narrower than the release gate

`run_tests_in_worktree()` runs only files matching
`test_ghost_hand*.py` and compiles selected server packages. It does not run
the full backend, security, streaming, Local Brain, Android contract, or APK
build checks before `publish_worktree()` can push a branch.

**Required fix:** publication must be impossible unless the required full
regression workflow and Android build have passed for the exact candidate
commit. A local subset of tests is not a release gate.

### 8. Intent routing differs between old and new implementations

The old Ghost Hand controller uses broad substring triggers such as `bug`,
`error`, `nie działa`, and `crash`. The old backend has a separate
`_is_ghost_hand_intent` classifier. These are not the conservative
NEXUS-scoped contract added by PR #53.

**Required fix:** use one canonical classifier and one canonical import path.
Capability questions must remain informational. Generic third-party
programming requests and ordinary conversation must not start diagnostics.

## Safe implementation order

1. Keep PR #53 as the intent-contract foundation and keep it unmerged for now.
2. Add and test the mainline NEXUS CORE adapter.
3. Design the session lifecycle and durable storage gate before adding routes.
4. Port diagnostics and plan creation behind mainline authentication and rate
   limiting, with no patch application or publishing.
5. Add isolated worktree execution only after branch and filesystem invariants
   have dedicated tests.
6. Keep patch application dry-run until full regression and APK checks gate
   every candidate.
7. Move publishing to a separate least-privilege worker; never put a repository
   write token in the public chat process.
8. Enable the Android UI only after the backend contract is stable and the APK
   is verified to contain the intended client code.

## Explicit non-actions

This audit did not merge a PR, modify `main`, change Render configuration,
deploy a service, change secrets, create a GitHub token, or publish an APK.
