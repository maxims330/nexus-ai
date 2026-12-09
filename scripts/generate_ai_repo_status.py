#!/usr/bin/env python3
"""Write AI_REPO_STATUS.md from git and the GitHub API.

Missing credentials, empty lists, and API failures are different states.
This script does not run the unit tests and does not claim CI or device results.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "maxims330/nexus-ai")
OWNER, NAME = REPO.split("/", 1) if "/" in REPO else ("maxims330", "nexus-ai")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "AI_REPO_STATUS.md"


def run(cmd: list[str]) -> tuple[int, str, str]:
    try:
        completed = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)
    return completed.returncode, completed.stdout or "", completed.stderr or ""


def gh_api(path: str) -> tuple[str, object | None, str]:
    """Return (NO_TOKEN|OK|EMPTY|ERROR, payload, detail)."""
    if not TOKEN:
        return "NO_TOKEN", None, "GITHUB_TOKEN and GH_TOKEN are unset"
    request = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "nexus-ai-status-generator",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.loads(response.read().decode())
    except urllib.error.HTTPError as exc:
        return "ERROR", None, f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return "ERROR", None, "GitHub API request failed"
    if payload in ([], {}):
        return "EMPTY", payload, "API returned an empty payload"
    return "OK", payload, ""


def git_identity() -> tuple[str, str]:
    code, sha, err = run(["git", "rev-parse", "HEAD"])
    if code != 0 or not sha.strip():
        sha_text = f"UNKNOWN ({err.strip() or 'git rev-parse failed'})"
    else:
        sha_text = sha.strip()
    code, branch, err = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    if code != 0 or not branch.strip():
        branch_text = f"UNKNOWN ({err.strip() or 'git branch failed'})"
    else:
        branch_text = branch.strip()
    return sha_text, branch_text


def pull_requests() -> list[str]:
    status, payload, detail = gh_api(f"/repos/{OWNER}/{NAME}/pulls?state=open&per_page=20")
    if status == "NO_TOKEN":
        return [f"UNKNOWN — {detail}. This is not an empty pull-request list."]
    if status == "ERROR":
        return [f"ERROR — {detail}. Open pull requests were not read."]
    if status == "EMPTY" or payload == []:
        return ["EMPTY — the API returned no open pull requests."]
    if not isinstance(payload, list):
        return ["ERROR — pull request payload had an unexpected shape."]
    lines = []
    for item in payload:
        if not isinstance(item, dict):
            continue
        head = item.get("head") if isinstance(item.get("head"), dict) else {}
        base = item.get("base") if isinstance(item.get("base"), dict) else {}
        lines.append(
            f"- #{item.get('number')} {item.get('title')} "
            f"({head.get('sha', 'UNKNOWN')[:12]} on {head.get('ref')} → {base.get('ref')}) "
            f"draft={item.get('draft')} updated={item.get('updated_at')}"
        )
    return lines or ["ERROR — pull request payload contained no usable entries."]


def actions() -> list[str]:
    status, payload, detail = gh_api(f"/repos/{OWNER}/{NAME}/actions/runs?per_page=8")
    if status == "NO_TOKEN":
        return [f"UNKNOWN — {detail}. CI was not queried."]
    if status == "ERROR":
        return [f"ERROR — {detail}. CI status is unknown."]
    if not isinstance(payload, dict):
        return ["ERROR — Actions payload had an unexpected shape."]
    runs = payload.get("workflow_runs")
    if not isinstance(runs, list):
        return ["ERROR — workflow_runs missing."]
    if not runs:
        return ["EMPTY — the API returned no workflow runs."]
    lines = []
    for run in runs[:8]:
        if not isinstance(run, dict):
            continue
        conclusion = run.get("conclusion") or "NONE"
        mapped = {
            "success": "PASSED",
            "failure": "FAILED",
            "cancelled": "FAILED",
            "skipped": "NOT TESTED",
            "timed_out": "FAILED",
            "action_required": "BLOCKED",
        }.get(str(conclusion), "UNKNOWN")
        lines.append(
            f"- {mapped} | {run.get('name')} #{run.get('run_number')} "
            f"status={run.get('status')} conclusion={conclusion} "
            f"sha={str(run.get('head_sha') or '')[:12]} branch={run.get('head_branch')} "
            f"{run.get('html_url')}"
        )
    return lines


def main() -> int:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")
    sha, branch = git_identity()
    body = f"""# AI_REPO_STATUS.md

**Generated:** {generated}
**Commit SHA used for this report:** `{sha}`
**Branch:** `{branch}`
**Generator:** scripts/generate_ai_repo_status.py

Statuses used below mean only what they say. UNKNOWN is not PASSED and not an empty list.
Local files are not CI. A built APK is not an emulator test. An emulator boot is not a full UI test.

## Identity

- SHA: `{sha}`
- Branch: `{branch}`
- Generated: {generated}

## Open pull requests

{chr(10).join(pull_requests())}

## GitHub Actions

{chr(10).join(actions())}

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
"""
    OUT.write_text(body, encoding="utf-8")
    print(f"Wrote {OUT} for {sha}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
