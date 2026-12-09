"""Raporty działań silnika NEXUS DEV.

Raport jest budowany wyłącznie z danych, które faktycznie powstały w trakcie
operacji. Każdy test ma jednoznaczny status: uruchomiony i zaliczony,
uruchomiony i niezaliczony, albo nieuruchomiony z podaną przyczyną.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

TEST_PASSED = "URUCHOMIONE I ZALICZONE"
TEST_FAILED = "URUCHOMIONE I NIEZALICZONE"
TEST_NOT_RUN = "NIEURUCHOMIONE"

STATUS_VERIFIED = "DZIAŁA I ZWERYFIKOWANO"
STATUS_PARTIAL = "CZĘŚCIOWO DZIAŁA"
STATUS_UNVERIFIED = "ZAIMPLEMENTOWANO, ALE NIEZWERYFIKOWANO"
STATUS_NOT_IMPLEMENTED = "NIEZAIMPLEMENTOWANO"
STATUS_BLOCKED = "ZABLOKOWANE"


def classify_test(result: dict[str, Any] | None, reason: str = "") -> dict[str, Any]:
    """Nadaj testowi jeden z trzech dopuszczalnych statusów."""
    if not result or not result.get("ran"):
        return {
            "status": TEST_NOT_RUN,
            "reason": reason or (result or {}).get("error") or "Test nie został uruchomiony",
            "details": result or {},
        }
    if result.get("passed"):
        return {"status": TEST_PASSED, "reason": "", "details": result}
    if result.get("timed_out"):
        return {
            "status": TEST_FAILED,
            "reason": "Przekroczono limit czasu wykonania",
            "details": result,
        }
    return {
        "status": TEST_FAILED,
        "reason": result.get("error") or "Niezerowy kod wyjścia",
        "details": result,
    }


@dataclass
class ReportBuilder:
    workspace: str = ""
    branch: str = ""
    base_commit: str = ""
    include_internal_details: bool = False

    repairs: list[dict[str, Any]] = field(default_factory=list)
    features: list[dict[str, Any]] = field(default_factory=list)
    tests: list[dict[str, Any]] = field(default_factory=list)
    security: list[dict[str, Any]] = field(default_factory=list)
    blockers: list[str] = field(default_factory=list)
    statuses: dict[str, str] = field(default_factory=dict)

    def add_repair(self, **kwargs: Any) -> None:
        self.repairs.append(kwargs)

    def add_feature(self, **kwargs: Any) -> None:
        self.features.append(kwargs)

    def add_test(self, name: str, command: str, result: dict[str, Any] | None,
                 environment: str = "", reason: str = "") -> None:
        entry = classify_test(result, reason)
        self.tests.append(
            {
                "name": name,
                "command": command,
                "environment": environment,
                **entry,
            }
        )

    def add_security(self, check: str, outcome: str, detail: str = "") -> None:
        self.security.append({"check": check, "outcome": outcome, "detail": detail})

    def set_status(self, feature: str, status: str) -> None:
        self.statuses[feature] = status

    def to_dict(self) -> dict[str, Any]:
        """Zbuduj raport.

        Bezpieczeństwo: ścieżka workspace jest daną wewnętrzną serwera i nie
        jest ujawniana w odpowiedzi API. Gałąź i commit pozostają, bo opisują
        kontekst zmiany i nie ujawniają struktury systemu plików.
        Ustaw `include_internal_details=True` wyłącznie dla raportu pisanego
        lokalnie na dysk, nigdy dla odpowiedzi HTTP.
        """
        return {
            "generated_at": datetime.now(timezone.utc).isoformat(),
            "workspace": self.workspace if self.include_internal_details else "(redacted)",
            "branch": self.branch,
            "base_commit": self.base_commit,
            "repairs": self.repairs,
            "features": self.features,
            "tests": self.tests,
            "security": self.security,
            "blockers": self.blockers,
            "statuses": self.statuses,
        }


def render_markdown(report: dict[str, Any]) -> str:
    """Zbuduj raport w Markdown z danych wykonanych operacji."""
    lines: list[str] = []
    lines.append("# RAPORT SILNIKU ROZWOJU NEXUS")
    lines.append("")
    lines.append("Wygenerowano: " + str(report.get("generated_at", "")))
    lines.append("")
    lines.append("## A. Informacje o pracy")
    lines.append("")
    lines.append("- Workspace: `{}`".format(report.get("workspace", "")))
    lines.append("- Gałąź: `{}`".format(report.get("branch", "")))
    lines.append("- Commit bazowy: `{}`".format(report.get("base_commit", "")))
    lines.append("")

    repairs = report.get("repairs") or []
    lines.append("## C. Naprawione błędy")
    lines.append("")
    if not repairs:
        lines.append("Brak wykonanych napraw w tym przebiegu.")
    for item in repairs:
        lines.append("### {}".format(item.get("title", "Naprawa")))
        lines.append("")
        lines.append("- Problem: {}".format(item.get("problem", "")))
        lines.append("- Przyczyna: {}".format(item.get("root_cause", "")))
        lines.append("- Sposób naprawy: {}".format(item.get("fix", "")))
        lines.append("- Pliki: {}".format(", ".join(item.get("files", []))))
        lines.append("")

    features = report.get("features") or []
    lines.append("## D. Dodane funkcje")
    lines.append("")
    if not features:
        lines.append("Brak dodanych funkcji w tym przebiegu.")
    for item in features:
        lines.append("### {}".format(item.get("title", "Funkcja")))
        lines.append("")
        lines.append("- Opis: {}".format(item.get("summary", "")))
        lines.append("- Pliki: {}".format(", ".join(item.get("files", []))))
        lines.append("- Testy: {}".format(", ".join(item.get("test_files", []))))
        lines.append("- Status: {}".format(item.get("status", "")))
        lines.append("")

    lines.append("## E. Testy")
    lines.append("")
    tests = report.get("tests") or []
    if not tests:
        lines.append("Brak uruchomionych testów.")
    for item in tests:
        lines.append("### {}".format(item.get("name", "Test")))
        lines.append("")
        lines.append("- Status: {}".format(item.get("status", "")))
        lines.append("- Komenda: `{}`".format(item.get("command", "")))
        lines.append("- Środowisko: {}".format(item.get("environment", "")))
        details = item.get("details") or {}
        if details:
            lines.append(
                "- Wynik: {} zaliczonych, {} niezaliczonych, {} pominiętych".format(
                    details.get("tests_passed", 0),
                    details.get("tests_failed", 0),
                    details.get("tests_skipped", 0),
                )
            )
            if details.get("stdout_tail"):
                lines.append("")
                lines.append("```")
                lines.append(str(details["stdout_tail"])[-1200:])
                lines.append("```")
        if item.get("reason"):
            lines.append("- Przyczyna nieuruchomienia/porażki: {}".format(item["reason"]))
        lines.append("")

    lines.append("## F. Bezpieczeństwo")
    lines.append("")
    for item in report.get("security") or []:
        lines.append(
            "- **{}**: {}{}".format(
                item.get("check", ""),
                item.get("outcome", ""),
                (" — " + item["detail"]) if item.get("detail") else "",
            )
        )
    if not report.get("security"):
        lines.append("Brak wykonanych sprawdzeń bezpieczeństwa.")

    lines.append("")
    lines.append("## G. Status funkcji")
    lines.append("")
    for name, status in (report.get("statuses") or {}).items():
        lines.append("- {}: **{}**".format(name, status))

    lines.append("")
    lines.append("## H. Problemy i ograniczenia")
    lines.append("")
    blockers = report.get("blockers") or []
    if blockers:
        for item in blockers:
            lines.append("- " + item)
    else:
        lines.append("Nie zgłoszono blokad.")

    lines.append("")
    return "\n".join(lines)


def write_report(
    path: Path,
    report: dict[str, Any],
    *,
    include_internal_details: bool = True,
) -> Path:
    """Zapisz raport na dysk.

    Domyślnie raport plikowy zachowuje ścieżkę workspace, bo leży lokalnie na
    serwerze i służy diagnostyce. Odpowiedź HTTP przechodzi przez `to_dict()`
    bez tej flagi i ma workspace zredagowany.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(report)
    if not include_internal_details:
        payload["workspace"] = "(redacted)"
    path.write_text(render_markdown(payload), encoding="utf-8")
    path.with_suffix(path.suffix + ".json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path
