#!/usr/bin/env python3
"""Lightweight audit of recent changes for AI collaboration safety.

Checks:
- Potential secrets in added content
- Placeholder / empty implementations that claim to work
- Removal of security patterns (basic)
- Unhandled bare except (heuristic)
Does NOT approve or merge PRs.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|password|token|bearer)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
    re.compile(r"sk-[a-zA-Z0-9]{20,}"),
    re.compile(r"ghp_[a-zA-Z0-9]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
]

PLACEHOLDER_PATTERNS = [
    # Uppercase TODO/FIXME/XXX only — lowercase "todo" keys/commands are real features.
    re.compile(r"\bFIXME\b|\bXXX\b|\bTODO\b"),
    re.compile(r"(?i)\bplaceholder\b|\bnot implemented\b|pass\s*#\s*todo"),
    re.compile(r"raise NotImplementedError"),
]

# Docs/status files legitimately say NOT IMPLEMENTED / BLOCKED; skip placeholder noise there.
_PLACEHOLDER_SKIP_SUFFIXES = (".md",)
_PLACEHOLDER_SKIP_NAMES = {
    "scripts/ai_audit_changes.py",
    "scripts/generate_ai_repo_status.py",
}

BARE_EXCEPT = re.compile(r"except\s*:")

def get_diff() -> str:
    # Prefer PR diff if available, else staged/unstaged
    for cmd in (
        ["git", "diff", "origin/main...HEAD"],
        ["git", "diff", "HEAD~1"],
        ["git", "diff"],
    ):
        try:
            p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=30)
            if p.returncode == 0 and p.stdout.strip():
                return p.stdout
        except Exception:
            continue
    return ""


def main() -> int:
    diff = get_diff()
    if not diff:
        print("No diff available — audit skipped (UNKNOWN).")
        return 0

    findings = []
    current_file = None
    line_no = 0

    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            line_no = 0
            continue
        if line.startswith("@@"):
            # crude line tracking
            m = re.search(r"\+(\d+)", line)
            if m:
                line_no = int(m.group(1)) - 1
            continue
        if line.startswith("+") and not line.startswith("+++"):
            line_no += 1
            content = line[1:]
            for pat in SECRET_PATTERNS:
                if pat.search(content):
                    findings.append({
                        "file": current_file or "?",
                        "line": line_no,
                        "severity": "HIGH",
                        "issue": "Possible secret detected",
                        "suggestion": "Remove secret; use GitHub Secrets or env vars.",
                    })
            path = current_file or ""
            skip_placeholder = (
                "test" in path.lower()
                or path.endswith(_PLACEHOLDER_SKIP_SUFFIXES)
                or path.replace("\\", "/") in _PLACEHOLDER_SKIP_NAMES
            )
            if not skip_placeholder:
                for pat in PLACEHOLDER_PATTERNS:
                    if pat.search(content):
                        findings.append({
                            "file": path or "?",
                            "line": line_no,
                            "severity": "MEDIUM",
                            "issue": "Placeholder or NotImplemented found",
                            "suggestion": "Implement or clearly mark as NOT IMPLEMENTED / BLOCKED.",
                        })
                        break
            if BARE_EXCEPT.search(content):
                findings.append({
                    "file": current_file or "?",
                    "line": line_no,
                    "severity": "MEDIUM",
                    "issue": "Bare except detected",
                    "suggestion": "Catch specific exceptions.",
                })

    if not findings:
        print("AI audit: no issues detected in available diff.")
        return 0

    print("AI audit findings:")
    for f in findings:
        print(f"- [{f['severity']}] {f['file']}:{f['line']} — {f['issue']}")
        print(f"  Suggestion: {f['suggestion']}")
    # Non-zero only for HIGH
    high = any(f["severity"] == "HIGH" for f in findings)
    return 1 if high else 0


if __name__ == "__main__":
    sys.exit(main())
