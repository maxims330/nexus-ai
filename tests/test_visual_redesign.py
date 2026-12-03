import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestVisualRedesign(unittest.TestCase):
    def test_chat_links_are_tappable_and_prefer_chrome(self):
        widgets = (ROOT / "nexus_ui" / "widgets.py").read_text(encoding="utf-8")
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        self.assertIn("markup_content", widgets)
        self.assertIn("def open_link", widgets)
        self.assertIn('setPackage("com.android.chrome")', widgets)
        self.assertIn("on_ref_press: root.open_link(args[1])", kv)

    def test_indigo_theme_is_not_green(self):
        source = (ROOT / "nexus_ui" / "themes.py").read_text(encoding="utf-8")
        self.assertIn('"label":"INDIGO CORE"', source)
        self.assertIn('"accent":(0.285,0.185,0.690,1.0)', source)

    def test_vector_logo_and_launcher_assets_are_indigo(self):
        widgets = (ROOT / "nexus_ui" / "widgets.py").read_text(encoding="utf-8")
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        icon = (ROOT / "assets" / "nexus_icon.svg").read_text(encoding="utf-8")
        splash = (ROOT / "assets" / "nexus_background.svg").read_text(encoding="utf-8")
        self.assertIn("class NexusLogo", widgets)
        self.assertIn("class NexusIconButton", widgets)
        self.assertIn('icon: "history"', kv)
        self.assertIn('icon: "settings"', kv)
        self.assertIn('icon: "send"', kv)
        self.assertIn("#100a28", icon)
        self.assertIn("#100a25", splash)

    def test_legacy_symbol_icons_are_not_used_in_kv(self):
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        for glyph in ("⚙", "◷", "↑", "⌂", "☰", "➤"):
            self.assertNotIn(glyph, kv)

    def test_font_dependent_action_glyphs_are_removed(self):
        app = (ROOT / "nexus_ui" / "app.py").read_text(encoding="utf-8")
        actions = (ROOT / "nexus_ui" / "settings_actions.py").read_text(encoding="utf-8")
        for glyph in ("➤", "…", "◆", "✓", "○"):
            self.assertNotIn(glyph, app)
            self.assertNotIn(glyph, actions)

    def test_empty_chat_has_a_real_welcome_view(self):
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        base = (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8")
        self.assertIn("id: welcome_panel", kv)
        self.assertIn("NexusLogo:", kv)
        self.assertIn("INDIGO CORE", (ROOT / "nexus_ui" / "themes.py").read_text(encoding="utf-8"))
        self.assertIn("def _set_chat_empty_state", base)
        self.assertIn("def set_prompt", base)

    def test_quick_prompts_are_connected(self):
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        self.assertIn('app.set_prompt("Pomóż mi coś ogarnąć.', kv)
        self.assertIn('app.set_prompt("Przeanalizuj ten problem', kv)

    def test_composer_is_simplified(self):
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        composer = kv.split("id: composer", 1)[1].split("<HistoryScreen>", 1)[0]
        self.assertIn("app.open_plus_menu()", composer)
        self.assertIn("app.send_message()", composer)
        self.assertNotIn("app.open_message_menu()", composer)

    def test_settings_actions_are_mixed_into_live_app(self):
        base = (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8")
        actions = (ROOT / "nexus_ui" / "settings_actions.py").read_text(encoding="utf-8")
        self.assertIn("from nexus_ui.settings_actions import SettingsActionsMixin", base)
        self.assertIn("class NexusAppBase(SettingsActionsMixin, SettingsMixin, App)", base)
        for callback in ("select_theme_instant", "autosave_from_spinners",
                         "autosave_profile_fields", "save_connection_settings"):
            self.assertIn("def " + callback, actions)

    def test_settings_no_longer_references_removed_theme_spinner(self):
        app = (ROOT / "nexus_ui" / "app.py").read_text(encoding="utf-8")
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        self.assertNotIn("ids.theme_select", app)
        self.assertIn("def go_settings", (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8"))
        self.assertIn("id: theme_tiles", kv)

    def test_all_kv_callbacks_exist_on_the_live_app(self):
        import re
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        modules = (
            "app.py", "app_base.py", "settings_mixin.py", "settings_actions.py"
        )
        source = "\n".join(
            (ROOT / "nexus_ui" / name).read_text(encoding="utf-8")
            for name in modules
        )
        callbacks = set(re.findall(
            r"(?:on_release|on_text|on_press|on_touch_down):\s*app\.([A-Za-z_]\w*)",
            kv,
        ))
        methods = set(re.findall(r"^\s+def\s+([A-Za-z_]\w*)\s*\(", source, re.M))
        self.assertEqual(callbacks - methods, set())

    def test_existing_settings_and_navigation_ids_are_preserved(self):
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        for element_id in (
            "theme_tiles", "assistant_name", "api_url", "custom_instructions",
            "model_select", "response_length", "thinking_mode", "multi_brain",
            "conversation_list", "search_field", "message_input", "send_btn",
            "attach_bar", "messages", "scroll",
        ):
            self.assertIn("id: " + element_id, kv)
        self.assertIn("on_text: app.refresh_history_list()", kv)
        self.assertIn("<NexusSettingsCard@BoxLayout>", kv)


if __name__ == "__main__":
    unittest.main()
