"""Host subprocess helper for NEXUS DEV — NOT a security sandbox.

IMPORTANT — FAIL-CLOSED:

`subprocess.run()` with a cleaned env and cwd inside a temp workspace is
filesystem convenience only. It runs as the same OS user as the backend,
with the same network and host filesystem. That is NOT security isolation.

This module therefore MUST NOT register itself as an IsolatedRunner.
`WorkspaceSubprocessRunner.executes_isolated` is False, and
`register_default_isolated_runner()` is a no-op that refuses registration.

Real unlock requires a separate runner that executes inside a container or
system sandbox (e.g. Render Sandboxes) with network cut off. See
`nexus_dev/render_sandbox_runner.py` (architecture stub, BLOCKED until
credentials and integration exist).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from nexus_dev.test_engine import TestResult


_SECRET_MARKERS = (
    "API_KEY",
    "TOKEN",
    "SECRET",
    "PASSWORD",
    "CREDENTIAL",
    "AUTH",
    "DATABASE_URL",
    "REDIS_URL",
    "POSTGRES_URL",
    "CONNECTION_STRING",
    "DSN",
    "NEXUS_GITHUB",
    "NEXUS_GHOST_DB",
    "NEXUS_FREE_MODELS",
    "NEXUS_MODELS",
    "CLOUDFLARE",
    "GROQ",
    "OPENROUTER",
    "RENDER_API_KEY",
)


def _scrubbed_env() -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for key, value in os.environ.items():
        upper = key.upper()
        if any(marker in upper for marker in _SECRET_MARKERS):
            continue
        if upper in {
            "PYTHONPATH",
            "PYTHONHOME",
            "PYTHONSTARTUP",
            "PYTHONINSPECT",
            "LD_PRELOAD",
            "HTTP_PROXY",
            "HTTPS_PROXY",
            "ALL_PROXY",
        }:
            continue
        cleaned[key] = value
    cleaned["PYTHONDONTWRITEBYTECODE"] = "1"
    return cleaned


class WorkspaceSubprocessRunner:
    """Run unit tests via host subprocess — NOT security isolation.

    Kept for local developer tooling and red-team tests that prove the
    registration gate rejects this class. Production lifespan must never
    register it.
    """

    executes_isolated = False
    mechanism = "workspace-subprocess"

    def run(self, workspace: Path, targets: list[str], timeout: int) -> TestResult:
        root = Path(workspace).resolve()
        if not root.is_dir():
            return TestResult(
                ran=False,
                passed=False,
                error="Workspace nie istnieje.",
            )
        selection = [t for t in targets if (root / t).exists()]
        if not selection:
            return TestResult(
                ran=False,
                passed=False,
                error="Brak wskazanych testów w workspace.",
            )
        command = [sys.executable, "-m", "unittest", "discover", "-s", "tests", "-v"]
        if len(selection) == 1 and selection[0].endswith(".py"):
            module = selection[0].replace("/", ".").removesuffix(".py")
            command = [sys.executable, "-m", "unittest", module, "-v"]
        try:
            completed = subprocess.run(
                command,
                cwd=str(root),
                capture_output=True,
                text=True,
                timeout=max(30, int(timeout)),
                env=_scrubbed_env(),
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            return TestResult(
                ran=True,
                passed=False,
                command=command,
                timed_out=True,
                error="Timeout testów ({}s).".format(timeout),
                stdout_tail=((exc.stdout or "") if isinstance(exc.stdout, str) else "")[-2000:],
                stderr_tail=((exc.stderr or "") if isinstance(exc.stderr, str) else "")[-2000:],
            )
        except OSError as exc:
            return TestResult(
                ran=False,
                passed=False,
                command=command,
                error="Nie uruchomiono testów: {}".format(type(exc).__name__),
            )
        return TestResult(
            ran=True,
            passed=completed.returncode == 0,
            command=command,
            returncode=completed.returncode,
            stdout_tail=(completed.stdout or "")[-3000:],
            stderr_tail=(completed.stderr or "")[-3000:],
            error="" if completed.returncode == 0 else (completed.stderr or completed.stdout or "")[-2000:],
        )


# Back-compat alias — old name must not imply isolation.
WorkspaceIsolatedRunner = WorkspaceSubprocessRunner


def register_default_isolated_runner() -> bool:
    """Refuse to register the host subprocess helper as an IsolatedRunner.

    Returns False always. Kept so lifespan/call sites can invoke a single
    entry point without unlocking untrusted execution.
    """
    return False
