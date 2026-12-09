"""Regression tests for complete, secret-free NEXUS DEV workspaces."""

from pathlib import Path

import pytest

from nexus_dev.errors import WorkspaceViolation\nfrom nexus_dev.sandbox import ControlledWorkspace


def test_create_temp_copies_project_context_and_existing_file_baseline(tmp_path):
    source = tmp_path / "source"
    (source / "backend").mkdir(parents=True)
    (source / "tests").mkdir()
    (source / "backend" / "app.py").write_text("VALUE = 'before'\\n", encoding="utf-8")
    (source / "tests" / "test_app.py").write_text("def test_app():\\n    assert True\\n", encoding="utf-8")
    (source / "README.md").write_text("project context\\n", encoding="utf-8")

    work = ControlledWorkspace.create_temp(source_root=source)
    try:
        assert work.read_text("backend/app.py") == "VALUE = 'before'\\n"
        assert work.read_text("tests/test_app.py") is not None
        assert work.read_text("README.md") == "project context\\n"

        snapshot = work.snapshot(["backend/app.py", "backend/new.py"])
        work.write_text("backend/app.py", "VALUE = 'after'\\n")
        work.write_text("backend/new.py", "NEW = True\\n")
        work.restore(snapshot)

        assert work.read_text("backend/app.py") == "VALUE = 'before'\\n"
        assert work.read_text("backend/new.py") is None
        # The source checkout is never modified by worktree operations.
        assert (source / "backend" / "app.py").read_text(encoding="utf-8") == "VALUE = 'before'\\n"
    finally:
        work.remove()


def test_project_copy_excludes_credentials_and_vcs_metadata(tmp_path):
    source = tmp_path / "source"
    (source / "backend").mkdir(parents=True)
    (source / ".git").mkdir()
    (source / "backend" / "app.py").write_text("SAFE = True\\n", encoding="utf-8")
    (source / ".env").write_text("API_TOKEN=do-not-copy\\n", encoding="utf-8")
    (source / ".env.production").write_text("SECRET=do-not-copy\\n", encoding="utf-8")
    (source / ".git" / "config").write_text("[remote]\\n", encoding="utf-8")

    work = ControlledWorkspace.create_temp(source_root=source)
    try:
        assert work.read_text("backend/app.py") == "SAFE = True\\n"
        assert not (work.root / ".env").exists()
        assert not (work.root / ".env.production").exists()
        assert not (work.root / ".git").exists()
    finally:
        work.remove()


def test_project_copy_does_not_follow_symlinked_files(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    outside = tmp_path / "outside.txt"
    outside.write_text("SECRET\\n", encoding="utf-8")
    try:
        (source / "linked.txt").symlink_to(outside)
    except (OSError, NotImplementedError):
        pytest.skip("Środowisko nie wspiera dowiązań symbolicznych")

    (source / "safe.py").write_text("SAFE = True\\n", encoding="utf-8")
    work = ControlledWorkspace.create_temp(source_root=source)
    try:
        assert work.read_text("safe.py") == "SAFE = True\\n"
        assert not (work.root / "linked.txt").exists()
    finally:
        work.remove()


def test_project_copy_enforces_file_count_limit(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    (source / "a.py").write_text("A = 1\\n", encoding="utf-8")
    (source / "b.py").write_text("B = 2\\n", encoding="utf-8")

    path_before = set(tmp_path.iterdir())
    with pytest.raises(Exception, match="limity"):
        ControlledWorkspace.create_temp(source_root=source, max_files=1)
    # Failed copy removes its temporary workspace.
    assert set(tmp_path.iterdir()) == path_before
