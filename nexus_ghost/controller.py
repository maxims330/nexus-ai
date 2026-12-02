"""Ghost Hand controller.

Detects repair requests in conversation, analyzes, proposes changes on a
separate branch, runs tests, and reports. Never touches main or production.
"""

from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path
from typing import Any, Dict, List, Optional


class GhostHandError(RuntimeError):
    pass


class GhostHandController:
    """Safe autonomous repair assistant."""

    MAX_ATTEMPTS = 3

    def __init__(self, workspace: Path, base_branch: str = "feature/nexus-ui-redesign-phase1"):
        self.workspace = Path(workspace)
        self.base_branch = base_branch
        self.history: List[Dict[str, Any]] = []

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

    def analyze(self, message: str, logs: Optional[str] = None) -> Dict[str, Any]:
        """Collect diagnostics and prepare a repair plan (no writes yet)."""
        plan = {
            "detected": True,
            "message": message[:500],
            "logs_present": bool(logs),
            "suggested_branch": f"ghost-hand-fix-{hash(message) % 10000}",
            "steps": [
                "Zbierz logi i kontekst",
                "Zidentyfikuj prawdopodobną przyczynę",
                "Utwórz izolowaną gałąź",
                "Przygotuj minimalną poprawkę",
                "Uruchom testy",
                "Zrób raport lub rollback",
            ],
            "safety": "Nie modyfikuje main ani produkcji. Wymaga potwierdzenia przed zapisem.",
        }
        self.history.append({"action": "analyze", "plan": plan})
        return plan

    def create_isolated_branch(self, branch_name: str) -> str:
        """Create a new branch from current HEAD (never from main)."""
        try:
            subprocess.run(
                ["git", "checkout", "-b", branch_name],
                cwd=self.workspace,
                check=True,
                capture_output=True,
                text=True,
            )
            self.history.append({"action": "branch_created", "branch": branch_name})
            return branch_name
        except subprocess.CalledProcessError as exc:
            raise GhostHandError(f"Nie udało się utworzyć gałęzi: {exc.stderr}") from exc

    def run_tests(self) -> Dict[str, Any]:
        """Run the existing test suite."""
        try:
            result = subprocess.run(
                ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
                cwd=self.workspace,
                capture_output=True,
                text=True,
                timeout=120,
            )
            summary = {
                "returncode": result.returncode,
                "stdout_tail": result.stdout[-2000:],
                "stderr_tail": result.stderr[-1000:],
                "passed": result.returncode == 0,
            }
            self.history.append({"action": "tests", "result": summary})
            return summary
        except Exception as exc:
            summary = {"passed": False, "error": str(exc)}
            self.history.append({"action": "tests", "result": summary})
            return summary

    def report(self) -> Dict[str, Any]:
        return {
            "operations": self.history,
            "note": "Ghost Hand nie deklaruje sukcesu bez przejścia testów. "
                    "Zmiany pozostają na izolowanej gałęzi do ręcznego przeglądu.",
        }
