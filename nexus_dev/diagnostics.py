"""Diagnostyka własnego oprogramowania NEXUS-a.

Moduł zbiera wyłącznie fakty: stan repozytorium, wynik kontroli składni,
obecność testów, konfigurację. Nie diagnozuje przyczyny za pomocą modelu —
to robi warstwa `repair` i `feature_builder` przez NEXUS CORE.
"""

from __future__ import annotations

import ast
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Sekrety, które nie mogą trafić do raportu ani do modelu.
_SECRET_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"(?i)(bearer\s+)\S+"),
    re.compile(r"(?i)(authorization\s*[:=]\s*)\S+"),
    re.compile(r"(?i)(api[_-]?key\s*[:=]\s*)\S+"),
    re.compile(r"(?i)(token\s*[:=]\s*)\S+"),
    re.compile(r"(?i)sk-[a-zA-Z0-9_-]{8,}"),
    re.compile(r"(?i)or-v1-[a-zA-Z0-9_-]{8,}"),
    re.compile(r"(?i)gsk_[a-zA-Z0-9_-]{8,}"),
    re.compile(r"(?i)xai-[a-zA-Z0-9_-]{8,}"),
    re.compile(r"(?i)gh[pousr]_[a-zA-Z0-9]{16,}"),
    re.compile(r"(?i)github_pat_[a-zA-Z0-9_]{20,}"),
)

MAX_LOG_CHARS = 8000
MAX_SOURCE_FILE_CHARS = 5000
MAX_SOURCE_TOTAL_CHARS = 20000


def redact(text: str) -> str:
    """Usuń sekrety z dowolnego tekstu przeznaczonego do raportu."""
    result = text or ""
    for pattern in _SECRET_PATTERNS:
        result = pattern.sub(
            lambda m: (m.group(1) + "[REDACTED]") if m.groups() else "[REDACTED]",
            result,
        )
    return result


@dataclass
class Diagnostics:
    workspace: str
    git_available: bool = False
    current_branch: str = ""
    head_commit: str = ""
    git_status: str = ""
    recent_commits: str = ""
    syntax_ok: bool = True
    syntax_errors: list[str] = field(default_factory=list)
    test_files: list[str] = field(default_factory=list)
    source_context: dict[str, str] = field(default_factory=dict)
    logs_excerpt: str = ""
    logs_provided: bool = False
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "workspace": self.workspace,
            "git_available": self.git_available,
            "current_branch": self.current_branch,
            "head_commit": self.head_commit,
            "git_status": self.git_status[:2000],
            "recent_commits": self.recent_commits[:1500],
            "syntax_ok": self.syntax_ok,
            "syntax_errors": self.syntax_errors[:50],
            "test_files": self.test_files[:80],
            "source_context": self.source_context,
            "logs_provided": self.logs_provided,
            "logs_excerpt": self.logs_excerpt,
            "notes": self.notes[:40],
        }

    def for_model(self) -> dict[str, Any]:
        """Wersja raportu dla modelu — bez pełnej listy plików testowych."""
        data = self.to_dict()
        data.pop("workspace", None)
        return data


def _git(workspace: Path, args: list[str], timeout: int = 15) -> str:
    try:
        proc = subprocess.run(
            ["git"] + args,
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return (proc.stdout or proc.stderr or "").strip()
    except (subprocess.SubprocessError, OSError, FileNotFoundError):
        return ""


class DiagnosticsCollector:
    """Zbiera diagnostykę projektu w kontrolowanym katalogu roboczym."""

    def __init__(self, workspace: Path) -> None:
        self.workspace = Path(workspace).resolve()

    def collect(
        self,
        logs: str | None = None,
        *,
        source_files: list[str] | None = None,
    ) -> Diagnostics:
        diag = Diagnostics(workspace=str(self.workspace))
        diag.git_available = (self.workspace / ".git").exists()
        if diag.git_available:
            diag.current_branch = _git(self.workspace, ["rev-parse", "--abbrev-ref", "HEAD"])
            diag.head_commit = _git(self.workspace, ["rev-parse", "HEAD"])
            diag.git_status = _git(self.workspace, ["status", "--porcelain"])
            diag.recent_commits = _git(self.workspace, ["log", "--oneline", "-8"])
        else:
            diag.notes.append(
                "Brak katalogu .git w workspace — operacje Git będą niedostępne."
            )

        diag.logs_provided = bool((logs or "").strip())
        diag.logs_excerpt = redact((logs or ""))[:MAX_LOG_CHARS]

        self._scan_syntax(diag)
        self._collect_tests(diag)
        self._collect_sources(diag, source_files)
        return diag

    def _scan_syntax(self, diag: Diagnostics) -> None:
        """Sprawdź składnię plików .py bez ich wykonywania."""
        for path in sorted(self.workspace.rglob("*.py")):
            relative = path.relative_to(self.workspace).as_posix()
            if any(part in {".git", "__pycache__", ".venv", "node_modules",
                            ".buildozer", "build", "dist"} for part in path.parts):
                continue
            try:
                source = path.read_text(encoding="utf-8", errors="replace")
                ast.parse(source, filename=relative)
            except SyntaxError as exc:
                diag.syntax_ok = False
                diag.syntax_errors.append(
                    "{}:{}: {}".format(relative, exc.lineno, exc.msg)
                )
            except (OSError, ValueError, RecursionError):
                continue

    def _collect_tests(self, diag: Diagnostics) -> None:
        tests_dir = self.workspace / "tests"
        if not tests_dir.is_dir():
            diag.notes.append("Brak katalogu tests/ — testy nie są dostępne.")
            return
        diag.test_files = sorted(
            path.relative_to(self.workspace).as_posix()
            for path in tests_dir.rglob("test_*.py")
        )

    def _collect_sources(self, diag: Diagnostics, source_files: list[str] | None) -> None:
        """Dołącz ograniczony kontekst kodu dla modelu naprawiającego."""
        candidates = source_files or [
            "nexus_ui/app.py",
            "nexus_ui/app_base.py",
            "nexus_ui/storage.py",
            "nexus_core/engine.py",
            "nexus_core/smart_router.py",
            "nexus_ghost/controller.py",
            "nexus_ghost/store.py",
            "backend/app.py",
            "backend/attachments.py",
        ]
        total = 0
        for relative in candidates:
            if total >= MAX_SOURCE_TOTAL_CHARS:
                diag.notes.append("Kontekst kodu ucięty na limicie znaków.")
                break
            path = self.workspace / relative
            try:
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            snippet = redact(text)[:MAX_SOURCE_FILE_CHARS]
            if total + len(snippet) > MAX_SOURCE_TOTAL_CHARS:
                snippet = snippet[: MAX_SOURCE_TOTAL_CHARS - total]
            diag.source_context[relative] = snippet
            total += len(snippet)
