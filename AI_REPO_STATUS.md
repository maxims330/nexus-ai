# AI_REPO_STATUS.md

**Generated:** 2026-12-09 11:43:42 UTC
**Commit SHA used for this report:** `45570d954314ebff3920c3418fb938122ecba474`
**Branch:** `fix/nexus-audit-repair-2026-12-09`
**Generator:** scripts/generate_ai_repo_status.py

Statuses used below mean only what they say. UNKNOWN is not PASSED and not an empty list.
Local files are not CI. A built APK is not an emulator test. An emulator boot is not a full UI test.

## Identity

- SHA: `45570d954314ebff3920c3418fb938122ecba474`
- Branch: `fix/nexus-audit-repair-2026-12-09`
- Generated: 2026-12-09 11:43:42 UTC

## Open pull requests

- #73 NEXUS DEV: safe project snapshots and protected diagnostics API (082243accbc5 on feature/nexus-safe-autorepair → fix/nexus-0.4.0-data-provider-diagnostics) draft=True updated=2026-12-09T08:02:06Z
- #72 Protect notes data and report skipped model providers (4c2a1d38a2d5 on fix/nexus-0.4.0-data-provider-diagnostics → cursor/everyday-0.4.0-3847) draft=False updated=2026-12-09T07:19:30Z
- #71 NEXUS 0.4.0: everyday tools + notes/alarms/chips/share (de67a63aedfc on cursor/everyday-0.4.0-3847 → main) draft=False updated=2026-12-09T07:17:36Z
- #53 Add safe Ghost Hand intent foundation (3e992273b3d2 on integration/ghost-hand-safe-foundation → main) draft=True updated=2026-12-06T13:43:50Z

## GitHub Actions

- PASSED | Keep-warm NEXUS backend #71 status=completed conclusion=success sha=cabf53b0ac63 branch=main https://github.com/maxims330/nexus-ai/actions/runs/48281698898
- PASSED | Keep-warm NEXUS backend #70 status=completed conclusion=success sha=cabf53b0ac63 branch=main https://github.com/maxims330/nexus-ai/actions/runs/48263990508
- PASSED | NEXUS CORE tests #418 status=completed conclusion=success sha=082243accbc5 branch=feature/nexus-safe-autorepair https://github.com/maxims330/nexus-ai/actions/runs/48256944404
- PASSED | NEXUS CORE tests #417 status=completed conclusion=success sha=b8dba3d14a79 branch=feature/nexus-safe-autorepair https://github.com/maxims330/nexus-ai/actions/runs/48256903642
- PASSED | NEXUS CORE tests #416 status=completed conclusion=success sha=960a52cf95a5 branch=feature/nexus-safe-autorepair https://github.com/maxims330/nexus-ai/actions/runs/48256881795
- PASSED | NEXUS CORE tests #415 status=completed conclusion=success sha=f3ff3829ae0a branch=feature/nexus-safe-autorepair https://github.com/maxims330/nexus-ai/actions/runs/48256852295
- PASSED | NEXUS CORE tests #414 status=completed conclusion=success sha=74cbeae486c1 branch=feature/nexus-safe-autorepair https://github.com/maxims330/nexus-ai/actions/runs/48256834171
- PASSED | NEXUS CORE tests #413 status=completed conclusion=success sha=eff59341e6ec branch=feature/nexus-safe-autorepair https://github.com/maxims330/nexus-ai/actions/runs/48256814010

## Tests

- LOCAL_UNIT: NOT TESTED by this generator. Run `python -m unittest discover -s tests` separately.
- CI: see GitHub Actions above. A missing token is UNKNOWN, not PASSED.
- SKIPPED: not counted here. Read the workflow log before claiming a skip count.

## Android and device

- APK_BUILD: UNKNOWN unless a Build NEXUS AI APK run above is PASSED or FAILED for this SHA.
- APK_ON_DEVICE: NOT TESTED. A successful APK artifact is not a phone test.
- EMULATOR_BOOT: NOT TESTED by this generator.
- EMULATOR_INTERACTION: NOT TESTED. Do not treat a boot as a full interaction test.

## Autorepair

- DIAGNOSIS: PARTIALLY TESTED by unit tests where those tests were actually run.
- ISOLATED_RUNNER: BLOCKED unless a runner is registered in-process. An environment variable does not unlock it.
- ROLLBACK: PARTIALLY TESTED only by the workspace snapshot tests, not on a device.
- AUTO_PUBLISH: BLOCKED. This repository does not auto-merge or deploy from the audit workflow.

## Limits

- No secrets are printed.
- This file is a snapshot at the timestamp above. Do not reuse an older SHA as if it were current.
