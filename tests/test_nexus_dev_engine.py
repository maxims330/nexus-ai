"""Testy regresyjne silnika NEXUS DEV."""

import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from nexus_dev.approval import ApprovalStore, fingerprint
from nexus_dev.errors import ApprovalInvalid, ContentChanged, WorkspaceViolation
from nexus_dev.sandbox import ControlledWorkspace, normalise_relative_path
from nexus_dev.validator import validate_change
from nexus_dev.test_engine import TestEngine, clean_environment


# --- sandbox / path traversal -------------------------------------------

@pytest.mark.parametrize(
    "bad_path",
    [
        "/etc/passwd",
        "../../etc/passwd",
        "backend/../../etc/passwd",
        "C:/Windows/system32/cmd.exe",
        "nexus_core/../../secrets.txt",
        ".git/config",
        ".github/workflows/hack.yml",
        "",
        "   ",
    ],
)
def test_rejects_unsafe_paths(bad_path):
    with pytest.raises(WorkspaceViolation):
        normalise_relative_path(bad_path)


@pytest.mark.parametrize(
    "good_path",
    ["nexus_ui/app.py", "backend/app.py", "tests/test_x.py", "main.py", "nexus_dev/manager.py"],
)
def test_accepts_safe_paths(good_path):
    assert normalise_relative_path(good_path) == good_path


def test_write_outside_workspace_is_blocked(tmp_path):
    ws = ControlledWorkspace(tmp_path / "work")
    with pytest.raises(WorkspaceViolation):
        ws.write_text("../escaped.py", "x = 1")
    assert not (tmp_path / "escaped.py").exists()


def test_write_outside_allowed_prefixes_blocked(tmp_path):
    ws = ControlledWorkspace(tmp_path / "work")
    with pytest.raises(WorkspaceViolation):
        ws.write_text("scripts/evil.py", "x = 1")


def test_write_and_read_roundtrip(tmp_path):
    ws = ControlledWorkspace(tmp_path / "work")
    ws.write_text("backend/mod.py", "VALUE = 7\n")
    assert ws.read_text("backend/mod.py") == "VALUE = 7\n"


def test_snapshot_restore_recovers_content(tmp_path):
    ws = ControlledWorkspace(tmp_path / "work")
    ws.write_text("backend/mod.py", "OLD = 1\n")
    snap = ws.snapshot(["backend/mod.py"])
    ws.write_text("backend/mod.py", "NEW = 2\n")
    ws.restore(snap)
    assert ws.read_text("backend/mod.py") == "OLD = 1\n"


def test_snapshot_restore_removes_new_file(tmp_path):
    ws = ControlledWorkspace(tmp_path / "work")
    snap = ws.snapshot(["backend/new.py"])
    ws.write_text("backend/new.py", "X = 1\n")
    assert ws.read_text("backend/new.py") is not None
    ws.restore(snap)
    assert ws.read_text("backend/new.py") is None


def test_symlink_escape_blocked(tmp_path):
    ws = ControlledWorkspace(tmp_path / "work")
    outside = tmp_path / "outside"
    outside.mkdir()
    link = ws.root / "backend"
    link.mkdir()
    try:
        (link / "escape.py").symlink_to(outside / "target.py")
    except (OSError, NotImplementedError):
        pytest.skip("Środowisko nie wspiera dowiązań symbolicznych")
    with pytest.raises(WorkspaceViolation):
        ws.write_text("backend/escape.py", "x = 1")


# --- walidator ----------------------------------------------------------

def test_validator_rejects_syntax_error():
    report = validate_change({"backend/bad.py": "def broken(:\n    pass\n"})
    assert not report.ok
    assert any("składni" in e for e in report.errors)


def test_validator_accepts_clean_code():
    report = validate_change({"backend/ok.py": "def add(a, b):\n    return a + b\n"})
    assert report.ok


def test_validator_flags_os_system():
    report = validate_change({"backend/x.py": "import os\nos.system('rm -rf /')\n"})
    assert any("os.system" in w for w in report.warnings)


def test_validator_flags_shell_true():
    report = validate_change(
        {"backend/x.py": "import subprocess\nsubprocess.run('ls', shell=True)\n"}
    )
    assert any("shell=True" in w for w in report.warnings)


def test_validator_rejects_forbidden_path():
    report = validate_change({".github/workflows/x.yml": "name: hack\n"})
    assert not report.ok


def test_validator_rejects_empty_change():
    report = validate_change({})
    assert not report.ok


# --- approval -----------------------------------------------------------

def _store(tmp_path):
    return ApprovalStore(tmp_path / "approvals.db")


