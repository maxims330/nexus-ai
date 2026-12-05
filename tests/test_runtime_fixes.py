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

    def test_runtime_fix_collects_and_redacts_local_crash_logs(self):
        src = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")
        self.assertIn("_collect_local_crash_diagnostics", src)
        self.assertIn("nexus-crash.log", src)
        self.assertIn("nexus-native-crash.log", src)
        self.assertIn("_redact_diagnostic_text", src)
        diagnostics = (ROOT / "nexus_ui" / "diagnostics.py").read_text(encoding="utf-8")
        self.assertIn("[REDACTED]", diagnostics)
        self.assertIn('payload["diagnostics"]', src)

    def test_android_native_crash_capture_is_enabled_in_private_app_data(self):
        src = (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8")
        self.assertIn("faulthandler.enable", src)
        self.assertIn("nexus-native-crash.log", src)
        self.assertIn("all_threads=True", src)

    def test_entry_point_does_not_write_to_home_before_app_initialization(self):
        src = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("Do not touch HOME or create files at import time", src)
        self.assertNotIn("Path.home()", src)
        self.assertNotIn("faulthandler.enable", src)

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


    def test_main_installs_every_runtime_worker_helper(self):
        main_src = (ROOT / "main.py").read_text(encoding="utf-8")
        for name in (
            "_collect_local_crash_diagnostics",
            "_prepare_outgoing_worker",
            "_finish_outgoing_preparation",
            "_finish_outgoing_preparation_impl",
            "_request_reply",
            "_request_reply_impl",
        ):
            self.assertIn('"' + name + '"', main_src)

    def test_attachment_reading_is_dispatched_to_worker(self):
        src = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")
        send = src[src.index("    def send_message"):src.index("    def _prepare_outgoing_worker")]
        self.assertIn("threading.Thread(", send)
        self.assertIn("target=self._prepare_outgoing_worker", send)
        self.assertIn("len(message) > 4000", send)
        self.assertIn("len(pending) > 3", send)

    def test_kv_not_placeholder(self):
        src = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        self.assertNotEqual(src.strip(), "PLACEHOLDER")
        self.assertIn("ChatScreen", src)
        self.assertIn("theme_tiles", src)


if __name__ == "__main__":
    unittest.main()
