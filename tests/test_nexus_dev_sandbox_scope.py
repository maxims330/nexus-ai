"""Testy zakresu dostępu ControlledWorkspace.

Cel: udowodnić, że silnik nie może czytać ani pisać plików poza
dozwolonym obszarem projektu, w szczególności że nie da się użyć
`allow_outside_prefixes=True` jako furtki do dowolnego pliku.

Uwaga bezpieczeństwa: `allow_outside_prefixes=True` pomija wyłącznie
sprawdzenie prefiksów (potrzebne do snapshotu plików najwyższego poziomu),
ale NIE pomija sprawdzenia `..`, ścieżek absolutnych ani dowiązań.
Te testy to weryfikują.
"""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path

from nexus_dev.errors import WorkspaceViolation
from nexus_dev.sandbox import (
    ALLOWED_PREFIXES,
    ALLOWED_ROOT_FILES,
    ControlledWorkspace,
    is_allowed_target,
    normalise_relative_path,
)


class WorkspaceScopeTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="nexus-scope-")
        self.root = Path(self._tmp.name) / "workspace"
        for name in ("nexus_ui", "nexus_core", "nexus_ghost", "nexus_dev",
                     "backend", "tests"):
            (self.root / name).mkdir(parents=True, exist_ok=True)
        self.ws = ControlledWorkspace(self.root)
        # Cel poza workspace, którym próbujemy kusić silnik.
        self.outside = Path(self._tmp.name) / "outside.txt"
        self.outside.write_text("SEKRET\n", encoding="utf-8")

    def tearDown(self):
        self._tmp.cleanup()

    # -- ścieżki absolutne i .. ------------------------------------------
    def test_absolute_path_rejected_even_with_prefix_bypass(self):
        with self.assertRaises(WorkspaceViolation):
            self.ws.resolve_target(str(self.outside), allow_outside_prefixes=True)

    def test_parent_traversal_rejected_even_with_prefix_bypass(self):
        for evil in (
            "../outside.txt",
            "backend/../../outside.txt",
            "nexus_dev/../../../etc/passwd",
            "tests/../../outside.txt",
        ):
            with self.assertRaises(WorkspaceViolation, msg=evil):
                self.ws.resolve_target(evil, allow_outside_prefixes=True)

    def test_read_outside_workspace_impossible(self):
        with self.assertRaises(WorkspaceViolation):
            self.ws.read_text("../outside.txt")
        with self.assertRaises(WorkspaceViolation):
            self.ws.read_text(str(self.outside))

    def test_write_outside_workspace_impossible(self):
        with self.assertRaises(WorkspaceViolation):
            self.ws.write_text("../outside.txt", "NADPISANE\n")
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "SEKRET\n")

    # -- prefiksy --------------------------------------------------------
    def test_disallowed_prefixes_blocked_without_bypass(self):
        for evil in ("scripts/x.py", "docs/x.md", "public/x.js", "app/x.py"):
            with self.assertRaises(WorkspaceViolation, msg=evil):
                self.ws.resolve_target(evil)

    def test_allowed_prefixes_permitted(self):
        for allowed in ALLOWED_PREFIXES:
            path = allowed.rstrip("/") + "/probe.py"
            self.assertTrue(is_allowed_target(path), path)
            self.ws.resolve_target(path)

    def test_allowed_root_files_permitted(self):
        for name in ALLOWED_ROOT_FILES:
            self.assertTrue(is_allowed_target(name), name)

    def test_root_file_not_on_list_is_blocked(self):
        with self.assertRaises(WorkspaceViolation):
            self.ws.resolve_target("render.yaml")
        with self.assertRaises(WorkspaceViolation):
            self.ws.resolve_target(".env")

    # -- elementy zabronione ---------------------------------------------
    def test_forbidden_path_parts_blocked(self):
        for evil in (".git/config", ".github/workflows/x.yml", "backend/__pycache__/x.pyc"):
            with self.assertRaises(WorkspaceViolation, msg=evil):
                self.ws.resolve_target(evil, allow_outside_prefixes=True)

    def test_nul_byte_rejected(self):
        with self.assertRaises(WorkspaceViolation):
            normalise_relative_path("backend/evil\x00.py")

    # -- dowiązania symboliczne ------------------------------------------
    def test_symlink_pointing_outside_is_rejected(self):
        link = self.root / "backend" / "escape.py"
        try:
            os.symlink(self.outside, link)
        except (OSError, NotImplementedError):
            self.skipTest("Środowisko nie wspiera dowiązań symbolicznych")

        with self.assertRaises(WorkspaceViolation):
            self.ws.write_text("backend/escape.py", "X = 1\n")
        # Zawartość celu poza workspace pozostaje nietknięta.
        self.assertEqual(self.outside.read_text(encoding="utf-8"), "SEKRET\n")

    def test_symlinked_directory_escape_is_rejected(self):
        outside_dir = Path(self._tmp.name) / "outside_dir"
        outside_dir.mkdir()
        (outside_dir / "target.py").write_text("ORIGINAL\n", encoding="utf-8")
        link_dir = self.root / "nexus_dev" / "linked"
        try:
            os.symlink(outside_dir, link_dir)
        except (OSError, NotImplementedError):
            self.skipTest("Środowisko nie wspiera dowiązań symbolicznych")

        with self.assertRaises(WorkspaceViolation):
            self.ws.write_text("nexus_dev/linked/target.py", "OVERWRITTEN\n")
        self.assertEqual(
            (outside_dir / "target.py").read_text(encoding="utf-8"), "ORIGINAL\n"
        )

    # -- zapis pozostaje w workspace -------------------------------------
    def test_successful_write_stays_inside_workspace(self):
        target = self.ws.write_text("backend/mod.py", "VALUE = 1\n")
        resolved = target.resolve()
        self.assertTrue(str(resolved).startswith(str(self.root.resolve())))
        self.assertEqual(target.read_text(encoding="utf-8"), "VALUE = 1\n")


class WorkspaceRootSafetyTests(unittest.TestCase):
    """Konstrukcja workspace nie może sama wprowadzić ucieczki."""

    def test_workspace_root_must_exist(self):
        with tempfile.TemporaryDirectory() as tmp:
            missing = Path(tmp) / "nope"
            with self.assertRaises(WorkspaceViolation):
                ControlledWorkspace(missing, create=False)

    def test_workspace_root_symlink_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            real = Path(tmp) / "real"
            real.mkdir()
            link = Path(tmp) / "link"
            try:
                os.symlink(real, link, target_is_directory=True)
            except (OSError, NotImplementedError):
                self.skipTest("Środowisko nie wspiera dowiązań symbolicznych")
            with self.assertRaises(WorkspaceViolation):
                ControlledWorkspace(link, create=False)

    def test_temp_workspace_is_isolated(self):
        ws = ControlledWorkspace.create_temp(prefix="nexus-iso-")
        try:
            self.assertTrue(ws.root.is_dir())
            self.assertNotIn("nexus-ai", str(ws.root))
        finally:
            ws.remove()
        self.assertFalse(ws.root.exists())


if __name__ == "__main__":
    unittest.main()
