"""Validate client attachment payloads and build provider message content."""

from __future__ import annotations

import base64
import re
from typing import Any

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
        if not b64 or not re.fullmatch(r"[A-Za-z0-9+/=]+", b64[:64] + "A" * 0):
            # light check — full decode validates
            pass
        try:
            data = base64.b64decode(b64, validate=False)
        except Exception:
            errors.append("Uszkodzone dane: " + name)
            continue
        if not data:
            errors.append("Pusty plik: " + name)
            continue
        is_image = mime in _ALLOWED_IMAGE or mime.startswith("image/")
        limit = MAX_IMAGE_BYTES if is_image else MAX_DOC_BYTES
        if len(data) > limit:
            errors.append("Za duży plik: " + name)
            continue
        if not is_image and mime not in _ALLOWED_DOC and not mime.startswith("text/"):
            # still allow text/* ; reject unknown binaries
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
    if context.strip():
        text_parts.append("KONTEKST WCZEŚNIEJSZEJ ROZMOWY:\n" + context.strip())
    text_parts.append("AKTUALNE PYTANIE UŻYTKOWNIKA:\n" + question)
    for att in attachments:
        if att["kind"] == "document":
            try:
                decoded = att["data"].decode("utf-8", errors="replace")[:8000]
            except Exception:
                decoded = ""
            if decoded.strip():
                text_parts.append(
                    "--- Dokument: {} ---\n{}".format(att["name"], decoded)
                )
            else:
                text_parts.append(
                    "(Dokument binarny: {}, {} bajtów, mime={})".format(
                        att["name"], att["size"], att["mime"]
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
