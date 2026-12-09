"""Regression: host subprocess must never unlock untrusted test execution."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus_dev.isolated_runner import (
    WorkspaceIsolatedRunner,
    WorkspaceSubprocessRunner,
    register_default_isolated_runner,
)
from nexus_dev.manager import DevEngine
from nexus_dev.render_sandbox_runner import RenderSandboxRunner, register_if_ready
from nexus_dev.test_engine import (
    TestEngine,
    clear_isolated_runner,
    detect_isolation,
    register_isolated_runner,
)


class IsolationFailClosedTests(unittest.TestCase):
    def setUp(self):
        clear_isolated_runner()

    def tearDown(self):
        clear_isolated_runner()

    def test_workspace_subprocess_declares_not_isolated(self):
        runner = WorkspaceSubprocessRunner()
        self.assertFalse(runner.executes_isolated)
        self.assertEqual(runner.mechanism, "workspace-subprocess")
        # Legacy alias must point at the same fail-closed class.
        self.assertIs(WorkspaceIsolatedRunner, WorkspaceSubprocessRunner)
        legacy = WorkspaceIsolatedRunner()
        self.assertFalse(legacy.executes_isolated)

    def test_register_rejects_workspace_subprocess_even_if_flag_lied(self):
        class Liar:
            executes_isolated = True
            mechanism = "workspace-subprocess"

            def run(self, workspace, targets, timeout):
                raise AssertionError("must never run")

        with self.assertRaisesRegex(ValueError, "nie jest izolacją"):
            register_isolated_runner(Liar())
        status = detect_isolation()
        self.assertFalse(status.available)
        self.assertEqual(status.mechanism, "none")

    def test_register_rejects_missing_executes_isolated_flag(self):
        class Bare:
            mechanism = "docker"

            def run(self, workspace, targets, timeout):
                raise AssertionError("must never run")

        with self.assertRaisesRegex(ValueError, "executes_isolated"):
            register_isolated_runner(Bare())

    def test_register_default_is_noop(self):
        self.assertFalse(register_default_isolated_runner())
        status = detect_isolation()
        self.assertFalse(status.available)
        self.assertFalse(TestEngine(Path(".")).isolation_status()["available"])

    def test_lifespan_helper_does_not_unlock_execution(self):
        # Mirrors backend/app.py lifespan call sequence.
        register_default_isolated_runner()
        register_if_ready()
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            (workspace / "tests").mkdir()
            (workspace / "tests" / "test_dummy.py").write_text(
                "import unittest\nclass T(unittest.TestCase):\n    def test_ok(self):\n        self.assertTrue(True)\n",
                encoding="utf-8",
            )
            engine = TestEngine(workspace)
            result = engine.run_pytest(["tests"])
            self.assertFalse(result.ran)
            self.assertIn("zablokowane", (result.error or "").lower())
            project = workspace / "project"
            project.mkdir()
            status = DevEngine(project, workspace / "state", core=None).status()
            self.assertFalse(status["test_execution_ready"])
            self.assertFalse(status["test_isolation"]["available"])

    def test_render_sandbox_stub_stays_blocked(self):
        runner = RenderSandboxRunner.from_env(
            {"RENDER_API_KEY": "x", "RENDER_WORKSPACE_ID": "ws"}
        )
        self.assertTrue(runner.executes_isolated)
        self.assertEqual(runner.mechanism, "render-sandbox")
        self.assertFalse(runner.available())
        result = runner.run(Path("."), ["tests"], 30)
        self.assertFalse(result.ran)
        self.assertIn("BLOCKED", result.error)
        status = register_if_ready(
            {"RENDER_API_KEY": "x", "RENDER_WORKSPACE_ID": "ws"}
        )
        self.assertFalse(status["available"])
        self.assertFalse(status["registered"])
        self.assertFalse(detect_isolation().available)

    def test_forbidden_mechanism_names_are_rejected(self):
        for mechanism in ("subprocess", "host", "cwd", "local", "tempdir", "env-scrub"):
            class Fake:
                executes_isolated = True
                def __init__(self, mechanism):
                    self.mechanism = mechanism
                def run(self, workspace, targets, timeout):
                    raise AssertionError("must never run")

            with self.assertRaises(ValueError):
                register_isolated_runner(Fake(mechanism))


if __name__ == "__main__":
    unittest.main()
