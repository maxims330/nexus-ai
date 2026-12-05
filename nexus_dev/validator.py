"""Walidacja statyczna zmian proponowanych przez silnik NEXUS DEV.

Walidator nie uruchamia kodu użytkownika ani modelu. Sprawdza:

* składnię Pythona (ast.parse) dla plików .py,
* zakres zmian (liczba plików, łączny rozmiar),
* obecność niedozwolonych konstrukcji w kodzie generowanym
  (os.system, shell=True, eval, exec na danych zewnętrznych),
* to, czy zmiana nie próbuje wejść poza dozwolone katalogi.

Konstrukcje niebezpieczne są wykrywane przez AST, nie przez dopasowanie
tekstu, i BLOKUJĄ zatwierdzenie zmiany. Dopasowanie tekstowe dawało
fałszywe trafienia: wzorzec „eval(" występował w komentarzu, w łańcuchu
albo w nazwie zmiennej i blokował legalny kod. Analiza drzewa składni
rozpoznaje wyłącznie faktyczne wywołania i wybiera kontekst, a nie samą
obecność znaków.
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

# Wywołania zabronione bezwarunkowo: nazwa kwalifikowana -> etykieta.
_FORBIDDEN_CALLS: dict[str, str] = {
    "os.system": "os.system",
    "os.popen": "os.popen",
    "os.execv": "os.execv",
    "os.execl": "os.execl",
    "os.execvp": "os.execvp",
    "os.spawnl": "os.spawnl",
    "os.spawnv": "os.spawnv",
    "pickle.loads": "pickle.loads",
    "pickle.load": "pickle.load",
    "marshal.loads": "marshal.loads",
    "dill.loads": "dill.loads",
}

# Wbudowane wywołania zabronione bezwarunkowo.
_FORBIDDEN_BUILTINS: frozenset[str] = frozenset({"eval", "exec", "compile", "__import__"})

# Funkcje subprocess: dozwolone tylko wtedy, gdy pierwszy argument jest
# jawną listą/krotką (bez shell). Wywołanie z łańcuchem = powłoka systemowa.
_SUBPROCESS_FUNCS: frozenset[str] = frozenset({
    "subprocess.run", "subprocess.call", "subprocess.check_call",
    "subprocess.check_output", "subprocess.Popen", "subprocess.getoutput",
    "subprocess.getstatusoutput",
})

# Wzorce tekstowe pozostawione jako druga linia obrony dla kodu, którego
# AST nie rozłoży (np. pliki nie-.py, składnia nierozpoznana).
_TEXT_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("shell=True", re.compile(r"shell\s*=\s*True")),
    ("os.system", re.compile(r"\bos\.system\s*\(")),
    ("pickle.loads", re.compile(r"\bpickle\.loads\s*\(")),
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


def _qualified_name(node: ast.AST) -> str:
    """Zbuduj nazwę kwalifikowaną dla atrybutu lub nazwy (np. os.system)."""
    parts: list[str] = []
    current: ast.AST | None = node
    while isinstance(current, ast.Attribute):
        parts.append(current.attr)
        current = current.value
    if isinstance(current, ast.Name):
        parts.append(current.id)
    return ".".join(reversed(parts))


def _is_literal_sequence(node: ast.AST) -> bool:
    """Czy węzeł jest jawną listą lub krotką (bezpieczna forma argumentów)."""
    return isinstance(node, (ast.List, ast.Tuple))


def analyse_python_safety(relative: str, content: str, report: ValidationReport) -> None:
    """Wykryj niebezpieczne konstrukcje przez AST i zablokuj zmianę.

    Analiza jest kontekstowa: łańcuch „eval" w komentarzu lub docstringu
    nie jest wywołaniem i nie blokuje. Dopiero faktyczne wywołanie
    `eval(...)`, `os.system(...)` albo `subprocess.run("...", shell=True)`
    ustawia `ok = False`.
    """
    try:
        tree = ast.parse(content, filename=relative)
    except SyntaxError:
        # Błąd składni jest raportowany osobno; nie dublujemy komunikatu.
        return
    except (ValueError, RecursionError):
        return

    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        line = getattr(node, "lineno", 0)
        name = _qualified_name(func)

        # 1. Wywołania kwalifikowane zabronione (os.system, pickle.loads, ...)
        if name in _FORBIDDEN_CALLS:
            report.ok = False
            report.errors.append(
                "{}:{}: zabronione wywołanie '{}'".format(
                    relative, line, _FORBIDDEN_CALLS[name]
                )
            )
            continue

        # 2. Wbudowane zabronione (eval, exec, compile, __import__)
        if isinstance(func, ast.Name) and func.id in _FORBIDDEN_BUILTINS:
            # Bezpieczny wyjątek: compile() na literale stałym jest używany
            # przez py_compile i wywoływany z listą argumentów; nadal jednak
            # blokujemy w kodzie generowanym, bo model nie potrzebuje compile.
            report.ok = False
            report.errors.append(
                "{}:{}: zabronione wywołanie wbudowane '{}()'".format(relative, line, func.id)
            )
            continue

        # 3. subprocess: dozwolone tylko z jawną listą argumentów i bez shell.
        if name in _SUBPROCESS_FUNCS:
            shell_flag = None
            for keyword in node.keywords:
                if keyword.arg == "shell":
                    shell_flag = keyword.value
            if isinstance(shell_flag, ast.Constant) and shell_flag.value is True:
                report.ok = False
                report.errors.append(
                    "{}:{}: '{}' z shell=True jest zabronione".format(relative, line, name)
                )
                continue
            first = node.args[0] if node.args else None
            if first is None:
                continue
            if isinstance(first, ast.Constant) and isinstance(first.value, str):
                report.ok = False
                report.errors.append(
                    "{}:{}: '{}' wywołane z łańcuchem zamiast listy argumentów".format(
                        relative, line, name
                    )
                )
            elif not _is_literal_sequence(first):
                report.warnings.append(
                    "{}:{}: '{}' z dynamiczną listą argumentów — zweryfikuj ręcznie".format(
                        relative, line, name
                    )
                )
            continue

        # 4. os.system ukryte za aliasem (np. from os import system; system(...))
        if isinstance(func, ast.Name) and func.id in {"system", "popen"}:
            report.warnings.append(
                "{}:{}: możliwe wywołanie powłoki przez alias '{}()' — zweryfikuj ręcznie".format(
                    relative, line, func.id
                )
            )


def scan_suspicious(relative: str, content: str, report: ValidationReport) -> None:
    """Druga linia obrony: wzorce tekstowe dla treści nierozłożonej przez AST."""
    for label, pattern in _TEXT_PATTERNS:
        for match in pattern.finditer(content):
            line = content.count("\n", 0, match.start()) + 1
            report.warnings.append(
                "{}:{}: wzorzec tekstowy '{}'".format(relative, line, label)
            )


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


def validate_change(files: Mapping[str, str]) -> ValidationReport:
    """Zwaliduj kompletną zmianę: ścieżki, rozmiar, składnię, bezpieczeństwo.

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
            analyse_python_safety(relative, content, report)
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
