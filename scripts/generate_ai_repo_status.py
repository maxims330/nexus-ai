#!/usr/bin/env python3
"""Generate AI_REPO_STATUS.md from real GitHub data and local checks.

Uses GITHUB_TOKEN if available (Actions). Never prints secrets.
Marks unavailable data as UNKNOWN.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = os.environ.get("GITHUB_REPOSITORY", "maxims330/nexus-ai")
OWNER, NAME = REPO.split("/", 1) if "/" in REPO else ("maxims330", "nexus-ai")
TOKEN = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "AI_REPO_STATUS.md"


def run(cmd: list[str], cwd: Path | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, cwd=cwd or ROOT, capture_output=True, text=True, timeout=60)
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, str(e)


def gh_api(path: str) -> dict | list | None:
    if not TOKEN:
        return None
    import urllib.request
    req = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "nexus-ai-status-generator",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except Exception:
        return None


def section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}\n\n"


def main() -> int:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    sha = "UNKNOWN"
    branch = "UNKNOWN"
    code, out = run(["git", "rev-parse", "HEAD"])
    if code == 0:
        sha = out.strip()
    code, out = run(["git", "rev-parse", "--abbrev-ref", "HEAD"])
    if code == 0:
        branch = out.strip()

    # Open PRs
    prs = gh_api(f"/repos/{OWNER}/{NAME}/pulls?state=open&per_page=20") or []
    pr_lines = []
    if isinstance(prs, list):
        for pr in prs:
            pr_lines.append(
                f"- #{pr.get('number')} {pr.get('title')} "
                f"({pr.get('head', {}).get('ref')} → {pr.get('base', {}).get('ref')}) "
                f"draft={pr.get('draft')}"
            )
    else:
        pr_lines = ["UNKNOWN (no token or API error)"]

    # Actions recent
    runs = gh_api(f"/repos/{OWNER}/{NAME}/actions/runs?per_page=5") or {}
    run_lines = []
    if isinstance(runs, dict) and "workflow_runs" in runs:
        for r in runs["workflow_runs"][:5]:
            run_lines.append(
                f"- {r.get('name')} #{r.get('run_number')} {r.get('status')}/{r.get('conclusion')} "
                f"on {r.get('head_branch')} ({r.get('html_url')})"
            )
    else:
        run_lines = ["UNKNOWN"]

    # Local test attempt (lightweight)
    test_status = "UNKNOWN"
    code, out = run(["python", "-m", "unittest", "discover", "-s", "tests", "-v"], cwd=ROOT)
    if code == 0:
        test_status = "PASSED (local discover)"
    elif "No module named" in out or code != 0:
        test_status = f"FAILED or incomplete (exit {code}). See CI for authoritative results."

    body = f"""# AI_REPO_STATUS.md

**Generated:** {now}  
**Source:** scripts/generate_ai_repo_status.py  
**Note:** Data from GitHub API when GITHUB_TOKEN present; otherwise UNKNOWN. No secrets included.

"""
    body += section("Current commit", f"- SHA: `{sha}`\n- Branch: `{branch}`")
    body += section("Open Pull Requests", "\n".join(pr_lines) or "None or UNKNOWN")
    body += section("Recent GitHub Actions", "\n".join(run_lines) or "UNKNOWN")
    body += section("Local unit tests (this run)", test_status)
    body += section("APK build status", "UNKNOWN (check Actions build-apk workflow)")
    body += section("Emulator tests", "UNKNOWN / PARTIALLY TESTED (no automatic boot in standard CI)")
    body += section("Detected issues / known problems", """- Full Ghost Hand live execution: BLOCKED (requires isolated runner)
- Emulator full smoke: PARTIALLY TESTED
- Free-tier quota / provider cooldowns: runtime
- Do not merge without green checks
""")
    body += section("Blocked / unfinished features", """- Autonomous Ghost Hand repair loop: BLOCKED
- Live Render sandbox execution: BLOCKED
- Full CI emulator boot: NOT IMPLEMENTED
""")
    body += section("Recent significant changes", "See git log and open PRs #71/#72/#73 stack (everyday tools + diagnostics + safe snapshots).")

    OUT.write_text(body, encoding="utf-8")
    print(f"Wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
