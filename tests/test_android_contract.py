"""Contract checks against the Android client packaged in the phone ZIP."""
import re
import unittest
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ZIP_PATH = ROOT / "nexus_ai_phone_build.zip"


class AndroidClientContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not ZIP_PATH.is_file():
            raise unittest.SkipTest("nexus_ai_phone_build.zip missing")
        with zipfile.ZipFile(ZIP_PATH) as archive:
            names = archive.namelist()
            for name in names:
                parts = name.split("/")
                if name.startswith("/") or ".." in parts:
                    raise AssertionError(name)
            main_names = [name for name in names if name.endswith("main.py")]
            if len(main_names) != 1:
                raise unittest.SkipTest("expected exactly one main.py in the phone ZIP")
            cls.main_source = archive.read(main_names[0]).decode("utf-8")
            cls.zip_names = names
            cls.zip_text = "\n".join(
                archive.read(name).decode("utf-8", errors="replace")
                for name in names
                if not name.endswith("/")
            )

    def test_client_posts_chat_and_reads_reply(self):
        source = self.main_source
        self.assertIn("requests.post(", source)
        self.assertIn('"/chat"', source)
        self.assertIn('.get("reply"', source)
        self.assertIn("allow_redirects=False", source)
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
        match = re.search(r"CHAT_TIMEOUT_SECONDS = (\d+)", self.main_source)
        self.assertIsNotNone(match)
        self.assertGreaterEqual(int(match.group(1)), 180)

    def test_client_can_send_optional_backend_api_key_header(self):
        self.assertIn("X-Nexus-Api-Key", self.main_source)
        self.assertIn('"api_key"', self.main_source)
        self.assertIn('__version__ = "0.3.0"', self.main_source)
        self.assertIn("try_local_answer", self.main_source)
        self.assertIn("_wake_backend", self.main_source)
        self.assertIn("provenance", self.main_source)

    def test_client_prefers_sse_stream_with_chat_fallback(self):
        source = self.main_source
        self.assertIn("/chat/stream", source)
        self.assertIn("_request_stream", source)
        self.assertIn("cancel_generation", source)
        self.assertIn("_append_stream_delta", source)

    def test_zip_does_not_embed_openai_backend_or_bytecode(self):
        self.assertFalse(any(name.endswith("backend/app.py") for name in self.zip_names))
        self.assertFalse(any("__pycache__" in name or name.endswith(".pyc") for name in self.zip_names))
        self.assertNotIn("OPENAI_API_KEY", self.zip_text)
        self.assertNotIn("gpt-5-mini", self.zip_text)
        self.assertFalse(any(name.startswith("backend/") for name in self.zip_names))
        self.assertFalse(any(name.startswith("nexus_core/") for name in self.zip_names))


if __name__ == "__main__":
    unittest.main()
