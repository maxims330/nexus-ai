"""Contract checks against the Android client (canonical phone/ + packaging ZIP)."""
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PHONE_MAIN = ROOT / "phone" / "main.py"
ZIP_PATH = ROOT / "nexus_ai_phone_build.zip"


class AndroidClientContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if PHONE_MAIN.is_file():
            cls.main_source = PHONE_MAIN.read_text(encoding="utf-8")
        elif ZIP_PATH.is_file():
            with zipfile.ZipFile(ZIP_PATH) as archive:
                main_names = [name for name in archive.namelist() if name.endswith("main.py")]
                if not main_names:
                    raise unittest.SkipTest("main.py missing from phone ZIP")
                cls.main_source = archive.read(main_names[0]).decode("utf-8")
        else:
            raise unittest.SkipTest("phone/main.py and nexus_ai_phone_build.zip missing")
        cls.zip_names = []
        if ZIP_PATH.is_file():
            with zipfile.ZipFile(ZIP_PATH) as archive:
                cls.zip_names = archive.namelist()

    def test_client_posts_chat_and_reads_reply(self):
        source = self.main_source
        self.assertIn('requests.post(', source)
        self.assertIn('"/chat"', source)
        self.assertIn('.get("reply"', source)
        for field in (
            '"message"',
            '"history"',
            '"assistant_name"',
            '"personality"',
            '"custom_instructions"',
        ):
            self.assertIn(field, source)

    def test_client_guards_inflight_requests_and_uses_extended_timeout(self):
        self.assertIn("request_in_progress", self.main_source)
        self.assertIn("CHAT_TIMEOUT_SECONDS = 120", self.main_source)

    def test_client_can_send_optional_backend_api_key_header(self):
        self.assertIn("X-Nexus-Api-Key", self.main_source)
        self.assertIn('"api_key"', self.main_source)

    def test_client_has_sessions_splash_and_dark_theme(self):
        source = self.main_source
        self.assertIn("conversations.json", source)
        self.assertIn("SplashScreen", source)
        self.assertIn("new_conversation", source)
        self.assertIn("C_ACCENT", source)
        self.assertIn("HISTORY_SEND_LIMIT", source)
        self.assertIn("NexusOrb", source)
        self.assertIn("NexusAvatar", source)  # alias for Orb
        self.assertIn("toggle_models_panel", source)
        self.assertIn("cancel_generation", source)
        self.assertIn("CyberBackdrop", source)
        self.assertIn("Neon Pulse", source)

    def test_client_prefers_sse_stream_with_chat_fallback(self):
        source = self.main_source
        self.assertIn("/chat/stream", source)
        self.assertIn("_request_stream", source)
        self.assertIn("_request_blocking", source)

    def test_zip_does_not_embed_openai_backend(self):
        openai_files = [
            name for name in self.zip_names
            if name.endswith("backend/app.py")
        ]
        self.assertEqual(openai_files, [])
        # No compiled leftovers from the old OpenAI backend.
        self.assertFalse(any("__pycache__" in name for name in self.zip_names))


if __name__ == "__main__":
    unittest.main()
