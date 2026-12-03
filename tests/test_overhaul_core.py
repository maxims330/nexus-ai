"""Non-UI tests for NEXUS 0.4.0 overhaul modules."""
import ast
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui.themes import THEMES, THEME_ORDER, normalize_theme, label_to_key
from nexus_ui.storage import is_valid_backend_url, sanitize_history, sanitize_memory, DEFAULT_SETTINGS


def combined_ui_source() -> str:
    """Concatenate all nexus_ui Python modules for cross-file contract checks."""
    ui_dir = ROOT / "nexus_ui"
    parts = []
    for path in sorted(ui_dir.glob("*.py")):
        parts.append(path.read_text(encoding="utf-8"))
    parts.append((ROOT / "main.py").read_text(encoding="utf-8"))
    return "\n".join(parts)


class TestThemes(unittest.TestCase):
    def test_five_themes(self):
        self.assertEqual(len(THEMES), 5)
        self.assertEqual(set(THEME_ORDER), set(THEMES))

    def test_mint_default(self):
        self.assertEqual(normalize_theme(None), "mint")
        self.assertEqual(normalize_theme("nope"), "mint")

    def test_bloodline_alias(self):
        self.assertEqual(normalize_theme("bloodline"), "ember")

    def test_labels(self):
        self.assertEqual(label_to_key("INDIGO CORE"), "mint")
        self.assertEqual(label_to_key("DEEP SPACE"), "phantom")
        for key in THEME_ORDER:
            self.assertEqual(label_to_key(THEMES[key]["label"]), key)

    def test_indigo_accent_is_purple_dominant(self):
        r, g, b, a = THEMES["mint"]["accent"]
        self.assertGreater(b, g)
        self.assertGreater(b, r)
        self.assertGreater(b, 0.6)


class TestStorage(unittest.TestCase):
    def test_https_only(self):
        self.assertTrue(is_valid_backend_url("https://nexus-ai-backend-4z66.onrender.com"))
        self.assertFalse(is_valid_backend_url("http://example.com"))
        self.assertFalse(is_valid_backend_url("https://user:pass@host/"))

    def test_history(self):
        data = sanitize_history([
            {"role": "user", "content": " a "},
            {"role": "system", "content": "no"},
            {"role": "assistant", "content": "b"},
        ])
        self.assertEqual(len(data), 2)

    def test_memory(self):
        self.assertEqual(sanitize_memory([" x ", "", 1]), ["x"])


class TestAppSource(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.combined = combined_ui_source()
        cls.module_sources = {
            path.name: path.read_text(encoding="utf-8")
            for path in sorted((ROOT / "nexus_ui").glob("*.py"))
        }

    def test_all_modules_parse(self):
        for name, src in self.module_sources.items():
            with self.subTest(module=name):
                ast.parse(src)

    def test_app_ast(self):
        """Contract markers must exist somewhere in the modular package."""
        src = self.combined
        self.assertIn("request_in_progress", src)
        self.assertIn("SettingsDrawer", src)
        self.assertIn("probe_backend", src)
        self.assertIn("c_accent", src)
        self.assertIn("class ChatInput", src)
        self.assertIn("def is_valid_backend_url", src)
        self.assertIn('"theme": "mint"', src)
        self.assertIn("memory_snapshot = list(self.memory[:50])", src)
        self.assertIn('requests.post(base + "/chat"', src)
        self.assertNotIn("verify=False", src)

    def test_settings_drawer_defined_in_widgets(self):
        self.assertIn("class SettingsDrawer", self.module_sources["widgets.py"])

    def test_theme_colors_in_app_base(self):
        self.assertIn("c_accent", self.module_sources["app_base.py"])

    def test_probe_in_settings_mixin(self):
        self.assertIn("def probe_backend", self.module_sources["settings_mixin.py"])

    def test_send_guard_in_app(self):
        app_src = self.module_sources["app.py"]
        self.assertIn("request_in_progress", app_src)
        self.assertIn("_unlock_send", app_src)


if __name__ == "__main__":
    unittest.main()
