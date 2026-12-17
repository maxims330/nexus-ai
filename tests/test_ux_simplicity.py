"""Static checks for 0.4.2 simplicity UX (message menus, model pill, settings)."""
import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(*parts: str) -> str:
    return (ROOT.joinpath(*parts)).read_text(encoding="utf-8")


class TestMessageMenusActOnSelectedReply(unittest.TestCase):
    def test_render_history_passes_indexes(self):
        source = _read("nexus_ui", "app_base.py")
        self.assertIn("history_index=index", source)
        self.assertIn("def add_bubble(self, text: str, role: str, history_index=None)", source)

    def test_dots_menu_reuses_per_message_menu(self):
        source = _read("nexus_ui", "app.py")
        body = source.split("def open_message_menu(")[1].split("\n    def ")[0]
        self.assertIn("open_assistant_message_menu(index)", body)
        self.assertNotIn("Kopiuj ostatnią", body)
        self.assertNotIn("Ponów ostatnią", body)

    def test_assistant_menu_labels_are_short(self):
        source = _read("nexus_ui", "app.py")
        body = source.split("def open_assistant_message_menu(")[1].split("\n    def ")[0]
        self.assertIn('("copy", "Kopiuj"', body)
        self.assertIn('("refresh", "Ponów"', body)
        self.assertIn('("rename", "Edytuj"', body)

    def test_long_press_cancels_on_scroll(self):
        source = _read("nexus_ui", "widgets.py")
        entry = source.split("class ChatEntry")[1].split("class SplashScreen")[0]
        self.assertIn("def on_touch_move", entry)
        self.assertIn("abs(touch.dy)", entry)

    def test_long_press_ignored_while_streaming(self):
        source = _read("nexus_ui", "widgets.py")
        entry = source.split("class ChatEntry")[1].split("class SplashScreen")[0]
        menu = entry.split("def _open_context_menu")[1]
        self.assertIn("if self.streaming:", menu)


class TestModelPillSimplicity(unittest.TestCase):
    def test_pill_not_selectable_when_only_auto(self):
        base = _read("nexus_ui", "app_base.py")
        self.assertIn("model_selectable", base)
        self.assertIn("def _model_picker_available", base)
        mixin = _read("nexus_ui", "settings_mixin.py")
        sheet = mixin.split("def open_model_sheet(")[1].split("\n    def ")[0]
        self.assertIn("Model dobierany automatycznie", sheet)
        self.assertIn("_model_picker_available", sheet)

    def test_auto_pill_shows_assistant_name(self):
        source = _read("nexus_ui", "app_base.py")
        body = source.split("def _model_display_name(")[1].split("\n    def ")[0]
        self.assertNotIn("NEXUS Auto", body)
        self.assertIn('if model == "auto":', body)

    def test_kv_hides_chevron_when_not_selectable(self):
        kv = _read("nexus_ui", "kv_layout.py")
        block = kv.split("<ModelPill@")[1].split("<SendButton@")[0]
        self.assertIn("selectable:", block)
        self.assertIn("root.selectable", block)


class TestSettingsCopySimpler(unittest.TestCase):
    def test_settings_labels(self):
        kv = _read("nexus_ui", "kv_layout.py")
        settings = kv[kv.index("<SettingsScreen>:"):]
        self.assertIn('text: "Automatyczny"', settings)
        self.assertNotIn("Automatyczny (zalecany)", settings)
        self.assertIn('text: "Dokładniejsza odpowiedź"', settings)
        self.assertNotIn("Wiele modeli naraz", settings)
        self.assertIn('text: "Tryb odpowiedzi"', settings)
        self.assertNotIn("Odśwież listę modeli", settings)

    def test_single_option_spinner_skips_picker(self):
        source = _read("nexus_ui", "widgets.py")
        body = source.split("def _open_sheet(")[1].split("\n    def ")[0]
        self.assertIn("len(self.values) <= 1", body)

    def test_choice_picker_skips_single_option(self):
        source = _read("nexus_ui", "settings_actions.py")
        body = source.split("def open_choice_picker(")[1].split("\n    def ")[0]
        self.assertIn("len(values) <= 1", body)
        self.assertIn("auto_dismiss=True", body)

    def test_modules_still_parse(self):
        for rel in (
            "nexus_ui/app.py",
            "nexus_ui/app_base.py",
            "nexus_ui/widgets.py",
            "nexus_ui/settings_mixin.py",
            "nexus_ui/settings_actions.py",
            "nexus_ui/kv_layout.py",
        ):
            ast.parse(_read(*rel.split("/")))


if __name__ == "__main__":
    unittest.main()
