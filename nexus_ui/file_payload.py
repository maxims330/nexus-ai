"""Build attachment payloads from real device paths or content URIs."""

from __future__ import annotations

import base64
import mimetypes
from pathlib import Path
from typing import Any

# Hard limits — keep free-tier API requests manageable.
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
            # jnius may return bytearray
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
        size = p.stat().st_size
        if size <= 0:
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
    """Return (attachments for API, error messages for UI)."""
    out: list[dict[str, Any]] = []
    errors: list[str] = []
    for item in pending[:MAX_ATTACHMENTS]:
        name = str(item.get("name") or "plik")[:120]
        mime = str(item.get("mime") or mimetypes.guess_type(name)[0] or "application/octet-stream")
        kind = str(item.get("kind") or "file")
        raw = load_attachment_bytes(item)
        if raw is None:
            errors.append("Nie odczytano: " + name)
            continue
        limit = MAX_IMAGE_BYTES if kind == "image" or mime.startswith("image/") else MAX_DOC_BYTES
        if len(raw) > limit:
            errors.append("Za duży plik: " + name)
            continue
        if len(raw) == 0:
            errors.append("Pusty plik: " + name)
            continue
        b64 = base64.b64encode(raw).decode("ascii")
        out.append(
            {
                "name": name,
                "mime": mime,
                "kind": "image" if mime.startswith("image/") else kind,
                "size": len(raw),
                "data_base64": b64,
            }
        )
    return out, errors
