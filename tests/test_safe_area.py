"""Safe-area insets keep chat chrome under the Android status bar."""
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class TestSafeAreaModule(unittest.TestCase):
    def test_desktop_returns_zero(self):
        from nexus_ui.safe_area import system_insets

        with patch("nexus_ui.safe_area._is_android", return_value=False):
            self.assertEqual(system_insets(), (0.0, 0.0))

    def test_android_fallback_when_dimen_missing(self):
        from nexus_ui.safe_area import system_insets

        with patch("nexus_ui.safe_area._is_android", return_value=True), patch(
            "nexus_ui.safe_area._android_dimen_px", return_value=0.0
        ), patch("nexus_ui.safe_area._fallback_top_px", return_value=28.0):
            top, bottom = system_insets()
        self.assertEqual(top, 28.0)
        self.assertEqual(bottom, 0.0)

    def test_android_uses_real_status_bar_height(self):
        from nexus_ui.safe_area import system_insets

        def fake_dimen(name):
            return {"status_bar_height": 63.0, "navigation_bar_height": 42.0}.get(name, 0.0)

        with patch("nexus_ui.safe_area._is_android", return_value=True), patch(
            "nexus_ui.safe_area._android_dimen_px", side_effect=fake_dimen
        ):
            self.assertEqual(system_insets(), (63.0, 42.0))


class TestSafeAreaWiredInUi(unittest.TestCase):
    def test_app_exposes_safe_properties(self):
        base = (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8")
        self.assertIn("safe_top = NumericProperty", base)
        self.assertIn("safe_bottom = NumericProperty", base)
        self.assertIn("system_insets()", base)

    def test_chat_and_settings_use_safe_top(self):
        kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        chat = kv[kv.index("<ChatScreen>:"): kv.index("<HistoryScreen>:")]
        self.assertIn("app.safe_top", chat)
        self.assertIn("app.safe_bottom", chat)
        self.assertIn("height: dp(40)", chat)  # compact top bar
        settings = kv[kv.index("<SettingsScreen>:"):]
        self.assertIn("app.safe_top", settings)
        drawer = kv[kv.index("<SettingsDrawer>:"):]
        self.assertIn("app.safe_top", drawer)


if __name__ == "__main__":
    unittest.main()
