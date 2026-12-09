"""Nexus Noir palettes, accent tinting and the one-time appearance migration."""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "phone"))

import appearance  # noqa: E402

_KEYS = (
    "c_bg", "c_bg_top", "c_panel", "c_panel_hi", "c_assist", "c_user",
    "c_accent", "c_accent_dim", "c_text", "c_muted", "c_line", "mark", "mark_core",
)


class PaletteTests(unittest.TestCase):
    def test_default_is_nexus_noir_matching_presplash(self):
        self.assertEqual(appearance.DEFAULT_THEME, "Nexus Noir")
        self.assertIn("Nexus Noir", appearance.NOIR_PRESETS)
        bg = appearance.NOIR_PRESETS["Nexus Noir"]["c_bg"]
        self.assertEqual(tuple(round(c * 255) for c in bg[:3]), (0x0B, 0x0A, 0x10))
        # APK branding now comes from Ari nexus_ui assets; phone/appearance stays
        # available for legacy phone tests without owning buildozer.spec colors.

    def test_every_preset_has_all_keys_and_readable_text(self):
        for name, colors in appearance.NOIR_PRESETS.items():
            for key in _KEYS:
                self.assertEqual(len(colors[key]), 4, (name, key))
            self.assertGreaterEqual(
                appearance.contrast_ratio(colors["c_text"], colors["c_bg"]), 7.0, name
            )
            self.assertGreaterEqual(
                appearance.contrast_ratio(colors["c_muted"], colors["c_bg"]), 4.5, name
            )

    def test_accent_tint_changes_accent_only(self):
        base = appearance.NOIR_PRESETS["Nexus Noir"]
        tinted = appearance.with_accent(base, "gold")
        self.assertNotEqual(tinted["c_accent"], base["c_accent"])
        self.assertEqual(tinted["c_bg"], base["c_bg"])
        self.assertEqual(tinted["c_text"], base["c_text"])
        self.assertEqual(appearance.with_accent(base, "theme"), base)
        self.assertEqual(appearance.with_accent(base, "unknown"), base)

    def test_on_accent_picks_readable_text(self):
        self.assertEqual(appearance.on_accent_color(appearance.ACCENTS["gold"]["rgba"])[0], 0.11)
        self.assertEqual(appearance.on_accent_color((0.1, 0.1, 0.2, 1))[0], 0.98)

    def test_full_personalize_palette_covers_themes_and_accents(self):
        for name in (
            "Nexus Noir", "Noc", "AMOLED", "Indygo", "Szafir", "Mięta",
            "Las", "Ember", "Koral", "Grafit", "Sepia", "Perła",
        ):
            self.assertIn(name, appearance.NOIR_PRESETS)
        self.assertGreaterEqual(len(appearance.NOIR_PRESETS), 16)
        for key in (
            "theme", "violet", "indigo", "blue", "cyan", "teal", "green",
            "lime", "gold", "orange", "coral", "crimson", "rose", "magenta",
            "slate", "silver",
        ):
            self.assertIn(key, appearance.ACCENTS)
        self.assertGreaterEqual(len(appearance.ACCENTS), 16)
        self.assertEqual(appearance.canonicalize_theme("Graphite"), "Grafit")
        self.assertEqual(appearance.canonicalize_theme("Ocean"), "Szafir")
        self.assertEqual(appearance.canonicalize_theme("Forest"), "Las")


class MigrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
        try:
            import main as phone_main  # noqa: WPS433
        except Exception as exc:  # pragma: no cover - environment without kivy
            raise unittest.SkipTest("kivy unavailable: {}".format(exc)) from exc
        cls.phone = phone_main

    def _app(self, settings):
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app.settings = dict(settings)
        return app

    def test_old_crimson_default_moves_to_karmazyn(self):
        app = self._app({"theme": "Crimson Night", "assistant_name": "X"})
        self.phone.NexusApp._migrate_appearance(app)
        self.assertEqual(app.settings["theme"], "Karmazyn")
        self.assertEqual(app.settings["assistant_name"], "X")
        self.assertEqual(app.settings["ui_rev"], 6)
        self.assertFalse(app.settings["show_provenance"])
        self.assertTrue(app.settings["show_suggestions"])
        # explicit Karmazyn stays
        app.settings["theme"] = "Karmazyn"
        self.phone.NexusApp._migrate_appearance(app)
        self.assertEqual(app.settings["theme"], "Karmazyn")

    def test_invalid_values_fall_back(self):
        app = self._app({"theme": "nope", "accent": "nope", "ui_rev": 4})
        self.phone.NexusApp._migrate_appearance(app)
        self.assertEqual(app.settings["theme"], "Nexus Noir")
        self.assertEqual(app.settings["ui_rev"], 6)
        self.assertFalse(app.settings["show_provenance"])
        self.assertTrue(app.settings["show_suggestions"])
        app = self._app({"theme": "nope", "accent": "nope"})
        self.phone.NexusApp._migrate_appearance(app)
        self.assertEqual(app.settings["theme"], "Nexus Noir")
        self.assertEqual(app.settings["accent"], "theme")

    def test_restored_noir_catalog_has_light_and_sand(self):
        for name in ("Jasny", "Piasek", "Karmazyn"):
            self.assertIn(name, appearance.NOIR_PRESETS)

    def test_bundled_fonts_exist(self):
        for name in ("Inter-Regular.ttf", "Inter-SemiBold.ttf", "JetBrainsMono-Regular.ttf"):
            self.assertTrue((ROOT / "phone" / "assets" / "fonts" / name).is_file(), name)


if __name__ == "__main__":
    unittest.main()
