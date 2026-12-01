"""Detect real MIME types from bytes and filenames."""

from __future__ import annotations

import mimetypes


def sniff_mime(data: bytes, filename: str = "", hinted: str = "") -> str:
    """Prefer magic bytes over picker filter strings like image/* or */*."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    if data[:5] == b"%PDF-":
        return "application/pdf"
    # UTF-8 / ASCII text heuristics
    sample = data[:4096]
    if sample and all(
        (32 <= b <= 126) or b in (9, 10, 13) or b >= 128 for b in sample
    ):
        lower = (filename or "").lower()
        if lower.endswith(".csv"):
            return "text/csv"
        if lower.endswith(".json"):
            return "application/json"
        if lower.endswith(".md"):
            return "text/markdown"
        return "text/plain"

    hinted = (hinted or "").lower().split(";")[0].strip()
    if hinted and hinted not in {"*/*", "image/*", "application/*", "text/*"}:
        return hinted

    guessed, _ = mimetypes.guess_type(filename or "")
    if guessed:
        return guessed
    return "application/octet-stream"


def kind_from_mime(mime: str) -> str:
    mime = (mime or "").lower()
    if mime.startswith("image/"):
        return "image"
    if mime.startswith("text/") or mime in {
        "application/json",
        "application/pdf",
        "text/csv",
        "text/markdown",
    }:
        return "document"
    return "file"
