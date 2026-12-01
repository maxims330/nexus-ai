import base64
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui.mimeutil import kind_from_mime, sniff_mime


class TestMimeUtil(unittest.TestCase):
    def test_png(self):
        png = base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
        )
        self.assertEqual(sniff_mime(png, "x.bin", "image/*"), "image/png")
        self.assertEqual(kind_from_mime("image/png"), "image")

    def test_jpeg(self):
        data = b"\xff\xd8\xff\xe0" + b"\x00" * 20
        self.assertEqual(sniff_mime(data, "a.jpg", "*/*"), "image/jpeg")

    def test_rejects_filter_strings(self):
        text = b"hello world\nsecond line"
        self.assertEqual(sniff_mime(text, "note.txt", "image/*"), "text/plain")

    def test_pdf(self):
        self.assertEqual(sniff_mime(b"%PDF-1.4\n...", "doc.pdf", "*/*"), "application/pdf")


if __name__ == "__main__":
    unittest.main()
