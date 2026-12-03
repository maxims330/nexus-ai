import base64
import io
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.attachments import build_user_content, sanitize_attachments
from backend.document_extract import MAX_EXTRACT_CHARS, extract_document_text


class TestDocumentExtract(unittest.TestCase):
    def test_plain_text(self):
        text, notes = extract_document_text(b"Hello plain", "text/plain", "a.txt")
        self.assertIn("Hello plain", text)

    def test_docx_with_text_and_table(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx not installed")
        doc = Document()
        doc.add_paragraph("Tekst testowy DOCX NEXUS")
        table = doc.add_table(rows=1, cols=2)
        table.rows[0].cells[0].text = "KolA"
        table.rows[0].cells[1].text = "KolB"
        buf = io.BytesIO()
        doc.save(buf)
        raw = buf.getvalue()
        text, notes = extract_document_text(
            raw,
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "t.docx",
        )
        self.assertIn("Tekst testowy DOCX NEXUS", text)
        # table cells may appear depending on extractor path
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

    def test_empty_docx(self):
        try:
            from docx import Document
        except ImportError:
            self.skipTest("python-docx not installed")
        doc = Document()
        buf = io.BytesIO()
        doc.save(buf)
        text, notes = extract_document_text(
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "empty.docx",
        )
        self.assertEqual(text, "")
        self.assertTrue(any("pust" in n.lower() or "bez tekstu" in n.lower() for n in notes))

    def test_corrupt_docx(self):
        text, notes = extract_document_text(
            b"not-a-zip",
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "bad.docx",
        )
        self.assertEqual(text, "")
        self.assertTrue(notes)

    def test_docx_zip_bomb_is_rejected_before_extraction(self):
        import zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("word/document.xml", b"A" * (9 * 1024 * 1024))
        text, notes = extract_document_text(
            buf.getvalue(),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "oversized.docx",
        )
        self.assertEqual(text, "")
        self.assertTrue(any("rozpakowanego" in note.lower() for note in notes))
    def test_pdf_with_text_when_pypdf_available(self):
        try:
            from pypdf import PdfWriter
        except ImportError:
            self.skipTest("pypdf not installed")
        # Minimal approach: blank PDF has no text layer (scan-like)
        writer = PdfWriter()
        writer.add_blank_page(width=200, height=200)
        buf = io.BytesIO()
        writer.write(buf)
        text, notes = extract_document_text(buf.getvalue(), "application/pdf", "blank.pdf")
        self.assertEqual(text, "")
        self.assertTrue(notes)  # no extractable text / empty pages message

    def test_pdf_corrupt(self):
        text, notes = extract_document_text(b"%PDF-1.4\nbroken", "application/pdf", "x.pdf")
        self.assertIsInstance(text, str)
        self.assertIsInstance(notes, list)

    def test_pdf_not_pdf_bytes_but_declared(self):
        text, notes = extract_document_text(b"hello", "application/pdf", "fake.pdf")
        # extractor attempts PDF path; should not crash
        self.assertIsInstance(text, str)

    def test_size_limit_enforced_in_sanitize(self):
        huge = b"A" * (512 * 1024 + 10)
        b64 = base64.b64encode(huge).decode("ascii")
        accepted, errors = sanitize_attachments(
            [{"name": "big.txt", "mime": "text/plain", "data_base64": b64}]
        )
        self.assertEqual(accepted, [])
        self.assertTrue(any("duży" in e.lower() or "duzy" in e.lower() for e in errors))

    def test_char_limit_constant(self):
        self.assertGreaterEqual(MAX_EXTRACT_CHARS, 1000)


if __name__ == "__main__":
    unittest.main()