def test_approval_requires_token(tmp_path):
    store = _store(tmp_path)
    files = {"backend/a.py": "A = 1\n"}
    store.create("c1", {"files": files})
    with pytest.raises(ApprovalInvalid):
        store.consume("c1", "wrong-token", files)


def test_approval_token_is_single_use(tmp_path):
    store = _store(tmp_path)
    files = {"backend/a.py": "A = 1\n"}
    token = store.create("c1", {"files": files})
    store.consume("c1", token, files)
    with pytest.raises(ApprovalInvalid):
        store.consume("c1", token, files)


def test_content_change_invalidates_approval(tmp_path):
    store = _store(tmp_path)
    files = {"backend/a.py": "A = 1\n"}
    token = store.create("c1", {"files": files})
    with pytest.raises(ContentChanged):
        store.consume("c1", token, {"backend/a.py": "A = 999\n"})


def test_rejected_change_cannot_be_applied(tmp_path):
    store = _store(tmp_path)
    files = {"backend/a.py": "A = 1\n"}
    token = store.create("c1", {"files": files})
    store.reject("c1", token, "nie")
    with pytest.raises(ApprovalInvalid):
        store.consume("c1", token, files)


def test_expired_approval_rejected(tmp_path):
    store = _store(tmp_path)
    files = {"backend/a.py": "A = 1\n"}
    token = store.create("c1", {"files": files}, ttl=1)
    time.sleep(1.2)
    with pytest.raises(ApprovalInvalid):
        store.consume("c1", token, files)


def test_fingerprint_changes_with_content():
    a = fingerprint({"backend/a.py": "A = 1\n"})
    b = fingerprint({"backend/a.py": "A = 2\n"})
    assert a != b


def test_fingerprint_order_independent():
    a = fingerprint({"b.py": "1", "a.py": "2"})
    b = fingerprint({"a.py": "2", "b.py": "1"})
    assert a == b


def test_concurrent_consume_only_one_wins(tmp_path):
    store = _store(tmp_path)
    files = {"backend/a.py": "A = 1\n"}
    token = store.create("c1", {"files": files})
    outcomes = []

    def attempt():
        try:
            store.consume("c1", token, files)
            outcomes.append("ok")
        except ApprovalInvalid:
            outcomes.append("rejected")

    threads = [threading.Thread(target=attempt) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert outcomes.count("ok") == 1


# --- test engine --------------------------------------------------------

def test_clean_environment_strips_secrets(monkeypatch):
    env = {
        "OPENROUTER_API_KEY": "secret",
        "NEXUS_GITHUB_TOKEN": "secret",
        "NEXUS_CLIENT_TOKEN": "secret",
        "HTTPS_PROXY": "http://proxy",
        "PATH": "/usr/bin",
    }
    cleaned = clean_environment(env)
    assert "OPENROUTER_API_KEY" not in cleaned
    assert "NEXUS_GITHUB_TOKEN" not in cleaned
    assert "HTTPS_PROXY" not in cleaned
    assert cleaned["PATH"] == "/usr/bin"


def test_test_engine_reports_missing_targets(tmp_path):
    engine = TestEngine(tmp_path)
    result = engine.run_pytest(["does-not-exist"])
    assert not result.ran
    assert not result.passed


def test_test_engine_runs_real_tests(tmp_path):
    """Realne uruchomienie testów: pytest, a bez pytest — wbudowany runner."""
    import shutil
    from pathlib import Path

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_ok.py").write_text(
        "def test_one():\n    assert 1 + 1 == 2\n", encoding="utf-8"
    )
    runner = Path(__file__).resolve().parent.parent / "run_tests.py"
    if runner.is_file():
        shutil.copy(runner, tmp_path / "run_tests.py")
    engine = TestEngine(tmp_path, timeout=120)
    result = engine.run_pytest(["tests"])
    assert result.ran, "testy nie zostały uruchomione: " + result.error
    assert result.error == ""
    assert result.passed
    assert result.tests_passed >= 1


def test_test_engine_reports_failure_as_failure(tmp_path):
    """Test, który nie przechodzi, musi być zaraportowany jako porażka."""
    import shutil
    from pathlib import Path

    (tmp_path / "tests").mkdir()
    (tmp_path / "tests" / "test_bad.py").write_text(
        "def test_fails():\n    assert False\n", encoding="utf-8"
    )
    runner = Path(__file__).resolve().parent.parent / "run_tests.py"
    if runner.is_file():
        shutil.copy(runner, tmp_path / "run_tests.py")
    engine = TestEngine(tmp_path, timeout=120)
    result = engine.run_pytest(["tests"])
    assert result.ran
    assert not result.passed
    assert result.tests_failed >= 1
