"""Phone personalization: Nexus Noir appearance + accuracy quality knobs."""
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class PersonalizationUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import os
        import sys

        phone_dir = str(ROOT / "phone")
        if phone_dir not in sys.path:
            sys.path.insert(0, phone_dir)
        os.environ.setdefault("KIVY_NO_ARGS", "1")
        os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
        try:
            import appearance as phone_appearance  # noqa: WPS433
            import main as phone_main  # noqa: WPS433
        except Exception as exc:  # pragma: no cover
            raise unittest.SkipTest("kivy/phone unavailable: {}".format(exc)) from exc
        cls.appearance = phone_appearance
        cls.phone = phone_main

    def test_noir_themes_cover_named_looks(self):
        themes = self.appearance.THEMES
        self.assertGreaterEqual(len(themes), 4)
        self.assertIn("noir", themes)
        self.assertEqual(themes["noir"]["label"], "Nexus Noir")
        for key in ("bg", "accent", "text", "muted", "panel"):
            self.assertEqual(len(themes["noir"][key]), 4)

    def test_default_settings_include_noir_and_quality(self):
        defaults = self.phone.DEFAULT_SETTINGS
        for key in (
            "theme_id",
            "accent_id",
            "bubble_style",
            "font_scale",
            "density",
            "answer_quality",
        ):
            self.assertIn(key, defaults)
        self.assertEqual(defaults["theme_id"], "noir")
        self.assertEqual(defaults["answer_quality"], "Dokładny")
        self.assertEqual(self.phone._QUALITY_API["Dokładny"], "precise")
        self.assertEqual(self.phone._QUALITY_API["Szybki"], "fast")

    def test_migrate_keeps_answer_quality(self):
        migrated = self.appearance.migrate_settings(
            {"api_url": "https://example.com", "answer_quality": "Szybki"}
        )
        self.assertEqual(migrated["answer_quality"], "Szybki")
        self.assertEqual(migrated["theme_id"], "noir")

    def test_settings_kv_has_noir_personalization(self):
        text = (ROOT / "phone" / "main.py").read_text(encoding="utf-8")
        self.assertIn('text: "Personalizacja"', text)
        self.assertIn("open_personalize", text)
        self.assertIn("id: answer_quality", text)
        self.assertIn("id: theme_summary", text)
        self.assertIn("apply_appearance", text)
        self.assertIn("app.theme.accent", text)


if __name__ == "__main__":
    unittest.main()
