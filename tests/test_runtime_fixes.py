import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestRuntimeFixes(unittest.TestCase):
    def test_module_parses(self):
        src = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")
        ast.parse(src)
        self.assertIn("_fill_settings_screen", src)
        self.assertIn("theme_select", src)
        self.assertIn("send_message", src)
        self.assertIn("_compose_outgoing", src)

    def test_main_installs_runtime_last(self):
        """RuntimeFixesMixin must win over earlier mixins via last setattr."""
        src = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("RuntimeFixesMixin", src)
        # Application order (getattr sites), not import order.
        pos_settings = src.find("getattr(SettingsActionsMixin")
        pos_attach = src.find("getattr(AttachmentActionsMixin")
        pos_runtime = src.find("getattr(RuntimeFixesMixin")
        self.assertNotEqual(pos_settings, -1)
        self.assertNotEqual(pos_runtime, -1)
        self.assertLess(pos_settings, pos_runtime)
        if pos_attach != -1:
            self.assertLess(pos_attach, pos_runtime)

    def test_kv_not_placeholder(self):
        src = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        self.assertNotEqual(src.strip(), "PLACEHOLDER")
        self.assertIn("ChatScreen", src)
        self.assertIn("theme_tiles", src)


if __name__ == "__main__":
    unittest.main()
