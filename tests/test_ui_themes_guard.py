"""Lightweight checks that do not require Kivy display."""
import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PART_NAMES = (
    "nexus_app_p1.py",
    "n_rest_1.py",
    "n_rest_2.py",
    "n_rest_3.py",
    "n_rest_4.py",
    "n_rest_5.py",
    "n_rest_6.py",
    "n_rest_7.py",
    "n_rest_8.py",
    "n_rest_9.py",
)


def load_app_source() -> str:
    """Prefer assembled split modules; fall back to monolithic main.py."""
    parts = []
    for name in PART_NAMES:
        path = ROOT / name
        if not path.is_file():
            monolithic = ROOT / "main.py"
            return monolithic.read_text(encoding="utf-8")
        parts.append(path.read_text(encoding="utf-8"))
    return "".join(parts)


class TestMainPyStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = load_app_source()
        cls.tree = ast.parse(cls.source)

    def test_ast_parses(self):
        self.assertIsInstance(self.tree, ast.Module)

    def test_five_themes_present(self):
        for name in ("mint", "reactor", "obsidian", "ember", "bloodline"):
            self.assertIn('"%s"' % name, self.source)

    def test_default_theme_is_mint(self):
        self.assertIn('"theme": "mint"', self.source)

    def test_send_guard_present(self):
        self.assertIn("request_in_progress", self.source)
        self.assertIn("_unlock_send", self.source)

    def test_drawer_present(self):
        self.assertIn("SettingsDrawer", self.source)
        self.assertIn("open_settings_drawer", self.source)

    def test_core_features_preserved(self):
        for name in (
            "open_memory_manager",
            "refresh_available_models",
            "confirm_clear_history",
            "is_valid_backend_url",
            "softinput_mode",
        ):
            self.assertIn(name, self.source)

    def test_version_bumped(self):
        self.assertIn('__version__ = "0.3.1"', self.source)


if __name__ == "__main__":
    unittest.main()
