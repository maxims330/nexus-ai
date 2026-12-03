"""Lightweight checks that do not require Kivy display."""
import ast
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
UI_MODULES = (
    "nexus_ui/__init__.py",
    "nexus_ui/themes.py",
    "nexus_ui/storage.py",
    "nexus_ui/conversations.py",
    "nexus_ui/reply_quality.py",
    "nexus_ui/widgets.py",
    "nexus_ui/kv_layout.py",
    "nexus_ui/settings_mixin.py",
    "nexus_ui/settings_actions.py",
    "nexus_ui/app_base.py",
    "nexus_ui/app.py",
    "main.py",
)


def load_app_source() -> str:
    parts = []
    for name in UI_MODULES:
        path = ROOT / name
        if not path.is_file():
            raise FileNotFoundError(f"Missing NEXUS module: {name}")
        parts.append(path.read_text(encoding="utf-8"))
    return "\n".join(parts)


class TestMainPyStructure(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = load_app_source()
        for name in UI_MODULES:
            ast.parse((ROOT / name).read_text(encoding="utf-8"))

    def test_ast_parses(self):
        ast.parse(self.source)

    def test_five_themes_present(self):
        for name in ("mint", "reactor", "obsidian", "ember", "phantom"):
            self.assertIn('"%s"' % name, self.source)

    def test_default_theme_is_mint(self):
        self.assertIn('"theme": "mint"', self.source)

    def test_send_guard_present(self):
        self.assertIn("request_in_progress", self.source)
        self.assertIn("_unlock_send", self.source)

    def test_settings_actions_are_wired(self):
        self.assertIn("SettingsActionsMixin", self.source)
        self.assertIn("def select_theme_instant", self.source)
        self.assertIn("def autosave_profile_fields", self.source)
        self.assertIn("def save_connection_settings", self.source)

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
            "probe_backend",
            "ConversationStore",
            "new_conversation",
            "go_history",
            "go_settings",
            "copy_last_assistant",
            "retry_last",
            "open_plus_menu",
            "thinking_mode",
            "is_usable_reply",
        ):
            self.assertIn(name, self.source)

    def test_version_bumped(self):
        self.assertIn('__version__ = "1.0.9"', self.source)

    def test_hub_entry_removed(self):
        self.assertNotIn("go_hub", self.source)
        self.assertNotIn("HubScreen", self.source)

    def test_assistant_reply_context_menu_present(self):
        self.assertIn("open_assistant_message_menu", self.source)
        self.assertIn("_open_context_menu", self.source)


if __name__ == "__main__":
    unittest.main()
