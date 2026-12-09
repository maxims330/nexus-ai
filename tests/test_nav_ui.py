"""Static checks for the ChatGPT-style chat screen, drawer and icons (no Kivy needed)."""
import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KV = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
CHAT_RULE = KV[KV.index("<ChatScreen>:"): KV.index("<HistoryScreen>:")]
DRAWER_RULE = KV[KV.index("<SettingsDrawer>:"):]
ICON_SOURCES = (ROOT / "nexus_ui" / "settings_actions.py").read_text(encoding="utf-8")


def _methods() -> set:
    names = set()
    for rel in ("app.py", "app_base.py", "settings_actions.py", "settings_mixin.py", "runtime_fixes.py"):
        tree = ast.parse((ROOT / "nexus_ui" / rel).read_text(encoding="utf-8"))
        names |= {n.name for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)}
        for node in ast.walk(tree):  # aliases such as `close_drawer = close_settings_drawer`
            if isinstance(node, ast.Assign):
                names |= {t.id for t in node.targets if isinstance(t, ast.Name)}
    return names


class TestChatScreenLayout(unittest.TestCase):
    def test_required_ids_still_present(self):
        for ident in ("scroll", "messages", "message_input", "send_btn", "composer", "attach_bar", "status"):
            self.assertRegex(CHAT_RULE, r"id: %s\b" % ident, ident)

    def test_top_bar_is_icon_menu_pill_icon(self):
        top = CHAT_RULE[CHAT_RULE.index("id: top_bar"): CHAT_RULE.index("FloatLayout:")]
        self.assertIn("app.open_drawer()", top)
        self.assertIn("app.open_model_sheet()", top)
        self.assertIn("app.new_conversation()", top)
        for old in ('text: "Rozmowy"', 'text: "Ustawienia"', 'text: "+"'):
            self.assertNotIn(old, top)

    def test_empty_state_and_composer_texts(self):
        self.assertIn('text: "Witaj ponownie"', CHAT_RULE)
        self.assertIn('text: "W czym mogę pomóc?"', CHAT_RULE)
        self.assertIn("hint_text: root.input_hint", CHAT_RULE)

    def test_send_button_only_with_text(self):
        self.assertIn("root.has_text", CHAT_RULE)
        self.assertIn("on_text: root.has_text", CHAT_RULE)

    def test_every_app_callback_exists(self):
        methods = _methods()
        for rule in (CHAT_RULE, DRAWER_RULE, KV[KV.index("<ChatEntry>:"): KV.index("# ---------- Shared")]):
            for name in set(re.findall(r"\bapp\.([a-z_]+)\(", rule)):
                self.assertIn(name, methods, "KV calls app.%s() which is not defined" % name)

    def test_bound_expressions_do_not_call_strip(self):
        # Kivy does not rebind `widget.text.strip()` expressions (this hid the send
        # button and the status line), so size/visibility rules must avoid them.
        for line in KV.splitlines():
            if re.match(r"\s*(height|width|opacity|disabled|size):", line):
                self.assertNotIn(".strip()", line, line)

    def test_soft_keyboard_pushes_input_up(self):
        base = (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8")
        self.assertIn('softinput_mode = "below_target"', base)


class TestDrawer(unittest.TestCase):
    def test_drawer_structure(self):
        for text in ('text: "Nowy czat"', 'text: "Szukaj"', 'text: "Czaty"'):
            self.assertIn(text, DRAWER_RULE)
        for ident in ("drawer_list", "drawer_search", "drawer_profile"):
            self.assertRegex(DRAWER_RULE, r"id: %s\b" % ident)
        self.assertIn("app.drawer_open_settings()", DRAWER_RULE)
        self.assertIn('name: "gear"', DRAWER_RULE)

    def test_drawer_covers_old_history_functions(self):
        src = (ROOT / "nexus_ui" / "settings_mixin.py").read_text(encoding="utf-8")
        for fn in ("open_conversation_menu", "_rename_conversation_dialog", "_confirm_delete_conversation",
                   "refresh_drawer_list", "drawer_new_chat", "toggle_drawer_search"):
            self.assertIn("def %s" % fn, src)
        self.assertIn("toggle_pin", src)
        self.assertIn(".rename(", src)

    def test_history_screen_still_available(self):
        base = (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8")
        self.assertIn("def go_history", base)
        self.assertIn("<HistoryScreen>:", KV)


class TestIcons(unittest.TestCase):
    def setUp(self):
        from nexus_ui import icons

        self.icons = icons

    def test_primitives_valid(self):
        kinds = {"poly": 3, "circle": 4, "ellipse": 5, "arc": 6, "dot": 4, "rect": 6}
        for name, prims in self.icons.ICONS.items():
            self.assertTrue(prims, name)
            for prim in prims:
                self.assertIn(prim[0], kinds, name)
                self.assertEqual(len(prim), kinds[prim[0]], (name, prim[0]))
                if prim[0] == "poly":
                    self.assertEqual(len(prim[1]) % 2, 0, name)
                    self.assertGreaterEqual(len(prim[1]), 4, name)
                    coords = prim[1]
                else:
                    coords = prim[1:3]
                for c in coords:
                    self.assertTrue(-0.001 <= c <= 1.001, (name, c))

    def test_every_icon_used_in_kv_or_python_exists(self):
        used = set(re.findall(r'(?:name|icon):\s*"([a-z_]+)"', KV))
        used |= set(re.findall(r'name:\s*"([a-z_]+)" if', KV))
        used -= {"chat", "history", "settings", "splash"}  # screen names, not icons
        self.assertTrue(used)
        for name in used:
            self.assertIn(name, self.icons.ICONS, "icon %r is used in KV but not defined" % name)

    def test_required_icons(self):
        for name in ("menu", "chevron_down", "plus", "arrow_up", "gear", "search", "new_chat",
                     "sparkle", "back"):
            self.assertIn(name, self.icons.ICONS)

    def test_sparkle_mesh(self):
        verts = self.icons.sparkle_vertices(0, 0, 10, 10)
        self.assertEqual(len(verts) % 4, 0)
        self.assertEqual(len(verts) // 4, len(self.icons.sparkle_indices()))


if __name__ == "__main__":
    unittest.main()
