"""Extract readable text from common document formats for NEXUS CORE."""

from __future__ import annotations

import io
import zipfile
from xml.etree import ElementTree as ET

MAX_EXTRACT_CHARS = 8000
MAX_PDF_PAGES = 30
MAX_DOCX_UNCOMPRESSED_BYTES = 8 * 1024 * 1024
MAX_DOCX_ENTRIES = 2048


def extract_document_text(data: bytes, mime: str, name: str = "") -> tuple[str, list[str]]:
    """Return (text, notes). Empty text means extraction failed or empty doc."""
    mime = (mime or "").lower().split(";")[0].strip()
    lower_name = (name or "").lower()
    notes: list[str] = []

    if not data:
        return "", ["Pusty plik"]

    if mime == "application/pdf" or lower_name.endswith(".pdf") or data[:5] == b"%PDF-":
        return _extract_pdf(data, notes)

    if (
        mime
        in {
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            "application/msword",
        }
        or lower_name.endswith(".docx")
        or (data[:2] == b"PK" and b"word/" in data[:2000])
    ):
        return _extract_docx(data, notes)

    # Plain-ish text
    if mime.startswith("text/") or mime in {"application/json", "text/csv", "text/markdown"}:
        try:
            text = data.decode("utf-8", errors="replace")
        except Exception:
            return "", ["Nie udało się zdekodować tekstu"]
        return text[:MAX_EXTRACT_CHARS], notes

    return "", ["Brak ekstraktora dla typu: " + (mime or "?")]


def _extract_pdf(data: bytes, notes: list[str]) -> tuple[str, list[str]]:
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError:
        notes.append("Brak biblioteki pypdf na serwerze — zainstaluj zależność backendu")
        return "", notes

    try:
        reader = PdfReader(io.BytesIO(data), strict=False)
    except Exception as exc:
        notes.append("Nie można otworzyć PDF: " + type(exc).__name__)
        return "", notes

    if getattr(reader, "is_encrypted", False):
        try:
            ok = reader.decrypt("")
            if ok == 0:
                notes.append("PDF jest zabezpieczony hasłem")
                return "", notes
        except Exception:
            notes.append("PDF jest zabezpieczony hasłem")
            return "", notes

    pages = list(reader.pages or [])
    if not pages:
        notes.append("PDF nie zawiera stron")
        return "", notes

    if len(pages) > MAX_PDF_PAGES:
        notes.append("Ograniczono do pierwszych {} stron (z {})".format(MAX_PDF_PAGES, len(pages)))
        pages = pages[:MAX_PDF_PAGES]

    parts: list[str] = []
    total = 0
    for idx, page in enumerate(pages, start=1):
        try:
            chunk = page.extract_text() or ""
        except Exception:
            chunk = ""
        chunk = chunk.strip()
        if not chunk:
            continue
        block = "[Strona {}]\n{}".format(idx, chunk)
        if total + len(block) > MAX_EXTRACT_CHARS:
            remain = MAX_EXTRACT_CHARS - total
            if remain > 100:
                parts.append(block[:remain])
            notes.append("Tekst PDF ucięty do {} znaków".format(MAX_EXTRACT_CHARS))
            break
        parts.append(block)
        total += len(block) + 2

    text = "\n\n".join(parts).strip()
    if not text:
        notes.append("PDF nie zawiera wyodrębnialnego tekstu (możliwy skan/obraz)")
    return text, notes


def _extract_docx(data: bytes, notes: list[str]) -> tuple[str, list[str]]:
    # Inspect ZIP metadata before python-docx opens the archive. A tiny compressed
    # DOCX must not be allowed to expand into an unbounded ZIP bomb in memory.
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            total_uncompressed = sum(max(0, item.file_size) for item in entries)
            if len(entries) > MAX_DOCX_ENTRIES:
                notes.append("DOCX zawiera zbyt wiele elementów")
                return "", notes
            if total_uncompressed > MAX_DOCX_UNCOMPRESSED_BYTES:
                notes.append("DOCX przekracza limit rozpakowanego rozmiaru")
                return "", notes
            document_entry = next((item for item in entries if item.filename == "word/document.xml"), None)
            if document_entry is None:
                notes.append("Nieprawidłowy DOCX (brak document.xml)")
                return "", notes
            if document_entry.file_size > MAX_DOCX_UNCOMPRESSED_BYTES:
                notes.append("Główny dokument DOCX jest zbyt duży")
                return "", notes
    except zipfile.BadZipFile:
        notes.append("Uszkodzony plik DOCX")
        return "", notes
    except Exception as exc:
        notes.append("Nie udało się sprawdzić archiwum DOCX: " + type(exc).__name__)
        return "", notes

    # Prefer python-docx when available
    try:
        from docx import Document  # type: ignore

        doc = Document(io.BytesIO(data))
        paras = [p.text.strip() for p in doc.paragraphs if (p.text or "").strip()]
        text = "\n".join(paras).strip()
        if not text:
            # tables
            for table in doc.tables:
                for row in table.rows:
                    cells = [c.text.strip() for c in row.cells if c.text.strip()]
                    if cells:
                        paras.append(" | ".join(cells))
            text = "\n".join(paras).strip()
        if not text:
            notes.append("DOCX jest pusty")
            return "", notes
        if len(text) > MAX_EXTRACT_CHARS:
            notes.append("Tekst DOCX ucięty do {} znaków".format(MAX_EXTRACT_CHARS))
            text = text[:MAX_EXTRACT_CHARS]
        return text, notes
    except ImportError:
        pass
    except Exception as exc:
        notes.append("Błąd python-docx: " + type(exc).__name__)

    # Fallback: raw OOXML paragraph text
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as zf:
            if "word/document.xml" not in zf.namelist():
                notes.append("Nieprawidłowy DOCX (brak document.xml)")
                return "", notes
            xml = zf.read("word/document.xml")
        root = ET.fromstring(xml)
        texts = []
        for node in root.iter():
            tag = node.tag.rsplit("}", 1)[-1]
            if tag == "t" and node.text:
                texts.append(node.text)
        text = " ".join(texts).strip()
        if not text:
            notes.append("DOCX bez tekstu")
            return "", notes
        if len(text) > MAX_EXTRACT_CHARS:
            notes.append("Tekst DOCX ucięty do {} znaków".format(MAX_EXTRACT_CHARS))
            text = text[:MAX_EXTRACT_CHARS]
        return text, notes
    except zipfile.BadZipFile:
        notes.append("Uszkodzony plik DOCX")
        return "", notes
    except Exception as exc:
        notes.append("Nie udało się odczytać DOCX: " + type(exc).__name__)
        return "", notes
