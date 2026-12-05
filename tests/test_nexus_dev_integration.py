"""Testy integracyjne silnika NEXUS DEV: zatwierdzenie → apply → testy → rollback.

UWAGA o workspace: `approve()` celowo NIE zwraca klucza `workspace`
(redakcja absolutnej ścieżki). Testy czytają stan wewnętrzny silnika
przez `engine._applied[change_id]["workspace"].root`.

UWAGA o rollbacku: rollback wymaga tokenu zatwierdzenia tej samej zmiany.
Testy przekazują ten sam token — autoryzacja nie jest omijana.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from nexus_dev.errors import ApprovalInvalid, ApprovalRequired, ContentChanged
from nexus_dev.manager import DevEngine


def _applied_root(engine, change_id):
    """Katalog roboczy zmiany z wewnętrznego stanu silnika.

    `assert entry is not None` daje czytelny komunikat, gdy po restarcie
    workspace zniknął — zamiast `AttributeError` z `NoneType`.
    """
    entry = engine._applied[change_id]["workspace"]
    assert entry is not None, "workspace zmiany nie istnieje — rollback niemożliwy"
    return entry.root


@pytest.fixture()
def engine(tmp_path):
    workspace = tmp_path / "workspace"
    for name in ("nexus_ui", "nexus_core", "nexus_ghost", "nexus_dev", "backend", "tests"):
        (workspace / name).mkdir(parents=True)
    (workspace / "backend" / "app.py").write_text("OLD = 1\n", encoding="utf-8")
    return DevEngine(workspace, tmp_path / "state")


def _seed(engine, files, change_id="chg1"):
    return engine.approvals.create(change_id, {"kind": "repair", "files": files}), change_id


def test_apply_requires_valid_token(engine):
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    with pytest.raises(ApprovalInvalid):
        engine.approve(change_id, "not-the-token")


def test_unknown_change_is_rejected(engine):
    with pytest.raises(ApprovalRequired):
        engine.approve("nope", "token")


def test_approve_applies_change_in_isolated_workspace(engine):
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    result = engine.approve(change_id, token)
    assert result["applied"] is True
    # Redakcja: ścieżka robocza nie może wyciekać przez odpowiedź API.
    assert "workspace" not in result
    assert "workspace_id" in result
    applied = _applied_root(engine, change_id) / "backend" / "app.py"
    assert applied.read_text(encoding="utf-8") == "NEW = 2\n"
    # Oryginalny projekt pozostaje nietknięty.
    assert (engine.workspace / "backend" / "app.py").read_text(encoding="utf-8") == "OLD = 1\n"


def test_tampered_content_after_approval_is_refused(engine):
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    # Podmiana treści w bazie zgód symuluje zmianę po zatwierdzeniu.
    engine.approvals._lock.acquire()
    try:
        import json

        conn = engine.approvals._conn()
        row = conn.execute(
            "SELECT payload_json FROM dev_approvals WHERE change_id=?", (change_id,)
        ).fetchone()
        payload = json.loads(row["payload_json"])
        payload["files"]["backend/app.py"] = "TAMPERED = 3\n"
        conn.execute(
            "UPDATE dev_approvals SET payload_json=? WHERE change_id=?",
            (json.dumps(payload), change_id),
        )
        conn.commit()
        conn.close()
    finally:
        engine.approvals._lock.release()
    with pytest.raises(ContentChanged):
        engine.approve(change_id, token)


def test_second_apply_with_same_token_fails(engine):
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    engine.approve(change_id, token)
    with pytest.raises(ApprovalInvalid):
        engine.approve(change_id, token)


def test_rejected_change_never_applies(engine):
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    engine.reject(change_id, token, "użytkownik odrzucił")
    with pytest.raises(ApprovalInvalid):
        engine.approve(change_id, token)


def test_rollback_restores_previous_state(engine):
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    result = engine.approve(change_id, token)
    assert "workspace" not in result
    ws = _applied_root(engine, change_id)
    assert (ws / "backend" / "app.py").read_text(encoding="utf-8") == "NEW = 2\n"
    # Rollback wymaga tokenu zatwierdzenia tej samej zmiany.
    rolled = engine.rollback(change_id, token)
    assert rolled["rolled_back"] is True
    assert "backend/app.py" in rolled["restored"]
    assert not ws.exists()


def test_rollback_without_valid_token_changes_nothing(engine):
    """Regresja: brak prawidłowego tokenu nie może zmienić stanu.

    Wymagania:
    * `rolled_back` jest False,
    * zawartość workspace pozostaje niezmieniona,
    * snapshot pozostaje zapisany — odmowa nie niszczy stanu rollbacku.
    """
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    engine.approve(change_id, token)
    ws = _applied_root(engine, change_id)
    before = (ws / "backend" / "app.py").read_text(encoding="utf-8")

    refused = engine.rollback(change_id, "zly-token-000000")

    assert refused["rolled_back"] is False
    assert ws.exists(), "odmowa rollbacku nie może usuwać workspace"
    assert (ws / "backend" / "app.py").read_text(encoding="utf-8") == before
    assert engine.rollback_store.load_snapshot(change_id) is not None, (
        "odmowa rollbacku nie może usuwać snapshotu"
    )

    # Poprawny token nadal działa — odmowa nie zużyła uprawnienia.
    rolled = engine.rollback(change_id, token)
    assert rolled["rolled_back"] is True


def test_rollback_without_token_at_all_changes_nothing(engine):
    """Brak tokenu (domyślny pusty) również musi być odrzucony."""
    token, change_id = _seed(engine, {"backend/app.py": "NEW = 2\n"})
    engine.approve(change_id, token)
    ws = _applied_root(engine, change_id)
    before = (ws / "backend" / "app.py").read_text(encoding="utf-8")

    refused = engine.rollback(change_id)

    assert refused["rolled_back"] is False
    assert (ws / "backend" / "app.py").read_text(encoding="utf-8") == before
    assert engine.rollback_store.load_snapshot(change_id) is not None


def test_rollback_with_foreign_token_changes_nothing(engine):
    """Token innej zmiany nie uprawnia do wycofania tej zmiany."""
    token_a, change_a = _seed(engine, {"backend/app.py": "A = 1\n"}, change_id="foreign-a")
    token_b, change_b = _seed(
        engine, {"nexus_core/b.py": "B = 1\n"}, change_id="foreign-b"
    )
    engine.approve(change_a, token_a)
    engine.approve(change_b, token_b)
    ws_b = _applied_root(engine, change_b)
    before = (ws_b / "nexus_core" / "b.py").read_text(encoding="utf-8")

    refused = engine.rollback(change_b, token_a)

    assert refused["rolled_back"] is False
    assert (ws_b / "nexus_core" / "b.py").read_text(encoding="utf-8") == before
    assert engine.rollback_store.load_snapshot(change_b) is not None


def test_rollback_without_snapshot_reports_failure(engine):
    result = engine.rollback("never-applied", "T" * 32)
    assert result["rolled_back"] is False


def test_path_traversal_blocked_at_apply(engine):
    token, change_id = _seed(engine, {"../../etc/passwd": "root\n"})
    with pytest.raises(Exception):
        engine.approve(change_id, token)


def test_syntax_error_blocks_apply(engine):
    token, change_id = _seed(engine, {"backend/broken.py": "def x(:\n"})
    with pytest.raises(Exception):
        engine.approve(change_id, token)


def test_tests_run_in_isolated_copy(engine):
    import shutil

    files = {
        "nexus_core/feature.py": "def double(v):\n    return v * 2\n",
        "tests/test_feature.py": (
            "from nexus_core.feature import double\n\n"
            "def test_double():\n    assert double(2) == 4\n"
        ),
    }
    token, change_id = _seed(engine, files)
    engine.approve(change_id, token)
    runner = Path(__file__).resolve().parent.parent / "run_tests.py"
    if runner.is_file():
        shutil.copy(runner, _applied_root(engine, change_id) / "run_tests.py")
    outcome = engine.run_tests(change_id)
    assert outcome["status"] == "passed", outcome
    assert outcome["passed"] is True


def test_failing_tests_are_reported_as_failed(engine):
    import shutil

    files = {
        "nexus_core/feature.py": "def double(v):\n    return v\n",
        "tests/test_feature.py": (
            "from nexus_core.feature import double\n\n"
            "def test_double():\n    assert double(2) == 4\n"
        ),
    }
    token, change_id = _seed(engine, files)
    engine.approve(change_id, token)
    runner = Path(__file__).resolve().parent.parent / "run_tests.py"
    if runner.is_file():
        shutil.copy(runner, _applied_root(engine, change_id) / "run_tests.py")
    outcome = engine.run_tests(change_id)
    assert outcome["passed"] is False
    assert outcome["status"] == "failed"


def test_status_reports_real_state(engine):
    status = engine.status()
    assert status["git_available"] is False
    assert status["model_available"] is False
    assert "approval" in status["modules"]
    # Redakcja: status nie ujawnia absolutnej ścieżki workspace.
    assert status["workspace"] == "(redacted)"


def test_diagnose_reports_syntax_errors(engine):
    (engine.workspace / "backend" / "bad.py").write_text("def x(:\n", encoding="utf-8")
    diag = engine.diagnose()
    assert diag["syntax_ok"] is False
    assert diag["syntax_error_count"] >= 1
