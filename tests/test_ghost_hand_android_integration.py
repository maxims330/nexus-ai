import ast
import json
import tempfile
import unittest
from pathlib import Path

from nexus_ui.storage import save_json


class GhostHandAndroidIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.settings_path = self.tmp / "settings.json"

    def test_save_json_import_exists_in_runtime_fixes(self):
        """Fails if save_json is used but not imported (would cause NameError at runtime)."""
        src = Path("nexus_ui/runtime_fixes.py").read_text(encoding="utf-8")
        tree = ast.parse(src)
        imported = False
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module == "nexus_ui.storage":
                for alias in node.names:
                    if alias.name == "save_json":
                        imported = True
        self.assertTrue(imported, "save_json must be imported in runtime_fixes.py")
        # Also verify the call exists
        self.assertIn("save_json(self.settings_path", src)

    def test_token_save_path_does_not_raise(self):
        """Exercises the actual save used by the mixin."""
        settings = {"ghost_session_token": "tok" * 12}
        save_json(self.settings_path, settings)
        loaded = json.loads(self.settings_path.read_text(encoding="utf-8"))
        self.assertEqual(loaded["ghost_session_token"], "tok" * 12)
        # Token is only in settings file, not elsewhere
        self.assertNotIn("toktok", Path("nexus_ui/runtime_fixes.py").read_text())

    def test_invalid_session_retry_logic_present(self):
        src = Path("nexus_ui/runtime_fixes.py").read_text(encoding="utf-8")
        self.assertIn("invalid_session", src)
        self.assertIn("get_or_refresh_session_token", src)
        # Only one retry (no loop)
        self.assertEqual(src.count("requests.post(base + \"/chat\""), 2)  # original + one retry

    def test_normal_chat_condition_present(self):
        src = Path("nexus_ui/runtime_fixes.py").read_text(encoding="utf-8")
        self.assertIn("napraw", src)
        self.assertIn("session_id", src)
        # Token is only attached for specific keywords
        self.assertIn("any(w in lower_msg", src)
