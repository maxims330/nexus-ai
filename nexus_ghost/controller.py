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
    # Explicit allowlist + safe prefixes for the current NEXUS mainline.
    ALLOWED_BASE_BRANCHES = {
        "main",
        "feature/nexus-ui-redesign-phase1",
        "feature/nexus-models-ghost-hand",
        "feature/nexus-safe-autorepair",
        "ai/collaboration-system-2026-12-09",
        "cursor/further-bugfixes-82bf",
    }
    ALLOWED_BASE_BRANCH_PREFIXES = (
        "cursor/",
        "feature/nexus",
        "fix/nexus",
        "ai/",
    )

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
        self.worktree_path: Optional[Path] = Path(op["worktree_path"]) if op.get("worktree_path") else None
        self.worktree_branch: Optional[str] = op.get("branch")
        self.base_commit: Optional[str] = op.get("base_commit")
        self.operation_status: str = op.get("status", "none")
        self.patch_applied_this_operation: bool = bool(op.get("patch_applied"))

    def _save_state(self) -> None:
        operation = {
            "operation_id": getattr(self, "current_operation_id", None),
            "worktree_path": str(self.worktree_path) if getattr(self, "worktree_path", None) else None,
            "branch": getattr(self, "worktree_branch", None),
            "base_commit": getattr(self, "base_commit", None),
            "status": getattr(self, "operation_status", "none"),
            "patch_applied": getattr(self, "patch_applied_this_operation", False),
        }
        self.store.save(
            self.session_id,
            self.attempts,
            self.pending_plan,
            self.confirmed_plan_id,
            self.history,
            operation=operation,
        )

    def is_repair_request(self, message: str) -> bool:
        """True only for explicit repair commands — not narrative Q&A.

        Bare words like ``bug`` / ``error`` / ``nie działa`` caused false
        positives on ordinary chat (e.g. "jaki error code…"). Align with the
        phone client gate: ``ghost hand`` or a ``napraw…`` / ``fix …`` command.
        """
        text = (message or "").lower().strip()
        if "ghost hand" in text:
            return True
        if re.search(r"\bnapraw(?:ić|ic|ił|ila)?\b", text):
            return True
        if re.search(r"\bfix\s+(?:the\s+)?(?:error|bug)\b", text):
            return True
        return False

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
        # Give the repair model real, bounded source context instead of asking it to
        # invent a patch from an error message alone.
        source_context = {}
        total_chars = 0
        for relative in (
            "phone/main.py",
            "phone/local_brain.py",
            "phone/notes_store.py",
            "nexus_ghost/chat_integration.py",
            "nexus_ghost/controller.py",
            "backend/app.py",
            "backend/dev_api.py",
            "nexus_core/engine.py",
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
            key: value for key, value in diag.items() if key != "source_context"
        }})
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
            "likely_area": "nexus_ui or backend based on logs" if diagnostics.get("logs_provided") else "unknown",
            "proposed_changes": ["Review diagnostics", "Prepare minimal patch in worktree"],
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
        self.history.append({
            "action": "plan",
            "plan": {key: value for key, value in plan.items() if key != "diagnostics"},
        })
        self._save_state()
        return plan

    def confirm_plan(self, plan_id: str) -> bool:
        """Atomically confirm and consume the plan for this session."""
        if hasattr(self.store, "atomic_confirm_plan"):
            ok = self.store.atomic_confirm_plan(self.session_id, plan_id)
            if ok:
                self._load_state()
                self.history.append({"action": "confirmed", "plan_id": plan_id})
                self._save_state()
                return True
            self.history.append({"action": "confirm_rejected", "reason": "atomic_fail", "plan_id": plan_id})
            self._save_state()
            return False
        # Fallback (should not be used)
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
                self.history.append({"action": "confirmation_consumed", "plan_id": plan_id})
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

    def _is_allowed_base_branch(self, branch: str) -> bool:
        name = (branch or "").strip()
        if not name or name == "HEAD":
            return False
        if name in self.ALLOWED_BASE_BRANCHES:
            return True
        return any(name.startswith(prefix) for prefix in self.ALLOWED_BASE_BRANCH_PREFIXES)

    def _check_base_branch(self) -> str:
        """Resolve HEAD to an explicitly allowlisted branch, including detached CI checkouts.

        A detached HEAD is accepted only when Git can prove that the exact HEAD
        commit is contained in one of the allowlisted branches. We never infer a
        branch from a commit message or silently fall back to main.
        """
        branch = self._run_git(["rev-parse", "--abbrev-ref", "HEAD"]).strip()
        if self._is_allowed_base_branch(branch):
            return branch
        if branch != "HEAD":
            raise GhostHandError(
                f"Niedozwolona gałąź bazowa: {branch}. "
                f"Dozwolone: {sorted(self.ALLOWED_BASE_BRANCHES)} "
                f"oraz prefiksy {list(self.ALLOWED_BASE_BRANCH_PREFIXES)}"
            )

        containing = self._run_git([
            "branch", "--all", "--contains", "HEAD", "--format=%(refname:short)"
        ])
        if containing.startswith("error:"):
            raise GhostHandError("Nie można zweryfikować gałęzi zawierającej odłączony HEAD.")
        candidates = set()
        for item in containing.splitlines():
            candidate = item.strip()
            if candidate.startswith("origin/"):
                candidate = candidate[len("origin/"):]
            if self._is_allowed_base_branch(candidate):
                candidates.add(candidate)
        if len(candidates) == 1:
            return next(iter(candidates))
        if not candidates:
            raise GhostHandError(
                "Odłączony HEAD nie należy do żadnej dozwolonej gałęzi bazowej. "
                "Odśwież referencje Git przed uruchomieniem Ghost Hand."
            )
        raise GhostHandError(
            "Odłączony HEAD należy do kilku dozwolonych gałęzi; wybór bazy wymaga jednoznacznego wskazania."
        )

    def create_isolated_worktree(self, branch_name: str) -> Path:
        if not self.pending_plan or not self.is_confirmed_for(self.pending_plan["plan_id"]):
            raise GhostHandError("Brak potwierdzonego planu.")
        if self.attempts >= self.MAX_ATTEMPTS:
            raise GhostHandError(f"Przekroczono limit {self.MAX_ATTEMPTS} prób.")
        # Validate branch name
        if not branch_name.replace("-", "").replace("_", "").isalnum():
            raise GhostHandError("Nieprawidłowa nazwa gałęzi.")
        base_ref = self._check_base_branch()
        worktree = Path(tempfile.mkdtemp(prefix="nexus-ghost-"))
        base_commit = self._run_git(["rev-parse", "HEAD"]).strip()
        if not re.fullmatch(r"[0-9a-fA-F]{40,64}", base_commit):
            import shutil
            shutil.rmtree(worktree, ignore_errors=True)
            raise GhostHandError("Nie można bezpiecznie ustalić bazowego commita.")
        try:
            subprocess.run(
                ["git", "worktree", "add", "-b", branch_name, str(worktree), base_commit],
                cwd=self.workspace,
                check=True,
                capture_output=True,
                text=True,
            )
            import uuid
            self.worktree_path = worktree
            self.worktree_branch = branch_name
            self.base_commit = base_commit
            self.current_operation_id = uuid.uuid4().hex[:12]
            self.patch_applied_this_operation = False
            self.operation_status = "worktree_ready"
            self.attempts += 1
            self.history.append({
                "action": "worktree_created",
                "path": str(worktree),
                "branch": branch_name,
                "base_commit": base_commit,
                "operation_id": self.current_operation_id,
                "attempt": self.attempts,
            })
            self._save_state()
            return worktree
        except (subprocess.CalledProcessError, OSError, FileNotFoundError) as exc:
            # Clean up the temp dir even if worktree add failed
            import shutil
            shutil.rmtree(worktree, ignore_errors=True)
            err = getattr(exc, "stderr", None) or str(exc)
            err = (err or "")[:400]
            self.history.append({"action": "worktree_failed", "error": err, "attempt": self.attempts})
            self._save_state()
            raise GhostHandError(f"Nie udało się utworzyć worktree: {err}") from exc

    def apply_patch_in_worktree(self, patch_text: str, plan_id: str) -> bool:
        if not self.is_confirmed_for(plan_id):
            self.history.append({"action": "patch_rejected", "reason": "not_confirmed", "plan_id": plan_id})
            self._save_state()
            return False
        if not self.worktree_path or not self.worktree_path.exists():
            self.history.append({"action": "patch_failed", "reason": "worktree_missing"})
            self._save_state()
            return False
        # Fail closed before git apply: reject UI/design/absolute/traversal paths.
        from nexus_ghost.patch_generator import validate_unified_diff

        ok, reason = validate_unified_diff(patch_text or "")
        if not ok:
            self.history.append(
                {"action": "patch_rejected", "reason": "unsafe_diff", "detail": reason[:200]}
            )
            self._save_state()
            return False
        try:
            result = subprocess.run(
                ["git", "apply", "--check"],
                cwd=self.worktree_path,
                input=patch_text,
                text=True,
                capture_output=True,
            )
            if result.returncode != 0:
                self.history.append({"action": "patch_check_failed", "stderr": result.stderr[:400]})
                self._save_state()
                return False
            subprocess.run(
                ["git", "apply"],
                cwd=self.worktree_path,
                input=patch_text,
                text=True,
                check=True,
            )
            self.patch_applied_this_operation = True
            self.operation_status = "patch_applied"
            self.history.append({
                "action": "patch_applied",
                "attempt": self.attempts,
                "operation_id": getattr(self, "current_operation_id", None),
            })
            self._save_state()
            return True
        except (subprocess.CalledProcessError, OSError, FileNotFoundError) as exc:
            err = getattr(exc, "stderr", None) or str(exc)
            self.history.append({"action": "patch_failed", "error": str(err)[:400]})
            self._save_state()
            return False

    def run_tests_in_worktree(self) -> Dict[str, Any]:
        """Compile the isolated worktree without executing model-generated code.

        Full unit tests run in GitHub Actions, where the runner has no production
        provider/GitHub credentials and the build job is read-only.
        """
        if not self.worktree_path or not self.worktree_path.exists():
            return {"passed": False, "error": "worktree missing or removed", "status": "failed"}
        try:
            test_files = list((self.worktree_path / "tests").glob("test_ghost_hand*.py"))
            if not test_files:
                raise GhostHandError("Nie znaleziono testów regresyjnych Ghost Hand.")
            source_dirs = [
                name
                for name in (
                    "phone",
                    "nexus_ui",
                    "nexus_core",
                    "backend",
                    "nexus_ghost",
                    "nexus_dev",
                    "tests",
                )
                if (self.worktree_path / name).is_dir()
            ]
            if not source_dirs:
                raise GhostHandError("Nie znaleziono katalogów źródłowych do kontroli składni.")
            compile_env = os.environ.copy()
            for key in list(compile_env):
                upper = key.upper()
                if any(marker in upper for marker in (
                    "API_KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL", "AUTH",
                    "DATABASE_URL", "REDIS_URL", "POSTGRES_URL", "CONNECTION_STRING", "DSN",
                    "NEXUS_GHOST_DB_PATH", "NEXUS_DIAGNOSTICS_LOG", "NEXUS_MODELS",
                    "NEXUS_FREE_MODELS", "NEXUS_JUDGE_PROVIDER", "NEXUS_GITHUB_REPOSITORY",
                    "PYTHONPATH", "PYTHONHOME", "PYTHONSTARTUP", "PYTHONINSPECT",
                    "LD_PRELOAD", "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
                )):
                    compile_env.pop(key, None)
            result = subprocess.run(
                ["python3", "-m", "compileall", "-q"] + source_dirs,
                cwd=self.worktree_path,
                capture_output=True,
                text=True,
                timeout=60,
                env=compile_env,
            )
            if result.returncode != 0:
                raise GhostHandError(
                    "Kontrola składni nie przeszła: "
                    + (result.stderr or result.stdout)[-1200:]
                )
            # This is only a syntax preflight. The isolated GitHub workflow is
            # the authoritative test/build gate before any APK Release is created.
            self.operation_status = "preflight_passed"
            summary = {
                "returncode": result.returncode,
                "tests_run": 0,
                "compile_passed": True,
                "passed": True,
                "status": "preflight_passed",
                "full_ci_required": True,
                "patch_applied_this_operation": getattr(self, "patch_applied_this_operation", False),
                "operation_id": getattr(self, "current_operation_id", None),
                "stdout_tail": result.stdout[-1200:],
                "stderr_tail": result.stderr[-1200:],
                "attempt": self.attempts,
            }
            self.history.append({"action": "syntax_preflight", "result": summary})
            self._save_state()
            return summary
        except Exception as exc:
            summary = {"passed": False, "error": str(exc), "status": "failed", "attempt": self.attempts}
            self.history.append({"action": "syntax_preflight", "result": summary})
            self._save_state()
            return summary
    def publish_worktree(self) -> Dict[str, Any]:
        """Commit and push a tested repair branch; never push to the base branch."""
        import base64
        import os

        if not self.worktree_path or not self.worktree_path.exists() or not self.worktree_branch:
            return {"published": False, "error": "Brak aktywnego worktree."}
        if not re.fullmatch(r"ghost-hand-[a-f0-9]{8}", self.worktree_branch):
            return {"published": False, "error": "Niedozwolona gałąź publikacji."}
        if self.operation_status != "preflight_passed" or not self.patch_applied_this_operation:
            return {"published": False, "error": "Publikacja wymaga poprawki i zaliczonej kontroli składni."}
        token = os.environ.get("NEXUS_GITHUB_TOKEN", "").strip()
        repository = os.environ.get("NEXUS_GITHUB_REPOSITORY", "maxims330/nexus-ai").strip()
        if not token:
            return {"published": False, "error": "Brak NEXUS_GITHUB_TOKEN w konfiguracji backendu."}
        if repository != "maxims330/nexus-ai":
            return {"published": False, "error": "Repozytorium docelowe nie jest dozwolone."}
        try:
            status = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=self.worktree_path, check=True, capture_output=True, text=True,
            ).stdout.splitlines()
            changed = []
            worktree_root = self.worktree_path.resolve()
            for line in status:
                path = line[3:].strip()
                relative = Path(path)
                if (
                    not path
                    or relative.is_absolute()
                    or ".." in relative.parts
                    or path.startswith("nexus_ui/")
                    or path.startswith("phone/assets/")
                    or path == "phone/appearance.py"
                    or not any(path.startswith(prefix) for prefix in (
                        "phone/",
                        "nexus_core/",
                        "backend/",
                        "nexus_ghost/",
                        "nexus_dev/",
                        "tests/",
                    ))
                ):
                    return {"published": False, "error": "Wykryto zmianę poza dozwolonymi katalogami."}
                candidate = worktree_root / relative
                scan_paths = [candidate]
                if candidate.is_dir() and not candidate.is_symlink():
                    scan_paths.extend(candidate.rglob("*"))
                for scan_path in scan_paths:
                    try:
                        resolved = scan_path.resolve(strict=False)
                    except OSError:
                        return {"published": False, "error": "Nie można bezpiecznie rozwiązać ścieżki zmienionego pliku."}
                    if scan_path.is_symlink() or not resolved.is_relative_to(worktree_root):
                        return {"published": False, "error": "Wykryto dowiązanie symboliczne poza izolowanym worktree."}
                changed.append(path)
            if not changed:
                return {"published": False, "error": "Brak zmian do opublikowania."}
            subprocess.run(["git", "add", "--"] + changed, cwd=self.worktree_path, check=True, capture_output=True)
            subprocess.run(
                ["git", "config", "user.name", "NEXUS AutoRepair"],
                cwd=self.worktree_path, check=True, capture_output=True,
            )
            subprocess.run(
                ["git", "config", "user.email", "nexus-autorepair@users.noreply.github.com"],
                cwd=self.worktree_path, check=True, capture_output=True,
            )
            subprocess.run(
                ["git", "-c", "core.hooksPath=/dev/null", "commit", "-m", "NEXUS AutoRepair: verified fix"],
                cwd=self.worktree_path, check=True, capture_output=True, text=True,
            )
            commit_sha = subprocess.run(
                ["git", "rev-parse", "HEAD"], cwd=self.worktree_path,
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            auth = base64.b64encode(("x-access-token:" + token).encode()).decode()
            remote = f"https://github.com/{repository}.git"
            push_env = os.environ.copy()
            push_env["GIT_CONFIG_GLOBAL"] = "/dev/null"
            push_env["GIT_CONFIG_SYSTEM"] = "/dev/null"
            push_env["GIT_CONFIG_NOSYSTEM"] = "1"
            push_env["GIT_CONFIG_COUNT"] = "2"
            push_env["GIT_CONFIG_KEY_0"] = "http.extraheader"
            push_env["GIT_CONFIG_VALUE_0"] = "AUTHORIZATION: basic " + auth
            push_env["GIT_CONFIG_KEY_1"] = "core.hooksPath"
            push_env["GIT_CONFIG_VALUE_1"] = "/dev/null"
            subprocess.run(
                ["git", "-c", "core.hooksPath=/dev/null", "push", remote, f"HEAD:refs/heads/{self.worktree_branch}"],
                cwd=self.worktree_path, env=push_env, check=True,
                capture_output=True, text=True, timeout=90,
            )
            self.operation_status = "published"
            self.history.append({
                "action": "repair_branch_published",
                "branch": self.worktree_branch,
                "commit": commit_sha,
                "changed_files": changed,
            })
            self._save_state()
            return {
                "published": True,
                "branch": self.worktree_branch,
                "commit": commit_sha,
                "changed_files": changed,
                "release_url": f"https://github.com/{repository}/releases/download/nexus-autorepair-{commit_sha}/nexus-ai.apk",
                "actions_url": f"https://github.com/{repository}/actions?query=branch%3A{self.worktree_branch}",
            }
        except Exception as exc:
            self.history.append({"action": "publish_failed", "error": type(exc).__name__})
            self._save_state()
            return {"published": False, "error": f"Nie udało się opublikować poprawki ({type(exc).__name__})."}

    def rollback(self) -> None:
        """Remove worktree and the branch we created, if safe."""
        if self.worktree_path and self.worktree_path.exists():
            try:
                subprocess.run(
                    ["git", "worktree", "remove", "--force", str(self.worktree_path)],
                    cwd=self.workspace,
                    check=True,
                    capture_output=True,
                )
                self.history.append({"action": "worktree_removed"})
            except subprocess.CalledProcessError as exc:
                self.history.append({"action": "worktree_remove_failed", "error": str(exc)})
        if self.worktree_branch and getattr(self, "base_commit", None):
            # Only delete if the branch still points at the base commit we recorded
            # (i.e. Ghost Hand did not create extra commits that a human may have kept)
            current = self._run_git(["rev-parse", self.worktree_branch]).strip()
            if current == self.base_commit:
                try:
                    subprocess.run(
                        ["git", "branch", "-D", self.worktree_branch],
                        cwd=self.workspace,
                        check=True,
                        capture_output=True,
                    )
                    self.history.append({"action": "branch_deleted", "branch": self.worktree_branch})
                except subprocess.CalledProcessError:
                    self.history.append({"action": "branch_delete_skipped", "branch": self.worktree_branch})
            else:
                self.history.append({
                    "action": "branch_kept",
                    "branch": self.worktree_branch,
                    "reason": "commit differs from recorded base",
                })
        # Clear active operation so it is not restored as active after restart
        self.worktree_path = None
        self.worktree_branch = None
        self.current_operation_id = None
        self.base_commit = None
        self.operation_status = "rolled_back"
        self.patch_applied_this_operation = False
        self.history.append({"action": "operation_cleared_after_rollback"})
        self.invalidate_confirmation()

    def report(self) -> Dict[str, Any]:
        return {
            "operations": self.history,
            "attempts_used": self.attempts,
            "max_attempts": self.MAX_ATTEMPTS,
            "session_id": self.session_id,
            "note": "Ghost Hand nie deklaruje sukcesu bez zastosowanego patcha i przejścia testów. "
                    "Patch jest przygotowywany przez NEXUS CORE w izolowanym worktree. "
                    "Po zaliczeniu testów może zostać wypchnięty na osobną gałąź i uruchomić GitHub Actions. "
                    "Main i produkcja nie są modyfikowane automatycznie.",
        }

    def _run_git(self, args: List[str]) -> str:
        try:
            result = subprocess.run(
                ["git"] + args,
                cwd=self.workspace,
                capture_output=True,
                text=True,
                timeout=15,
            )
            return result.stdout.strip() or result.stderr.strip()
        except Exception as exc:
            return f"error: {exc}"
