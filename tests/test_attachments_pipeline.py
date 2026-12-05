import base64
import unittest
from unittest.mock import patch
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.attachments import MAX_DOC_BYTES, build_user_content, sanitize_attachments


class TestAttachmentsPipeline(unittest.TestCase):
    def test_reject_empty(self):
        accepted, errors = sanitize_attachments([{"name": "x", "mime": "text/plain", "data_base64": ""}])
        self.assertEqual(accepted, [])

    def test_rejects_oversized_base64_before_decoding(self):
        encoded_limit = ((MAX_DOC_BYTES + 2) // 3) * 4
        payload = "A" * (encoded_limit + 4)
        with patch("backend.attachments.base64.b64decode") as decoder:
            accepted, errors = sanitize_attachments(
                [{"name": "large.txt", "mime": "text/plain", "data_base64": payload}]
            )
            decoder.assert_not_called()
        self.assertEqual(accepted, [])
        self.assertTrue(any("Za duży plik" in error for error in errors))

    def test_accept_text_doc(self):
        raw = b"Hello NEXUS document"
        b64 = base64.b64encode(raw).decode("ascii")
        accepted, errors = sanitize_attachments(
            [{"name": "note.txt", "mime": "text/plain", "data_base64": b64}]
        )
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["kind"], "document")
        content = build_user_content("Przeczytaj", "", accepted)
        self.assertIn("Hello NEXUS document", content)

    def test_accept_image_multimodal(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        b64 = base64.b64encode(png).decode("ascii")
        accepted, errors = sanitize_attachments(
            [{"name": "dot.png", "mime": "image/png", "data_base64": b64}]
        )
        self.assertEqual(len(accepted), 1)
        content = build_user_content("Co widzisz?", "", accepted)
        self.assertIsInstance(content, list)
        types = [p.get("type") for p in content]
        self.assertIn("text", types)
        self.assertIn("image_url", types)

    def test_runtime_uses_real_attachment_pipeline(self):
        src = (ROOT / "nexus_ui" / "runtime_fixes.py").read_text(encoding="utf-8")
        self.assertIn("build_chat_attachments", src)
        self.assertIn("attachments", src)
        self.assertIn("_compose_outgoing", src)
        # No hardcoded demo photo injection path
        self.assertNotIn("pending_attachments.append({\"name\":", src)


if __name__ == "__main__":
    unittest.main()
