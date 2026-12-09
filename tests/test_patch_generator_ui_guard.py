"""Autonaprawa must reject design/UI paths before git apply."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from nexus_ghost.controller import GhostHandController
from nexus_ghost.patch_generator import validate_unified_diff
from nexus_ghost.store import GhostHandStore


def _diff(path: str, body: str = "+x\n") -> str:
    return (
        f"diff --git a/{path} b/{path}\n"
        f"--- a/{path}\n"
        f"+++ b/{path}\n"
        "@@ -0,0 +1 @@\n"
        f"{body}"
    )


class PatchGeneratorUiGuardTests(unittest.TestCase):
    def test_allows_technical_phone_module(self):
        ok, reason = validate_unified_diff(_diff("phone/safe_json.py", "+SAFE=1\n"))
        self.assertTrue(ok, reason)

    def test_rejects_nexus_ui_tree(self):
        ok, reason = validate_unified_diff(_diff("nexus_ui/chat.py"))
        self.assertFalse(ok)
        self.assertIn("unsafe path", reason)

    def test_rejects_appearance_and_assets(self):
        for path in (
            "phone/appearance.py",
            "phone/assets/icon.png",
            "phone/assets/nexus_presplash.png",
            "phone/assets/fonts/Inter-Regular.ttf".replace(".ttf", ".png"),
        ):
            with self.subTest(path=path):
                ok, reason = validate_unified_diff(_diff(path))
                self.assertFalse(ok, path)
                self.assertIn("unsafe path", reason)

    def test_rejects_absolute_and_traversal_paths(self):
        cases = (
            "diff --git a/../../etc/passwd b/../../etc/passwd\n"
            "--- a/../../etc/passwd\n+++ b/../../etc/passwd\n@@ -0,0 +1 @@\n+x\n",
            "diff --git a/phone/main.py b/phone/main.py\n"
            "--- a/phone/main.py\n+++ b/../../../tmp/evil.py\n@@ -0,0 +1 @@\n+x\n",
            "diff --git a//tmp/evil.py b//tmp/evil.py\n"
            "--- a//tmp/evil.py\n+++ b//tmp/evil.py\n@@ -0,0 +1 @@\n+x\n",
        )
        for patch in cases:
            with self.subTest(patch=patch[:40]):
                ok, reason = validate_unified_diff(patch)
                self.assertFalse(ok)
                self.assertIn("unsafe path", reason)

    def test_apply_patch_rejects_ui_diff_without_touching_files(self):
        with tempfile.TemporaryDirectory() as root:
            workspace = Path(root)
            (workspace / "phone").mkdir()
            target = workspace / "phone" / "appearance.py"
            target.write_text("ORIGINAL = True\n", encoding="utf-8")
            # Minimal git repo so apply_patch can run git apply --check after validation.
            import subprocess

            subprocess.run(["git", "init"], cwd=workspace, check=True, capture_output=True)
            subprocess.run(["git", "add", "."], cwd=workspace, check=True, capture_output=True)
            subprocess.run(
                ["git", "commit", "-m", "init"],
                cwd=workspace,
                check=True,
                capture_output=True,
                env={
                    **dict(**{k: v for k, v in __import__("os").environ.items()}),
                    "GIT_AUTHOR_NAME": "t",
                    "GIT_AUTHOR_EMAIL": "t@t",
                    "GIT_COMMITTER_NAME": "t",
                    "GIT_COMMITTER_EMAIL": "t@t",
                },
            )
            store = GhostHandStore(workspace / "t.db")
            ctrl = GhostHandController(workspace, "sess", store)
            ctrl.worktree_path = workspace
            ctrl.confirmed_plan_id = "plan-ui"
            ctrl.pending_plan = {"plan_id": "plan-ui"}
            with patch.object(ctrl, "is_confirmed_for", return_value=True):
                applied = ctrl.apply_patch_in_worktree(
                    _diff("phone/appearance.py", "+HACKED=1\n"),
                    "plan-ui",
                )
            self.assertFalse(applied)
            self.assertEqual(target.read_text(encoding="utf-8"), "ORIGINAL = True\n")


if __name__ == "__main__":
    unittest.main()
