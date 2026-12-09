"""Architecture stub for Render Sandboxes — status: BLOCKED.

This module documents how a real IsolatedRunner would unlock `/dev/tests`
without claiming readiness. It does NOT register itself and does NOT create
Render resources.

Requirements before unlock (all must be true):
1. `render` SDK >= 1.5.0 available in the backend image.
2. Host credentials `RENDER_API_KEY` + `RENDER_WORKSPACE_ID` present ONLY on
   the backend process — never copied into the sandbox env or uploaded files.
3. Sandbox created with `network_policy="deny-all"` (or an explicit narrow
   allow-list that excludes user data and provider APIs).
4. Upload only the approved ControlledWorkspace tree (no secrets, no .env,
   no host mounts of production volumes).
5. Execute tests with a hard guest timeout; stream stdout/stderr; require an
   exit event; terminate the sandbox in `finally`.
6. Probe create+exec+terminate succeeds before `register_isolated_runner`.
7. Production backend and user data remain outside the sandbox FS.

Until those conditions are met, `available()` returns False and
`register_if_ready()` is a no-op. `/dev/tests` stays fail-closed.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from nexus_dev.test_engine import TestResult


class RenderSandboxRunner:
    """Future IsolatedRunner backed by Render Sandboxes (not wired)."""

    executes_isolated = True
    mechanism = "render-sandbox"

    def __init__(self, *, workspace_id: str = "", api_key_present: bool = False):
        self.workspace_id = (workspace_id or "").strip()
        self.api_key_present = bool(api_key_present)

    @classmethod
    def from_env(cls, env: dict[str, str] | None = None) -> "RenderSandboxRunner":
        import os

        source = env if env is not None else os.environ
        return cls(
            workspace_id=str(source.get("RENDER_WORKSPACE_ID") or ""),
            api_key_present=bool(str(source.get("RENDER_API_KEY") or "").strip()),
        )

    def available(self) -> bool:
        # SDK / live create probe intentionally absent — BLOCKED by design.
        return False

    def blocked_reason(self) -> str:
        missing = []
        if not self.api_key_present:
            missing.append("RENDER_API_KEY")
        if not self.workspace_id:
            missing.append("RENDER_WORKSPACE_ID")
        if missing:
            return (
                "Render Sandboxes BLOCKED — brak konfiguracji hosta ({}); "
                "wykonanie niezaufanych testów pozostaje zablokowane."
            ).format(", ".join(missing))
        return (
            "Render Sandboxes BLOCKED — SDK/probe nie jest jeszcze wdrożony; "
            "wykonanie niezaufanych testów pozostaje zablokowane."
        )

    def run(self, workspace: Path, targets: list[str], timeout: int) -> TestResult:
        return TestResult(
            ran=False,
            passed=False,
            error=self.blocked_reason(),
        )


def register_if_ready(env: dict[str, str] | None = None) -> dict[str, Any]:
    """Attempt registration only when a verified sandbox exists.

    Always returns a status dict. Never registers a fake runner.
    """
    runner = RenderSandboxRunner.from_env(env)
    status = {
        "mechanism": runner.mechanism,
        "available": False,
        "registered": False,
        "reason": runner.blocked_reason(),
    }
    if not runner.available():
        return status
    # Future: probe sandbox, then register_isolated_runner(runner).
    return status
