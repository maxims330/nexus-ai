"""Validate client attachment payloads and build provider message content."""

from __future__ import annotations

import base64
from typing import Any

from backend.document_extract import extract_document_text

MAX_ATTACHMENTS = 3
MAX_IMAGE_BYTES = 3 * 1024 * 1024
MAX_DOC_BYTES = 512 * 1024
_ALLOWED_IMAGE = {"image/jpeg", "image/png", "image/webp", "image/gif"}
_ALLOWED_DOC = {
    "text/plain",
    "text/markdown",
    "text/csv",
    "application/json",
    "application/pdf",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def sanitize_attachments(raw: list | None) -> tuple[list[dict[str, Any]], list[str]]:
    """Return (accepted, error notes). Never raises on bad client data."""
    if not raw:
        return [], []
    accepted: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in raw[:MAX_ATTACHMENTS]:
        if not isinstance(item, dict):
            errors.append("Nieprawidłowy załącznik")
            continue
        name = str(item.get("name") or "plik")[:120]
        mime = str(item.get("mime") or "application/octet-stream").lower().split(";")[0].strip()
        b64 = str(item.get("data_base64") or "")
        is_image = mime in _ALLOWED_IMAGE or mime.startswith("image/")
        # Reject oversized Base64 before allocating the decoded byte buffer.
        # The estimate is conservative and the exact decoded size is checked below.
        limit = MAX_IMAGE_BYTES if is_image else MAX_DOC_BYTES
        max_encoded_length = ((limit + 2) // 3) * 4
        if len(b64) > max_encoded_length:
            errors.append("Za duży plik: " + name)
            continue
        try:
            data = base64.b64decode(b64, validate=True)
        except Exception:
            errors.append("Uszkodzone dane: " + name)
            continue
        if not data:
            errors.append("Pusty plik: " + name)
            continue
        image_signatures = {
            "image/png": data.startswith(b"\x89PNG\r\n\x1a\n"),
            "image/jpeg": data.startswith(b"\xff\xd8\xff"),
            "image/webp": data[:4] == b"RIFF" and data[8:12] == b"WEBP",
            "image/gif": data[:6] in (b"GIF87a", b"GIF89a"),
        }
        if is_image:
            detected_image = next((kind for kind, valid in image_signatures.items() if valid), None)
            if detected_image is None:
                errors.append("Nieprawidłowy obraz: " + name)
                continue
            mime = detected_image
        # Detect by magic if client sent weak MIME
        if data[:5] == b"%PDF-":
            mime = "application/pdf"
            is_image = False
        if data[:2] == b"PK" and name.lower().endswith(".docx"):
            mime = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
            is_image = False
        limit = MAX_IMAGE_BYTES if is_image else MAX_DOC_BYTES
        if len(data) > limit:
            errors.append("Za duży plik: " + name)
            continue
        if not is_image and mime not in _ALLOWED_DOC and not mime.startswith("text/"):
            if not mime.startswith("text/"):
                errors.append("Nieobsługiwany typ: " + name)
                continue
        accepted.append(
            {
                "name": name,
                "mime": mime,
                "kind": "image" if is_image else "document",
                "size": len(data),
                "data": data,
            }
        )
    return accepted, errors


def build_user_content(question: str, context: str, attachments: list[dict[str, Any]]) -> Any:
    """OpenAI-compatible content: string or multimodal list."""
    text_parts = []
    extract_notes: list[str] = []
    if context.strip():
        text_parts.append("KONTEKST WCZEŚNIEJSZEJ ROZMOWY:\n" + context.strip())
    text_parts.append("AKTUALNE PYTANIE UŻYTKOWNIKA:\n" + question)
    for att in attachments:
        if att["kind"] == "document":
            text, notes = extract_document_text(att["data"], att["mime"], att["name"])
            extract_notes.extend(notes)
            if text.strip():
                text_parts.append(
                    "--- Dokument: {} ---\n{}".format(att["name"], text.strip())
                )
            else:
                text_parts.append(
                    "(Nie udało się wyodrębnić tekstu z: {}, mime={}, size={}. {})".format(
                        att["name"],
                        att["mime"],
                        att["size"],
                        "; ".join(notes) if notes else "brak treści",
                    )
                )
    text = "\n\n".join(text_parts)
    images = [a for a in attachments if a["kind"] == "image"]
    if not images:
        return text
    content: list[dict[str, Any]] = [{"type": "text", "text": text}]
    for img in images:
        b64 = base64.b64encode(img["data"]).decode("ascii")
        content.append(
            {
                "type": "image_url",
                "image_url": {
                    "url": "data:{};base64,{}".format(img["mime"], b64),
                },
            }
        )
    return content
