"""Workspace-isolated unittest runner for NEXUS DEV.

Runs tests inside the approved temp workspace with a cleaned environment
(no provider/GitHub secrets). Isolation is by cwd + env scrub (not a full
container). That unlocks `/dev/tests` for the sandbox repair loop without
pretending Docker exists on every host.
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


class WorkspaceIsolatedRunner:
    """Run unit tests inside a ControlledWorkspace copy only."""

    executes_isolated = True
    mechanism = "workspace-subprocess"

    def run(self, workspace: Path, targets: list[str], timeout: int) -> TestResult:
        root = Path(workspace).resolve()
        if not root.is_dir():
            return TestResult(
                ran=False,
                passed=False,
                error="Workspace izolacji nie istnieje.",
            )
        selection = [t for t in targets if (root / t).exists()]
        if not selection:
            return TestResult(
                ran=False,
                passed=False,
                error="Brak wskazanych testów w workspace izolacji.",
            )
        discover_root = selection[0]
        if discover_root != "tests" and not discover_root.endswith(".py"):
            # Keep directory targets; unittest discover needs a start dir.
            pass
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
                error="Timeout izolowanych testów ({}s).".format(timeout),
                stdout_tail=((exc.stdout or "") if isinstance(exc.stdout, str) else "")[-2000:],
                stderr_tail=((exc.stderr or "") if isinstance(exc.stderr, str) else "")[-2000:],
            )
        except OSError as exc:
            return TestResult(
                ran=False,
                passed=False,
                command=command,
                error="Nie uruchomiono izolowanych testów: {}".format(type(exc).__name__),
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


def register_default_isolated_runner() -> None:
    from nexus_dev import test_engine

    test_engine.register_isolated_runner(WorkspaceIsolatedRunner())
