"""Static checks for the redesigned settings screen (no Kivy / display needed)."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KV = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
SETTINGS_RULE = KV[KV.index("<SettingsScreen>:"): KV.index("# ---------- Navigation drawer ----------")]

# Ids that Python code reads/writes on settings_screen.ids.
REQUIRED_IDS = (
    "theme_tiles", "model_select", "response_length", "thinking_mode", "multi_brain",
    "assistant_name", "custom_instructions", "api_url", "settings_scroll",
)


def _defined_methods() -> set:
    names = set()
    for rel in ("nexus_ui/app.py", "nexus_ui/app_base.py", "nexus_ui/settings_actions.py",
                "nexus_ui/settings_mixin.py", "nexus_ui/runtime_fixes.py"):
        tree = ast.parse((ROOT / rel).read_text(encoding="utf-8"))
        names |= {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
    return names


class TestSettingsScreenLayout(unittest.TestCase):
    def test_required_ids_present(self):
        self.assertIn("settings_back", SETTINGS_RULE)
        for ident in REQUIRED_IDS:
            self.assertRegex(SETTINGS_RULE, r"id: %s\b" % ident, ident)

    def test_every_app_callback_exists(self):
        methods = _defined_methods()
        for name in set(re.findall(r"\bapp\.([a-z_]+)\(", SETTINGS_RULE)):
            self.assertIn(name, methods, "KV calls app.%s() which is not defined" % name)

    def test_main_installs_new_mixin_methods(self):
        main = (ROOT / "main.py").read_text(encoding="utf-8")
        for name in set(re.findall(r"\bapp\.([a-z_]+)\(", SETTINGS_RULE)):
            if name in ("go_chat", "open_memory_manager", "confirm_clear_history",
                        "refresh_available_models"):
                continue  # defined on NexusApp itself
            self.assertIn('"%s"' % name, main, "main.py must install %s" % name)

    def test_sections_have_cards_and_descriptions(self):
        for title in ("Wygląd", "Model i odpowiedzi", "Profil i instrukcje",
                      "Pamięć i dane", "Połączenie", "O aplikacji"):
            self.assertIn('title: "%s"' % title, SETTINGS_RULE)
        self.assertGreaterEqual(SETTINGS_RULE.count("SettingsCard:"), 6)
        self.assertIn("ScrollView:", SETTINGS_RULE)

    def test_destructive_actions_are_red_and_confirmed(self):
        self.assertEqual(SETTINGS_RULE.count("DangerButton:"), 2)
        self.assertIn("app.confirm_clear_memory()", SETTINGS_RULE)
        self.assertIn("app.confirm_clear_history()", SETTINGS_RULE)

    def test_no_hardcoded_theme_colours_in_settings_rule(self):
        # Only the shared NX_DANGER constants may be literal; everything else uses app.c_*.
        for line in SETTINGS_RULE.splitlines():
            if "rgba:" in line:
                self.assertTrue(
                    "app.c_" in line or "root.c_" in line or "NX_DANGER" in line
                    or "app.sheen_color" in line
                    or line.strip() in ("rgba: (1, 1, 1, 1)",)
                    or "(0, 0, 0, 0)" in line,
                    line,
                )

    def test_font_sizes_use_sp(self):
        for match in re.findall(r"font_size:\s*(.+)", SETTINGS_RULE):
            self.assertIn("sp", match, match)


class TestModelSpinnerState(unittest.TestCase):
    def test_saved_model_missing_from_list_is_kept(self):
        try:
            from nexus_ui.settings_actions import model_spinner_state
        except ImportError:
            self.skipTest("kivy not installed")
        options = [{"id": "auto", "label": "Automatyczny (zalecany)"},
                   {"id": "groq-oss-120b", "label": "gpt-oss-120b · groq"}]
        values, text, mapping = model_spinner_state(options, {}, "cloudflare-glm")
        self.assertEqual(text, "cloudflare-glm (niedostępny)")
        self.assertIn(text, values)
        self.assertEqual(mapping[text], "cloudflare-glm")  # autosave keeps the saved id

        values, text, mapping = model_spinner_state(options, {}, "groq-oss-120b")
        self.assertEqual(text, "gpt-oss-120b · groq")
        self.assertEqual(len(values), 2)


if __name__ == "__main__":
    unittest.main()
