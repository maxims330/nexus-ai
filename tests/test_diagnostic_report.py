"""Source-level checks for the redacted device diagnostic report."""
import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_diagnostic_report_method_exists_and_redacts():
    src = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")
    ast.parse(src)
    assert "def write_device_diagnostic_report" in src
    assert "nexus-diagnostic-report.txt" in src
    assert "[REDACTED]" in src
    assert "Client token present" in src
    assert "super-secret" not in src  # no hardcoded secrets
    assert "app.nexusai.mobile" in src


def test_plus_menu_includes_diagnostic_option():
    src = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")
    assert "Raport diagnostyczny" in src
    assert "write_device_diagnostic_report" in src
