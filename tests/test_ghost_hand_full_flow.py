import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from nexus_ghost.chat_integration import handle_ghost_hand_message
from nexus_ghost.controller import GhostHandController
from nexus_ghost.store import GhostHandStore
import tempfile
from pathlib import Path


class FullFlowCorePassingTests(unittest.TestCase):
    def setUp(self):
        import subprocess
        self.tmp = Path(tempfile.mkdtemp())
        subprocess.run(["git", "init", "-b", "feature/nexus-models-ghost-hand"], cwd=self.tmp, check=True, capture_output=True)
        subprocess.run(["git", "config", "user.email", "t@example.com"], cwd=self.tmp, check=True)
        subprocess.run(["git", "config", "user.name", "T"], cwd=self.tmp, check=True)
        (self.tmp / "README.md").write_text("x\n")
        subprocess.run(["git", "add", "README.md"], cwd=self.tmp, check=True)
        subprocess.run(["git", "commit", "-m", "init"], cwd=self.tmp, check=True)
        self.store = GhostHandStore(self.tmp / "ghost.db")
        self.ctrl = GhostHandController(self.tmp, "a" * 64, self.store)

    def test_diagnostics_redact_tokens_and_include_logs(self):
        diag = self.ctrl.collect_diagnostics(
            logs="Authorization: Bearer supersecretvalue api_key=anothersecret sk-abcdefghijk or-v1-abcdefghijk"
        )
        self.assertTrue(diag["logs_provided"])
        self.assertIn("[REDACTED]", diag["logs_excerpt"])
        self.assertNotIn("supersecretvalue", diag["logs_excerpt"])
        self.assertNotIn("anothersecret", diag["logs_excerpt"])
        self.assertNotIn("sk-abcdefghijk", diag["logs_excerpt"])
        self.assertNotIn("or-v1-abcdefghijk", diag["logs_excerpt"])

    def test_plan_retains_source_context_for_patch_generation(self):
        source_dir = self.tmp / "nexus_ui"
        source_dir.mkdir()
        (source_dir / "app.py").write_text("def example():\\n    return True\\n")
        diag = self.ctrl.collect_diagnostics(logs="RuntimeError: example")
        plan = self.ctrl.analyze_and_plan("napraw błąd", diag)
        self.assertIn("nexus_ui/app.py", plan["diagnostics"]["source_context"])

    def test_passed_core_reaches_generator(self):
        """Prove the exact same CORE object is passed through to the generator."""
        core = MagicMock()
        core.answer = AsyncMock(return_value={"answer": "not a diff"})
        captured = {}

        async def fake_generate(plan, diag, core=None):
            captured["core"] = core
            return None

        with patch("nexus_ghost.chat_integration.generate_patch_for_plan", side_effect=fake_generate, create=True):
            # First create a plan so confirmation path is taken
            plan = self.ctrl.analyze_and_plan("napraw", self.ctrl.collect_diagnostics())
            # Do not pre-confirm; let the handler confirm
            loop = asyncio.new_event_loop()
            try:
                result = loop.run_until_complete(
                    handle_ghost_hand_message(
                        f"potwierdź plan_id: {plan['plan_id']}",
                        self.ctrl,
                        core=core,
                    )
                )
            finally:
                loop.close()

        self.assertIs(captured.get("core"), core)
        self.assertIsNotNone(result)
