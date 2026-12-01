import base64
import io
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.attachments import build_user_content, sanitize_attachments
from backend.document_extract import extract_document_text


class TestDocumentExtract(unittest.TestCase):
    def test_plain_text(self):
        text, notes = extract_document_text(b"Hello plain", "text/plain", "a.txt")
        self.assertIn("Hello plain", text)

    def test_docx_roundtrip(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx not installed")
        doc = Document()
        doc.add_paragraph("Tekst testowy DOCX NEXUS")
        buf = io.BytesIO()
        doc.save(buf)
        raw = buf.getvalue()
        text, notes = extract_document_text(
            raw,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "t.docx",
        )
        self.assertIn("Tekst testowy DOCX NEXUS", text)

        b64 = base64.b64encode(raw).decode("ascii")
        accepted, errors = sanitize_attachments(
            [
                {
                    "name": "t.docx",
                    "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "data_base64": b64,
                }
            ]
        )
        self.assertEqual(len(accepted), 1)
        content = build_user_content("Podsumuj", "", accepted)
        self.assertIsInstance(content, str)
        self.assertIn("Tekst testowy DOCX NEXUS", content)

    def test_corrupt_docx(self):
        text, notes = extract_document_text(b"not-a-zip", "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "bad.docx")
        self.assertEqual(text, "")
        self.assertTrue(notes)

    def test_pdf_header_without_text_library_path(self):
        # Even a tiny %PDF header should route to PDF extractor
        text, notes = extract_document_text(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n", "application/pdf", "x.pdf")
        # May fail to open; must not crash and should produce notes or empty
        self.assertIsInstance(text, str)
        self.assertIsInstance(notes, list)


if __name__ == "__main__":
    unittest.main()
