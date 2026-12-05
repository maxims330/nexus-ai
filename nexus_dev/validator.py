"""Walidacja statyczna zmian proponowanych przez silnik NEXUS DEV.

Walidator nie uruchamia kodu użytkownika ani modelu. Sprawdza:

* składnię Pythona (ast.parse) dla plików .py,
* zakres zmian (liczba plików, łączny rozmiar),
* obecność niedozwolonych konstrukcji w kodzie generowanym
  (os.system, shell=True, eval, exec na danych zewnętrznych),
* to, czy zmiana nie próbuje wejść poza dozwolone katalogi.

Wykryte wzorce nie blokują automatycznie całej zmiany — są raportowane
jako ustalenia, a decyzja o blokadzie należy do reguł w `apply`.
"""

from __future__ import annotations

import ast
import re
from dataclasses import dataclass, field
from typing import Mapping

from nexus_dev.errors import ValidationFailed
from nexus_dev.sandbox import (
    MAX_CHANGE_BYTES,
    MAX_FILES_PER_CHANGE,
    is_allowed_target,
    normalise_relative_path,
)

# Wzorce, które w kodzie serwerowym NEXUS-a są traktowane jako podejrzane.
_SUSPICIOUS_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("os.system", re.compile(r"\bos\.system\s*\(")),
    ("shell=True", re.compile(r"shell\s*=\s*True")),
    ("eval(", re.compile(r"(?<![\w.])eval\s*\(")),
    ("exec(", re.compile(r"(?<![\w.])exec\s*\(")),
    ("__import__", re.compile(r"__import__\s*\(")),
    ("pickle.loads", re.compile(r"\bpickle\.loads\s*\(")),
    ("subprocess bez listy", re.compile(r"subprocess\.\w+\(\s*[\"']")),
)


@dataclass
class ValidationReport:
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    checked_files: list[str] = field(default_factory=list)
    total_bytes: int = 0

    def to_dict(self) -> dict:
        return {
            "ok": self.ok,
            "errors": list(self.errors),
            "warnings": list(self.warnings),
            "checked_files": list(self.checked_files),
            "total_bytes": self.total_bytes,
        }


def validate_python_syntax(relative: str, content: str, report: ValidationReport) -> None:
    """Sprawdź, czy plik .py jest poprawnym modułem Pythona."""
    try:
        ast.parse(content, filename=relative)
    except SyntaxError as exc:
        report.ok = False
        report.errors.append(
            "{}: błąd składni w linii {}: {}".format(relative, exc.lineno, exc.msg)
        )
    except (ValueError, RecursionError) as exc:
        report.ok = False
        report.errors.append("{}: nie można przetworzyć pliku: {}".format(relative, type(exc).__name__))


def scan_suspicious(relative: str, content: str, report: ValidationReport) -> None:
    for label, pattern in _SUSPICIOUS_PATTERNS:
        for match in pattern.finditer(content):
            line = content.count("\n", 0, match.start()) + 1
            report.warnings.append(
                "{}:{}: wykryto wzorzec '{}'".format(relative, line, label)
            )


def validate_change(files: Mapping[str, str]) -> ValidationReport:
    """Zwaliduj kompletną zmianę: ścieżki, rozmiar, składnię, wzorce.

    `files` mapuje ścieżkę względną na pełną nową treść pliku.
    """
    report = ValidationReport()
    if not files:
        report.ok = False
        report.errors.append("Zmiana nie zawiera żadnego pliku")
        return report
    if len(files) > MAX_FILES_PER_CHANGE:
        report.ok = False
        report.errors.append(
            "Zmiana zawiera {} plików, limit to {}".format(len(files), MAX_FILES_PER_CHANGE)
        )

    total = 0
    for raw_path, content in files.items():
        try:
            relative = normalise_relative_path(raw_path)
        except Exception as exc:  # WorkspaceViolation
            report.ok = False
            report.errors.append("Nieprawidłowa ścieżka '{}': {}".format(raw_path, exc))
            continue
        if not is_allowed_target(relative):
            report.ok = False
            report.errors.append(
                "Ścieżka poza dozwolonymi katalogami projektu: " + relative
            )
            continue
        if not isinstance(content, str):
            report.ok = False
            report.errors.append("Treść pliku nie jest tekstem: " + relative)
            continue
        size = len(content.encode("utf-8"))
        total += size
        report.checked_files.append(relative)
        if relative.endswith(".py"):
            validate_python_syntax(relative, content, report)
            scan_suspicious(relative, content, report)
        elif "\x00" in content:
            report.ok = False
            report.errors.append("Plik zawiera dane binarne: " + relative)

    report.total_bytes = total
    if total > MAX_CHANGE_BYTES:
        report.ok = False
        report.errors.append(
            "Zmiana ma {} bajtów, limit to {}".format(total, MAX_CHANGE_BYTES)
        )

    # Duplikaty po normalizacji (np. "a/../backend/app.py" vs "backend/app.py")
    if len(report.checked_files) != len(set(report.checked_files)):
        report.ok = False
        report.errors.append("Zmiana zawiera zduplikowane ścieżki po normalizacji")

    return report


def require_valid(files: Mapping[str, str]) -> ValidationReport:
    report = validate_change(files)
    if not report.ok:
        raise ValidationFailed("; ".join(report.errors))
    return report
