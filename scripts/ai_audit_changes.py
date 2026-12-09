#!/usr/bin/env python3
"""Audit a computed git diff for collaboration safety.

This is a heuristic scanner. It does not prove a change is safe, and a clean
result is not a security review. It only inspects added and removed diff lines.

Exit codes:
  0  diff computed; no CRITICAL or HIGH findings (MEDIUM/LOW may still be listed)
  1  CRITICAL or HIGH finding
  3  the diff could not be computed (missing ref, git error, no base). Not a pass.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SECRET_PATTERNS = [
    re.compile(r"(?i)(api[_-]?key|secret|password|token|bearer)\s*[:=]\s*['\"][^'\"]{8,}['\"]"),
    re.compile(r"sk-[a-zA-Z0-9]{20,}"),
    re.compile(r"ghp_[a-zA-Z0-9]{20,}"),
    re.compile(r"github_pat_[A-Za-z0-9_]{20,}"),
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"xai-[A-Za-z0-9]{20,}"),
]

PLACEHOLDER_PATTERNS = [
    re.compile(r"(?i)\b(TODO|FIXME|XXX)\b"),
    re.compile(r"(?i)\b(?:not implemented|placeholder)\b"),
    re.compile(r"raise NotImplementedError"),
]

BARE_EXCEPT = re.compile(r"except\s*:")
SWALLOW = re.compile(r"except\s+Exception\s*:\s*(?:pass|\.\.\.)\s*$")
LOG_LEAK = re.compile(
    r"(?i)^\s*(print|logger\.|logging\.)\s*\(.{0,120}(api[_-]?key|authorization|bearer|secret|password)"
)
DANGEROUS_FILE = re.compile(
    r"(?i)(shutil\.rmtree\(\s*['\"]?/['\"]?|os\.remove\(\s*['\"]/|Path\(\s*['\"]/['\"]?\s*\)\.unlink)"
)
DANGEROUS_GIT = re.compile(
    r"(?i)(?:subprocess\.(?:run|call|Popen)|os\.system)\(.{0,120}git[^)]*(?:--force|reset\s+--hard|clean\s+-fd)"
)
AUTH_REMOVED = re.compile(r"enforce_api_key|enforce_rate_limit|enforce_dev_api_key|compare_digest")
TEST_WEAKENED = re.compile(r"(?i)pytest\.skip|unittest\.skip|@pytest\.mark\.skip")
ASSERT_REMOVED = re.compile(r"self\.assert|assert ")
AUTO_APPLY = re.compile(
    r"(?i)(?:subprocess\.(?:run|call|Popen)|os\.system)\(.{0,160}(?:git\s+push|gh\s+pr\s+merge)"
)
WORKFLOW_RISK = re.compile(r"pull_request_target|permissions:\s*write-all")
EXEC_RISK = re.compile(r"(?i)(?<!['\"])\b(eval|exec)\s*\(")

FAKE_SECRET = re.compile(r"(?i)(example|dummy|fake|placeholder|changeme|not-real|redacted)")


def _run(cmd: list[str]) -> tuple[int, str, str]:
    try:
        completed = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return 1, "", str(exc)
    return completed.returncode, completed.stdout or "", completed.stderr or ""


def resolve_base() -> tuple[str | None, str | None]:
    """Return (ref, error). Ref is origin/<base> after a fetch when possible."""
    base = os.environ.get("GITHUB_BASE_REF") or os.environ.get("AI_AUDIT_BASE") or "main"
    if not re.fullmatch(r"[A-Za-z0-9._/-]+", base):
        return None, "Refusing unsafe base ref name"
    code, _out, err = _run([
        "git", "fetch", "origin",
        f"refs/heads/{base}:refs/remotes/origin/{base}",
        "--depth=50",
    ])
    ref = f"origin/{base}"
    if code != 0:
        probe, _stdout, _stderr = _run(["git", "rev-parse", "--verify", ref])
        if probe != 0:
            return None, f"Cannot fetch or resolve {ref}: {err.strip() or 'git fetch failed'}"
    return ref, None


def compute_diff(base_ref: str) -> tuple[str | None, str | None]:
    code, out, err = _run(["git", "diff", "--no-ext-diff", f"{base_ref}...HEAD"])
    if code != 0:
        return None, f"git diff failed against {base_ref}: {err.strip() or 'no merge base or missing commit'}"
    return out, None


def _severity_for_added(path: str, content: str) -> list[tuple[str, str, str]]:
    findings: list[tuple[str, str, str]] = []
    in_test = "/tests/" in f"/{path}" or path.startswith("tests/")
    for pattern in SECRET_PATTERNS:
        if pattern.search(content) and not (in_test and FAKE_SECRET.search(content)):
            findings.append(("CRITICAL", "Possible secret in added line", "Remove it and use an env var or GitHub Secret."))
            break
    if LOG_LEAK.search(content):
        findings.append(("HIGH", "Possible secret written to logs", "Log only a redacted status, never the credential."))
    if DANGEROUS_FILE.search(content):
        findings.append(("CRITICAL", "Dangerous filesystem delete", "Do not delete from filesystem root or absolute paths."))
    if DANGEROUS_GIT.search(content):
        findings.append(("CRITICAL", "Dangerous git operation", "Do not force-push, hard-reset, or wipe the worktree from automation."))
    if path.endswith((".yml", ".yaml")) and WORKFLOW_RISK.search(content):
        findings.append(("CRITICAL", "Risky GitHub Actions permission or trigger", "Do not use pull_request_target with secrets or write-all."))
    if EXEC_RISK.search(content) and "ai_audit_changes.py" not in path:
        findings.append(("HIGH", "Dynamic code execution added", "Do not eval or exec untrusted text."))
    if SWALLOW.search(content.strip()) or BARE_EXCEPT.search(content):
        findings.append(("HIGH", "Exception swallowed", "Catch a specific error and surface a failed status."))
    if AUTO_APPLY.search(content) and path.startswith(("nexus_dev/", "scripts/", ".github/")):
        findings.append(("HIGH", "Change may publish or merge itself", "Diagnosis must stay separate from publish."))
    for pattern in PLACEHOLDER_PATTERNS:
        if "re.compile" in content:
            break
        if pattern.search(content) and not in_test:
            findings.append(("MEDIUM", "Unfinished marker", "Finish the function or mark the feature BLOCKED."))
            break
    if path.endswith(("requirements.txt", "requirements-dev.txt", "buildozer.spec", "render.yaml")):
        findings.append(("MEDIUM", "Dependency or deploy config changed", "Review the pin and confirm it is not a production deploy."))
    if in_test and TEST_WEAKENED.search(content):
        findings.append(("HIGH", "Test skip added", "Do not skip a test to obtain a green result."))
    return findings


def _severity_for_removed(path: str, content: str) -> list[tuple[str, str, str]]:
    findings: list[tuple[str, str, str]] = []
    if AUTH_REMOVED.search(content):
        findings.append(("HIGH", "Security check removed", "Do not drop auth, rate limit, or constant-time compare."))
    in_test = "/tests/" in f"/{path}" or path.startswith("tests/")
    if in_test and ASSERT_REMOVED.search(content):
        findings.append(("HIGH", "Assertion removed from a test", "Do not weaken tests to hide a failure."))
    return findings


def scan(diff: str) -> list[dict[str, object]]:
    findings: list[dict[str, object]] = []
    current_file = "?"
    line_no = 0
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:]
            line_no = 0
            continue
        if line.startswith("--- "):
            continue
        if line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            line_no = int(match.group(1)) - 1 if match else 0
            continue
        if line.startswith("+"):
            line_no += 1
            content = line[1:]
            for severity, issue, suggestion in _severity_for_added(current_file, content):
                findings.append({
                    "severity": severity,
                    "file": current_file,
                    "line": line_no,
                    "issue": issue,
                    "suggestion": suggestion,
                })
        elif line.startswith("-") and not line.startswith("---"):
            for severity, issue, suggestion in _severity_for_removed(current_file, line[1:]):
                findings.append({
                    "severity": severity,
                    "file": current_file,
                    "line": line_no,
                    "issue": issue,
                    "suggestion": suggestion,
                })
    return _drop_readded_guards(diff, findings)


def _drop_readded_guards(diff: str, findings: list[dict[str, object]]) -> list[dict[str, object]]:
    """A replaced import is not a removed guard if the same file adds the symbol back."""
    added: dict[str, str] = {}
    current = "?"
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current = line[6:]
            added.setdefault(current, "")
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added[current] = added.get(current, "") + line[1:] + "\n"
    kept = []
    for item in findings:
        if item["issue"] != "Security check removed":
            kept.append(item)
            continue
        text = added.get(str(item["file"]), "")
        if any(symbol in text for symbol in (
            "enforce_api_key",
            "enforce_rate_limit",
            "enforce_dev_api_key",
            "compare_digest",
        )):
            continue
        kept.append(item)
    return kept


def report(findings: list[dict[str, object]], *, error: str | None = None) -> int:
    if error:
        print("RESULT: ERROR")
        print(error)
        print("Audit did not run. This is not a pass.")
        return 3
    order = ["CRITICAL", "HIGH", "MEDIUM", "LOW", "INFO"]
    counts = {name: 0 for name in order}
    for item in findings:
        counts[str(item["severity"])] = counts.get(str(item["severity"]), 0) + 1
    print("AI audit findings:")
    if not findings:
        print("- none")
    for severity in order:
        group = [item for item in findings if item["severity"] == severity]
        for item in group:
            print(f"- [{severity}] {item['file']}:{item['line']} — {item['issue']}")
            print(f"  Suggestion: {item['suggestion']}")
    print(
        "COUNTS "
        + " ".join(f"{name}={counts[name]}" for name in order)
    )
    blocking = counts["CRITICAL"] + counts["HIGH"]
    if blocking:
        print("RESULT: FAIL")
        print("Limit: regex scan of diff lines only. It misses issues that are not on a changed line.")
        return 1
    if counts["MEDIUM"]:
        print("RESULT: REVIEW_REQUIRED")
        print("MEDIUM findings do not fail this process, but they must stay in the report.")
    else:
        print("RESULT: PASS")
    print("Limit: regex scan of diff lines only. It misses issues that are not on a changed line.")
    return 0


def main() -> int:
    base, error = resolve_base()
    if error or not base:
        return report([], error=error or "No base ref")
    diff, diff_error = compute_diff(base)
    if diff_error or diff is None:
        return report([], error=diff_error or "No diff")
    print(f"BASE: {base}")
    print(f"DIFF_BYTES: {len(diff.encode('utf-8'))}")
    return report(scan(diff))


if __name__ == "__main__":
    sys.exit(main())
