"""Ghost Hand controller with persistent session state.

State (plan, confirmation, attempts, history) is stored in SQLite
and survives process restarts. Confirmation is bound to session_id + plan_id.
"""

from __future__ import annotations

import os
import subprocess
import tempfile
import re
import uuid
from pathlib import Path
from typing import Any, Dict, List, Optional

from nexus_ghost.store import GhostHandStore


class GhostHandError(RuntimeError):
    pass


class GhostHandController:
    """Safe repair assistant with confirmation, isolation and persistent attempts."""

    MAX_ATTEMPTS = 3
    ALLOWED_BASE_BRANCHES = {
        "feature/nexus-ui-redesign-phase1",
        "feature/nexus-models-ghost-hand",
    }

    def __init__(self, workspace: Path, session_id: str, store: GhostHandStore):
        self.workspace = Path(workspace).resolve()
        self.session_id = session_id
        self.store = store
        self._load_state()

    def _load_state(self) -> None:
        data = self.store.load(self.session_id)
        self.attempts: int = data["attempts"]
        self.pending_plan: Optional[Dict[str, Any]] = data["pending_plan"]
        self.confirmed_plan_id: Optional[str] = data["confirmed_plan_id"]
        self.history: List[Dict[str, Any]] = data["history"]
        op = data.get("operation") or {}
        self.current_operation_id: Optional[str] = op.get("operation_id")
        self.worktree_path: Optional[Path] = (
            Path(op["worktree_path"]) if op.get("worktree_path") else None)
        self.worktree_branch: Optional[str] = op.get("branch")
        self.base_commit: Optional[str] = op.get("base_commit")
        self.operation_status: str = op.get("status", "none")
        self.patch_applied_this_operation: bool = bool(op.get("patch_applied"))

    def _save_state(self) -> None:
        operation = {
            "operation_id": getattr(self, "current_operation_id", None),
            "worktree_path": (str(self.worktree_path)
                              if getattr(self, "worktree_path", None) else None),
            "branch": getattr(self, "worktree_branch", None),
            "base_commit": getattr(self, "base_commit", None),
            "status": getattr(self, "operation_status", "none"),
            "patch_applied": getattr(self, "patch_applied_this_operation", False),
        }
        self.store.save(self.session_id, self.attempts, self.pending_plan,
                        self.confirmed_plan_id, self.history, operation=operation)

    def is_repair_request(self, message: str) -> bool:
        text = (message or "").lower()
        repair_command = re.search(
            r"(?:^|[.!?]\s*)(?:(?:proszę|prosze)\s+)?napraw(?:ić|ic)?\b"
            r"|(?:chcę żebyś|chce zebys)\s+napraw(?:ił|ila|ić|ic)\b",
            text,
        )
        triggers = (
            "napraw błąd", "ghost hand", "fix the error", "fix bug", "napraw to",
            "mam błąd", "mam blad", "nie działa", "nie dziala", "crash",
            "wywala", "bug", "error", "raport diagnostyczny",
        )
        return bool(repair_command) or any(t in text for t in triggers)

    def collect_diagnostics(self, logs: Optional[str] = None) -> Dict[str, Any]:
        safe_logs = re.sub(
            r"(?i)(bearer\s+|api[_-]?key\s*[:=]\s*|token\s*[:=]\s*)([^\s,;]+)",
            r"\1[REDACTED]",
            (logs or ""),
        )
        for secret_pattern in (
            r"(?i)sk-[a-zA-Z0-9_-]{8,}",
            r"(?i)or-v1-[a-zA-Z0-9_-]{8,}",
            r"(?i)gsk_[a-zA-Z0-9_-]{8,}",
            r"(?i)xai-[a-zA-Z0-9_-]{8,}",
        ):
            safe_logs = re.sub(secret_pattern, "[REDACTED]", safe_logs)
        diag: Dict[str, Any] = {
            "logs_provided": bool(logs),
            "logs_excerpt": safe_logs[:8000],
            "git_status": self._run_git(["status", "--porcelain"]),
            "current_branch": self._run_git(["rev-parse", "--abbrev-ref", "HEAD"]),
            "head": self._run_git(["rev-parse", "HEAD"]),
            "recent_commits": self._run_git(["log", "--oneline", "-5"]),
        }
        source_context = {}
        total_chars = 0
        for relative in (
            "nexus_ui/app.py", "nexus_ui/app_base.py", "nexus_ui/storage.py",
            "nexus_ghost/chat_integration.py", "nexus_ghost/controller.py",
            "backend/app.py",
        ):
            candidate = self.workspace / relative
            try:
                if candidate.is_file():
                    source = candidate.read_text(encoding="utf-8", errors="replace")
                    source = source[:5000]
                    if total_chars + len(source) > 18000:
                        break
                    source_context[relative] = source
                    total_chars += len(source)
            except OSError:
                continue
        diag["source_context"] = source_context
        self.history.append({"action": "diagnostics", "data": {
            key: value for key, value in diag.items() if key != "source_context"}})
        self._save_state()
        return diag

    def analyze_and_plan(self, message: str, diagnostics: Dict[str, Any]) -> Dict[str, Any]:
        plan_id = uuid.uuid4().hex[:12]
        plan = {
            "plan_id": plan_id,
            "session_id": self.session_id,
            "detected": True,
            "status": "awaiting_confirmation",
            "message_excerpt": message[:300],
            "likely_area": ("nexus_ui or backend based on logs"
                            if diagnostics.get("logs_provided") else "unknown"),
            "proposed_changes": ["Review diagnostics",
                                 "Prepare minimal patch in worktree"],
            "requires_confirmation": True,
            "confirmed": False,
            "max_attempts": self.MAX_ATTEMPTS,
            "diagnostics": {
                "logs_excerpt": diagnostics.get("logs_excerpt", ""),
                "logs_provided": bool(diagnostics.get("logs_provided")),
                "git_status": diagnostics.get("git_status", "")[:2000],
                "current_branch": diagnostics.get("current_branch", "")[:200],
                "head": diagnostics.get("head", "")[:100],
                "recent_commits": diagnostics.get("recent_commits", "")[:1200],
                "source_context": diagnostics.get("source_context", {}),
            },
        }
        self.pending_plan = plan
        self.confirmed_plan_id = None
        self.history.append({"action": "plan", "plan": {
            key: value for key, value in plan.items() if key != "diagnostics"}})
        self._save_state()
        return plan

    def confirm_plan(self, plan_id: str) -> bool:
        """Atomically confirm the plan for this session."""
        if hasattr(self.store, "atomic_confirm_plan"):
            ok = self.store.atomic_confirm_plan(self.session_id, plan_id)
            if ok:
                self._load_state()
                self.history.append({"action": "confirmed", "plan_id": plan_id})
                self._save_state()
                return True
            self.history.append({"action": "confirm_rejected",
                                 "reason": "atomic_fail", "plan_id": plan_id})
            self._save_state()
            return False
        if not self.pending_plan or self.pending_plan.get("plan_id") != plan_id:
            return False
        if self.pending_plan.get("session_id") != self.session_id:
            return False
        if self.pending_plan.get("confirmed") or self.pending_plan.get("consumed"):
            return False
        self.confirmed_plan_id = plan_id
        self.pending_plan["confirmed"] = True
        self.pending_plan["status"] = "confirmed"
        self._save_state()
        return True

    def consume_confirmation(self, plan_id: str) -> bool:
        """Consume explicit consent only after isolated setup has succeeded."""
        if hasattr(self.store, "atomic_consume_confirmation"):
            ok = self.store.atomic_consume_confirmation(self.session_id, plan_id)
            if ok:
                self._load_state()
                self.history.append({"action": "confirmation_consumed",
                                     "plan_id": plan_id})
                self._save_state()
            return ok
        if not self.is_confirmed_for(plan_id) or self.pending_plan.get("consumed"):
            return False
        self.pending_plan["consumed"] = True
        self.pending_plan["status"] = "consumed"
        self._save_state()
        return True

    def is_confirmed_for(self, plan_id: str) -> bool:
        return (
            self.confirmed_plan_id == plan_id
            and self.pending_plan
            and self.pending_plan.get("plan_id") == plan_id
            and self.pending_plan.get("session_id") == self.session_id
        )

    def invalidate_confirmation(self) -> None:
        self.confirmed_plan_id = None
        if self.pending_plan:
            self.pending_plan["confirmed"] = False
            self.pending_plan["status"] = "invalidated"
        self.pending_plan = None
        self._save_state()

    def _check_base_branch(self) -> str:
        """Resolve HEAD to an allowlisted branch, including detached CI checkouts."""
        branch = self._run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
        if branch in self.ALLOWED_BASE_BRANCHES:
            return branch
        if branch != "HEAD":
            raise GhostHandError(
                f"Niedozwolona gałąź bazowa: {branch}. "
                f"Dozwolone: {sorted(self.ALLOWED_BASE_BRANCHES)}")
        containing = self._run_git([
            "branch", "--all", "--contains", "HEAD", "--format=%(refname:short)"])
        if containing.startswith("error:"):
            raise GhostHandError(
                "Nie można zweryfikować gałęzi zawierającej odłączony HEAD.")
        candidates = set()
        for item in containing.splitlines():
            candidate = item.strip()
            if candidate.startswith("origin/"):
                candidate = candidate[len("origin/"):]
            if candidate in self.ALLOWED_BASE_BRANCHES:
                candidates.add(candidate)
        if len(candidates) == 1:
            return next(iter(candidates))
        if not candidates:
            raise GhostHandError(
                "Odłączony HEAD nie należy do żadnej dozwolonej gałęzi bazowej. "
                "Odśwież referencje Git przed uruchomieniem Ghost Hand.")
        raise GhostHandError(
            "Odłączony HEAD należy do kilku dozwolonych gałęzi; wybór bazy "
            "wymaga jednoznacznego wskazania.")

    def create_isolated_worktree(self, branch_name: str) -> Path:
        if not self.pending_plan or not self.is_confirmed_for(
                self.pending_plan["plan_id"]):
            raise GhostHandError("Brak potwierdzonego planu.")
        if self.attempts >= self.MAX_ATTEMPTS:
            raise GhostHandError(f"Przekroczono limit {self.MAX_ATTEMPTS} prób.")
        if not branch_name.replace("-", "").replace("_", "").isalnum():
            raise GhostHandError("Nieprawidłowa nazwa gałęzi.")
        self._check_base_branch()
        worktree = Path(tempfile.mkdtemp(prefix="nexus-ghost-"))
        base_commit = self._run_git(["rev-parse", "HEAD"]).strip()
        if not re.fullmatch(r"[0-9a-fA-F]{40,64}", base_commit):
            import shutil
            shutil.rmtree(worktree, ignore_errors=True)
            raise GhostHandError("Nie można bezpiecznie ustalić bazowego commita.")
        try:
            subprocess.run(
                ["git", "worktree", "add", "-b", branch_name, str(worktree),
                 base_commit],
                cwd=self.workspace, check=True, capture_output=True, text=True)
            self.worktree_path = worktree
            self.worktree_branch = branch_name
            self.base_commit = base_commit
            self.current_operation_id = uuid.uuid4().hex[:12]
            self.patch_applied_this_operation = False
            self.operation_status = "worktree_ready"
            self.attempts += 1
            self.history.append({
                "action": "worktree_created", "path": str(worktree),
                "branch": branch_name, "base_commit": base_commit,
                "operation_id": self.current_operation_id, "attempt": self.attempts})
            self._save_state()
            return worktree
        except (subprocess.CalledProcessError, OSError, FileNotFoundError) as exc:
            import shutil
            shutil.rmtree(worktree, ignore_errors=True)
            err = (getattr(exc, "stderr", None) or str(exc))[:400]
            self.history.append({"action": "worktree_failed", "error": err,
                                 "attempt": self.attempts})
            self._save_state()
            raise GhostHandError(
                f"Nie udało się utworzyć worktree: {err}") from exc

    def apply_patch_in_worktree(self, patch_text: str, plan_id: str) -> bool:
        if not self.is_confirmed_for(plan_id):
            self.history.append({"action": "patch_rejected",
                                 "reason": "not_confirmed", "plan_id": plan_id})
            self._save_state()
            return False
        if not self.worktree_path or not self.worktree_path.exists():
            self.history.append({"action": "patch_failed",
                                 "reason": "worktree_missing"})
            self._save_state()
            return False
        try:
            result = subprocess.run(
                ["git", "apply", "--check"], cwd=self.worktree_path,
                input=patch_text, text=True, capture_output=True)
            if result.returncode != 0:
                self.history.append({"action": "patch_check_failed",
                                     "stderr": result.stderr[:400]})
                self._save_state()
                return False
            subprocess.run(["git", "apply"], cwd=self.worktree_path,
                           input=patch_text, text=True, check=True)
            self.patch_applied_this_operation = True
            self.operation_status = "patch_applied"
            self.history.append({"action": "patch_applied",
                                 "attempt": self.attempts,
                                 "operation_id": getattr(
                                     self, "current_operation_id", None)})
            self._save_state()
            return True
        except (subprocess.CalledProcessError, OSError) as exc:
            self.history.append({"action": "patch_failed",
                                 "error": type(exc).__name__})
            self._save_state()
            return False

    def run_tests_in_worktree(self) -> Dict[str, Any]:
        if not self.worktree_path or not self.worktree_path.exists():
            return {"status": "failed", "reason": "worktree_missing"}
        try:
            result = subprocess.run(
                ["python", "-m", "compileall", "-q", "nexus_ui", "nexus_core",
                 "nexus_ghost", "backend"],
                cwd=self.worktree_path, capture_output=True, text=True, timeout=300)
            if result.returncode == 0:
                self.operation_status = "preflight_passed"
                self._save_state()
                return {"status": "preflight_passed"}
            self.history.append({"action": "preflight_failed",
                                 "stderr": result.stderr[-600:]})
            self._save_state()
            return {"status": "failed", "stderr": result.stderr[-600:]}
        except (subprocess.SubprocessError, OSError) as exc:
            return {"status": "failed", "reason": type(exc).__name__}

    def publish_worktree(self) -> Dict[str, Any]:
        """Push the isolated branch only when every safety gate passes."""
        if self.operation_status != "fixed":
            return {"published": False,
                    "error": "operacja nie ma statusu 'fixed'"}
        if not self.worktree_branch or not self.worktree_path:
            return {"published": False, "error": "brak worktree"}
        token = os.environ.get("NEXUS_GITHUB_TOKEN", "").strip()
        repo = os.environ.get("NEXUS_GITHUB_REPOSITORY", "").strip()
        if not token or not repo:
            return {"published": False,
                    "error": "brak NEXUS_GITHUB_TOKEN lub NEXUS_GITHUB_REPOSITORY"}
        try:
            subprocess.run(["git", "push", "origin", self.worktree_branch],
                           cwd=self.worktree_path, check=True,
                           capture_output=True, text=True, timeout=120)
            return {
                "published": True,
                "branch": self.worktree_branch,
                "release_url": f"https://github.com/{repo}/releases",
                "actions_url": f"https://github.com/{repo}/actions",
            }
        except (subprocess.CalledProcessError, OSError, subprocess.SubprocessError) as exc:
            return {"published": False, "error": type(exc).__name__}

    def rollback(self) -> None:
        """Remove the isolated worktree; never touch the main checkout."""
        import shutil
        if self.worktree_path and self.worktree_path.exists():
            try:
                subprocess.run(
                    ["git", "worktree", "remove", "--force", str(self.worktree_path)],
                    cwd=self.workspace, capture_output=True, text=True, timeout=60)
            except (subprocess.SubprocessError, OSError):
                pass
            shutil.rmtree(self.worktree_path, ignore_errors=True)
        self.worktree_path = None
        self.worktree_branch = None
        self.patch_applied_this_operation = False
        self.operation_status = "rolled_back"
        self.history.append({"action": "rolled_back"})
        self._save_state()

    def _run_git(self, args: List[str]) -> str:
        try:
            result = subprocess.run(["git"] + list(args), cwd=self.workspace,
                                    capture_output=True, text=True, timeout=30)
            if result.returncode != 0:
                return "error: " + (result.stderr or "").strip()[:400]
            return result.stdout or ""
        except (subprocess.SubprocessError, OSError, FileNotFoundError) as exc:
            return "error: " + type(exc).__name__
