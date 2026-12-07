"""Phone personalization: themes, speech knobs, settings merge."""
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]


class PersonalizationUnitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Import phone.main without launching Kivy App UI.
        import os
        import sys

        phone_dir = str(ROOT / "phone")
        if phone_dir not in sys.path:
            sys.path.insert(0, phone_dir)
        # Avoid opening a window if Kivy tries.
        os.environ.setdefault("KIVY_NO_ARGS", "1")
        os.environ.setdefault("KIVY_NO_CONSOLELOG", "1")
        try:
            import main as phone_main  # noqa: WPS433
        except Exception as exc:  # pragma: no cover - environment without kivy
            raise unittest.SkipTest("kivy/phone.main unavailable: {}".format(exc)) from exc
        cls.phone = phone_main

    def test_theme_presets_cover_named_looks(self):
        names = self.phone.THEME_NAMES
        self.assertGreaterEqual(len(names), 11)
        self.assertEqual(names[0], "Nexus Noir")
        self.assertEqual(self.phone.DEFAULT_SETTINGS["theme"], "Nexus Noir")
        for name in (
            "Nexus Noir", "Karmazyn", "AMOLED", "Laguna", "Zorza", "Jasny", "Piasek",
            "Ember", "Graphite", "Forest", "Ocean",
        ):
            self.assertIn(name, self.phone.THEME_PRESETS)
            colors = self.phone.THEME_PRESETS[name]
            for key in (
                "c_bg",
                "c_accent",
                "c_text",
                "c_muted",
                "mark",
                "mark_core",
            ):
                self.assertIn(key, colors)
                self.assertEqual(len(colors[key]), 4)
        self.assertNotIn("Crimson Night", self.phone.THEME_PRESETS)

    def test_sync_module_colors_switches_accent(self):
        karmazyn = self.phone.THEME_PRESETS["Karmazyn"]["c_accent"]
        ember = self.phone.THEME_PRESETS["Ember"]["c_accent"]
        self.phone.sync_module_colors("Karmazyn")
        self.assertEqual(self.phone.C_ACCENT, karmazyn)
        self.phone.sync_module_colors("Ember")
        self.assertEqual(self.phone.C_ACCENT, ember)
        self.phone.sync_module_colors("Karmazyn")

    def test_default_settings_include_personalization_keys(self):
        for key in (
            "theme",
            "font_size",
            "speech_form",
            "speech_pace",
            "emoji_style",
            "answer_quality",
        ):
            self.assertIn(key, self.phone.DEFAULT_SETTINGS)
        self.assertEqual(self.phone.DEFAULT_SETTINGS["answer_quality"], "Dokładny")
        self.assertEqual(self.phone.DEFAULT_SETTINGS["emoji_style"], "Bez emoji")
        self.assertEqual(
            self.phone.DEFAULT_SETTINGS["api_url"],
            "https://nexus-ai-backend-4z66.onrender.com",
        )
        self.assertEqual(self.phone._QUALITY_API["Dokładny"], "precise")
        self.assertEqual(self.phone._QUALITY_API["Szybki"], "fast")

    def test_backend_wake_waits_long_enough_for_render_cold_start(self):
        self.assertGreaterEqual(self.phone.HEALTH_WAKE_TIMEOUT_SECONDS, 60)
        self.assertEqual(self.phone.HEALTH_WAKE_ATTEMPTS, 3)
        self.assertEqual(self.phone.HEALTH_WAKE_TIMEOUT, (8, 20))
        total_budget = (
            self.phone.HEALTH_WAKE_ATTEMPTS * sum(self.phone.HEALTH_WAKE_TIMEOUT)
            + 2 + 4
        )
        self.assertGreaterEqual(total_budget, 75)
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app.settings = {
            "api_url": "https://nexus-ai-backend-4z66.onrender.com"
        }
        response = Mock(status_code=200)
        response.json.return_value = {"models": [], "models_ready": False}
        with patch.object(self.phone.requests, "get", return_value=response) as request:
            with patch.object(self.phone.Clock, "schedule_once"):
                app._wake_backend()
        request.assert_called_once()
        self.assertEqual(
            request.call_args.kwargs["timeout"],
            self.phone.HEALTH_WAKE_TIMEOUT,
        )
        self.assertFalse(request.call_args.kwargs["allow_redirects"])
        self.assertTrue(app._backend_awake)

    def test_compose_instructions_includes_speech_personalization(self):
        app = self.phone.NexusApp.__new__(self.phone.NexusApp)
        app.settings = dict(self.phone.DEFAULT_SETTINGS)
        app.settings.update(
            {
                "custom_instructions": "Bądź konkretny.",
                "speech_form": "Pan/Pani",
                "speech_pace": "Dynamiczna",
                "emoji_style": "Bez emoji",
                "language": "Polski",
                "response_length": "Krótka",
                "creativity": "Precyzyjna",
                "memory_note": "",
                "pinned_facts": "",
            }
        )
        composed = self.phone.NexusApp._compose_instructions(app)
        self.assertIn("Bądź konkretny.", composed)
        self.assertIn("Pan/Pani", composed)
        self.assertIn("energiczny", composed.lower())
        self.assertIn("Nie używaj emoji", composed)

    def test_settings_kv_has_personalization_section(self):
        text = (ROOT / "phone" / "main.py").read_text(encoding="utf-8")
        self.assertIn('text: "PERSONALIZACJA"', text)
        self.assertIn("PersonalizeScreen", text)
        self.assertIn("open_personalize", text)
        self.assertIn('text: "Wygląd"', text)
        self.assertIn('text: "Czat"', text)
        self.assertIn('text: "Model"', text)
        self.assertIn("id: theme_cards", text)
        self.assertIn("id: accent_row", text)
        self.assertIn("id: chat_font_size", text)
        self.assertIn("id: speech_form", text)
        self.assertIn("id: answer_quality", text)
        self.assertIn("id: models_status", text)
        self.assertIn("app.c_accent", text)
        self.assertIn("app.bubble_font", text)


if __name__ == "__main__":
    unittest.main()
