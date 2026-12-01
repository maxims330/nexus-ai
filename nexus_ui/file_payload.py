"""Build attachment payloads from real device paths or content URIs."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any

from nexus_ui.mimeutil import kind_from_mime, sniff_mime

MAX_IMAGE_BYTES = 3 * 1024 * 1024
MAX_DOC_BYTES = 512 * 1024
MAX_ATTACHMENTS = 3


def _read_android_uri(uri: str) -> bytes | None:
    try:
        from jnius import autoclass  # type: ignore

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity
        resolver = activity.getContentResolver()
        Uri = autoclass("android.net.Uri")
        stream = resolver.openInputStream(Uri.parse(uri))
        if stream is None:
            return None
        chunks = []
        total = 0
        buf_size = 65536
        while total < MAX_IMAGE_BYTES + 1:
            data = stream.read(buf_size)
            if data is None or len(data) == 0:
                break
            chunk = bytes(data)
            chunks.append(chunk)
            total += len(chunk)
        stream.close()
        return b"".join(chunks)
    except Exception:
        return None


def _read_path(path: str) -> bytes | None:
    try:
        p = Path(path)
        if not p.is_file():
            return None
        if p.stat().st_size <= 0:
            return None
        return p.read_bytes()
    except OSError:
        return None


def load_attachment_bytes(item: dict) -> bytes | None:
    path = str(item.get("path") or item.get("uri") or "")
    if not path:
        return None
    if path.startswith("content://") or path.startswith("file://"):
        return _read_android_uri(path)
    return _read_path(path)


def build_chat_attachments(pending: list[dict]) -> tuple[list[dict[str, Any]], list[str]]:
    out: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in pending[:MAX_ATTACHMENTS]:
        name = str(item.get("name") or "plik")[:120]
        raw = load_attachment_bytes(item)
        if raw is None:
            errors.append("Nie odczytano: " + name)
            continue
        if len(raw) == 0:
            errors.append("Pusty plik: " + name)
            continue
        hinted = str(item.get("mime") or "")
        mime = sniff_mime(raw, name, hinted)
        kind = kind_from_mime(mime)
        limit = MAX_IMAGE_BYTES if kind == "image" else MAX_DOC_BYTES
        if len(raw) > limit:
            errors.append("Za duży plik: " + name)
            continue
        out.append(
            {
                "name": name,
                "mime": mime,
                "kind": kind,
                "size": len(raw),
                "data_base64": base64.b64encode(raw).decode("ascii"),
            }
        )
    return out, errors
