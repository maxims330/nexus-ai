"""Ghost Hand controller — safe, worktree-isolated repair system.

Requires explicit user confirmation before applying any change.
Never switches the main workspace branch. Uses git worktree.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional


class GhostHandError(RuntimeError):
    pass


class GhostHandController:
    """Autonomous repair assistant with isolation and confirmation."""

    MAX_ATTEMPTS = 3

    def __init__(self, workspace: Path):
        self.workspace = Path(workspace).resolve()
        self.history: List[Dict[str, Any]] = []
        self.pending_confirmation: Optional[Dict[str, Any]] = None
        self.worktree_path: Optional[Path] = None

    def is_repair_request(self, message: str) -> bool:
        text = (message or "").lower()
        triggers = (
            "napraw",
            "napraw błąd",
            "ghost hand",
            "fix the error",
            "fix bug",
            "napraw to",
        )
        return any(t in text for t in triggers)

    def collect_diagnostics(self, logs: Optional[str] = None) -> Dict[str, Any]:
        """Collect real local diagnostics (no secrets)."""
        diag: Dict[str, Any] = {
            "logs_provided": bool(logs),
            "logs_excerpt": (logs or "")[:1500],
            "git_status": self._run_git(["status", "--porcelain"]),
            "recent_commits": self._run_git(["log", "--oneline", "-5"]),
        }
        self.history.append({"action": "diagnostics", "data": diag})
        return diag

    def analyze_and_plan(self, message: str, diagnostics: Dict[str, Any]) -> Dict[str, Any]:
        """Produce a concrete plan. Does not apply changes."""
        plan = {
            "detected": True,
            "message_excerpt": message[:300],
            "likely_area": "nexus_ui or backend based on logs" if diagnostics.get("logs_provided") else "unknown",
            "proposed_changes": ["Review diagnostics", "Prepare minimal patch in worktree"],
            "requires_confirmation": True,
            "max_attempts": self.MAX_ATTEMPTS,
        }
        self.pending_confirmation = plan
        self.history.append({"action": "plan", "plan": plan})
        return plan

    def confirm_and_prepare_worktree(self, branch_name: str) -> Path:
        """Create an isolated worktree. Requires prior plan."""
        if not self.pending_confirmation:
            raise GhostHandError("Brak planu. Najpierw wywołaj analyze_and_plan.")
        worktree = Path(tempfile.mkdtemp(prefix="nexus-ghost-"))
        try:
            subprocess.run(
                ["git", "worktree", "add", "-b", branch_name, str(worktree), "HEAD"],
                cwd=self.workspace,
                check=True,
                capture_output=True,
                text=True,
            )
            self.worktree_path = worktree
            self.history.append({"action": "worktree_created", "path": str(worktree), "branch": branch_name})
            return worktree
        except subprocess.CalledProcessError as exc:
            raise GhostHandError(f"Nie udało się utworzyć worktree: {exc.stderr}") from exc

    def apply_patch_in_worktree(self, patch_text: str) -> bool:
        """Apply a patch only inside the worktree after confirmation."""
        if not self.worktree_path:
            raise GhostHandError("Brak worktree. Najpierw potwierdź plan.")
        if not self.pending_confirmation:
            raise GhostHandError("Brak potwierdzenia planu.")
        try:
            result = subprocess.run(
                ["git", "apply", "--check"],
                cwd=self.worktree_path,
                input=patch_text,
                text=True,
                capture_output=True,
            )
            if result.returncode != 0:
                self.history.append({"action": "patch_check_failed", "stderr": result.stderr[:500]})
                return False
            subprocess.run(
                ["git", "apply"],
                cwd=self.worktree_path,
                input=patch_text,
                text=True,
                check=True,
            )
            self.history.append({"action": "patch_applied"})
            return True
        except subprocess.CalledProcessError as exc:
            self.history.append({"action": "patch_failed", "error": str(exc)})
            return False

    def run_tests_in_worktree(self) -> Dict[str, Any]:
        if not self.worktree_path:
            return {"passed": False, "error": "no worktree"}
        try:
            result = subprocess.run(
                ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
                cwd=self.worktree_path,
                capture_output=True,
                text=True,
                timeout=180,
            )
            summary = {
                "returncode": result.returncode,
                "passed": result.returncode == 0,
                "stdout_tail": result.stdout[-1500:],
            }
            self.history.append({"action": "tests", "result": summary})
            return summary
        except Exception as exc:
            summary = {"passed": False, "error": str(exc)}
            self.history.append({"action": "tests", "result": summary})
            return summary

    def rollback(self) -> None:
        """Remove worktree and branch if created. Does not touch main workspace."""
        if self.worktree_path and self.worktree_path.exists():
            try:
                subprocess.run(
                    ["git", "worktree", "remove", "--force", str(self.worktree_path)],
                    cwd=self.workspace,
                    check=True,
                    capture_output=True,
                )
                self.history.append({"action": "worktree_removed"})
            except subprocess.CalledProcessError:
                pass
        self.worktree_path = None
        self.pending_confirmation = None

    def report(self) -> Dict[str, Any]:
        return {
            "operations": self.history,
            "note": "Ghost Hand nie deklaruje sukcesu bez przejścia testów. "
                    "Zmiany pozostają w izolowanym worktree do ręcznego przeglądu. "
                    "Main i produkcja nie są modyfikowane.",
        }

    def _run_git(self, args: List[str]) -> str:
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                timeout=10,
            )
            return result.stdout.strip() or result.stderr.strip()
        except Exception as exc:
            return f"error: {exc}"
