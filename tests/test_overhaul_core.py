"""Non-UI tests for NEXUS 0.4.0 overhaul modules."""
import ast
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui.themes import THEMES, THEME_ORDER, normalize_theme, label_to_key
from nexus_ui.storage import is_valid_backend_url, sanitize_history, sanitize_memory, DEFAULT_SETTINGS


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
        self.assertEqual(label_to_key("MINT"), "mint")
        self.assertEqual(label_to_key("PHANTOM"), "phantom")

    def test_mint_accent_is_greenish(self):
        r, g, b, a = THEMES["mint"]["accent"]
        self.assertGreater(g, r)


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
    def test_app_ast(self):
        src = (ROOT / "nexus_ui" / "app.py").read_text(encoding="utf-8")
        ast.parse(src)
        self.assertIn("request_in_progress", src)
        self.assertIn("SettingsDrawer", src)
        self.assertIn("probe_backend", src)
        self.assertIn("c_accent", src)
        self.assertNotIn("verify=False", src)


if __name__ == "__main__":
    unittest.main()
