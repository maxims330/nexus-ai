"""Regression tests for complete, secret-free NEXUS DEV workspaces."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus_dev.errors import WorkspaceViolation
from nexus_dev.manager import DevEngine
from nexus_dev.sandbox import ControlledWorkspace
from nexus_dev.test_engine import TestEngine


class NexusDevWorkspaceSnapshotTests(unittest.TestCase):
    def make_source(self, root):
        source = Path(root) / "source"
        (source / "backend").mkdir(parents=True)
        (source / "tests").mkdir()
        (source / "backend" / "app.py").write_text("VALUE = 'before'\n", encoding="utf-8")
        (source / "tests" / "test_app.py").write_text(
            "def test_app():\n    assert True\n", encoding="utf-8"
        )
        (source / "README.md").write_text("project context\n", encoding="utf-8")
        return source

    def test_create_temp_copies_project_context_and_existing_file_baseline(self):
        with tempfile.TemporaryDirectory() as root:
            source = self.make_source(root)
            work = ControlledWorkspace.create_temp(source_root=source)
            try:
                self.assertEqual(work.read_text("backend/app.py"), "VALUE = 'before'\n")
                self.assertIsNotNone(work.read_text("tests/test_app.py"))
                self.assertEqual(work.read_text("README.md"), "project context\n")

                snapshot = work.snapshot(["backend/app.py", "backend/new.py"])
                work.write_text("backend/app.py", "VALUE = 'after'\n")
                work.write_text("backend/new.py", "NEW = True\n")
                work.restore(snapshot)

                self.assertEqual(work.read_text("backend/app.py"), "VALUE = 'before'\n")
                self.assertIsNone(work.read_text("backend/new.py"))
                self.assertEqual(
                    (source / "backend" / "app.py").read_text(encoding="utf-8"),
                    "VALUE = 'before'\n",
                )
            finally:
                work.remove()

    def test_project_copy_excludes_credentials_and_vcs_metadata(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "source"
            (source / "backend").mkdir(parents=True)
            (source / ".git").mkdir()
            (source / "secrets").mkdir()
            (source / "backend" / "app.py").write_text("SAFE = True\n", encoding="utf-8")
            (source / ".env").write_text("API_TOKEN=do-not-copy\n", encoding="utf-8")
            (source / ".env.production").write_text("SECRET=do-not-copy\n", encoding="utf-8")
            (source / ".git" / "config").write_text("[remote]\n", encoding="utf-8")
            (source / "secrets" / "service.json").write_text("SECRET=do-not-copy\n", encoding="utf-8")
            (source / "client.pem").write_text("PRIVATE KEY\n", encoding="utf-8")

            work = ControlledWorkspace.create_temp(source_root=source)
            try:
                self.assertEqual(work.read_text("backend/app.py"), "SAFE = True\n")
                self.assertFalse((work.root / ".env").exists())
                self.assertFalse((work.root / ".env.production").exists())
                self.assertFalse((work.root / ".git").exists())
                self.assertFalse((work.root / "secrets").exists())
                self.assertFalse((work.root / "client.pem").exists())
            finally:
                work.remove()

    def test_project_copy_does_not_follow_symlinked_files(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "source"
            source.mkdir()
            outside = Path(root) / "outside.txt"
            outside.write_text("SECRET\n", encoding="utf-8")
            try:
                (source / "linked.txt").symlink_to(outside)
            except (OSError, NotImplementedError):
                self.skipTest("Środowisko nie wspiera dowiązań symbolicznych")

            (source / "safe.py").write_text("SAFE = True\n", encoding="utf-8")
            work = ControlledWorkspace.create_temp(source_root=source)
            try:
                self.assertEqual(work.read_text("safe.py"), "SAFE = True\n")
                self.assertFalse((work.root / "linked.txt").exists())
            finally:
                work.remove()

    def test_dev_status_reports_test_execution_as_blocked_without_runner(self):
        from nexus_dev.test_engine import clear_isolated_runner

        clear_isolated_runner()
        with tempfile.TemporaryDirectory() as root:
            project = Path(root) / "project"
            project.mkdir()
            engine = DevEngine(project, Path(root) / "state", core=None)
            status = engine.status()
            self.assertFalse(status["test_execution_ready"])
            self.assertFalse(status["test_isolation"]["available"])
            self.assertFalse(status["repair_capabilities"]["production_changes"])
            self.assertTrue(status["repair_capabilities"]["workspace_changes_require_approval"])

    def test_test_execution_remains_blocked_without_a_real_runner(self):
        from nexus_dev.test_engine import clear_isolated_runner

        clear_isolated_runner()
        with tempfile.TemporaryDirectory() as root:
            status = TestEngine(Path(root)).isolation_status()
            self.assertFalse(status["available"])
            self.assertEqual(status["mechanism"], "none")
            self.assertIn("runnera izolacji", status["reason"])

    def test_project_copy_enforces_file_count_limit_and_cleans_up(self):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root) / "source"
            source.mkdir()
            (source / "a.py").write_text("A = 1\n", encoding="utf-8")
            (source / "b.py").write_text("B = 2\n", encoding="utf-8")
            temp_workspace = Path(root) / "work"
            def make_temp(prefix):
                temp_workspace.mkdir()
                return str(temp_workspace)

            with patch("nexus_dev.sandbox.tempfile.mkdtemp", side_effect=make_temp):
                with self.assertRaisesRegex(WorkspaceViolation, "limity"):
                    ControlledWorkspace.create_temp(source_root=source, max_files=1)
            self.assertFalse(temp_workspace.exists())


if __name__ == "__main__":
    unittest.main()
