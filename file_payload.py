# nexus_ui/file_payload.py

"""Build bounded attachment payloads from Android content URIs or local paths."""

from __future__ import annotations

import base64
from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from nexus_ui.mimeutil import kind_from_mime, sniff_mime

MAX_IMAGE_BYTES = 3 * 1024 * 1024
MAX_DOC_BYTES = 3 * 1024 * 1024
MAX_ATTACHMENTS = 3
_READ_CHUNK = 64 * 1024


def _read_android_uri(uri: str, max_bytes: int) -> bytes | None:
    """Read a content:// URI using Java byte[] APIs, bounded to max_bytes + 1."""
    stream = None
    output = None
    try:
        from jnius import autoclass, jarray  # type: ignore

        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        activity = PythonActivity.mActivity
        resolver = activity.getContentResolver()
        Uri = autoclass("android.net.Uri")
        ByteArrayOutputStream = autoclass("java.io.ByteArrayOutputStream")
        stream = resolver.openInputStream(Uri.parse(uri))
        if stream is None:
            return None

        output = ByteArrayOutputStream()
        buffer = jarray.zeros(_READ_CHUNK, "b")
        total = 0
        limit = max(0, int(max_bytes)) + 1
        while total < limit:
            count = int(stream.read(buffer))
            if count < 0:
                break
            if count == 0:
                continue
            take = min(count, limit - total)
            output.write(buffer, 0, take)
            total += take
        return bytes(output.toByteArray())
    except Exception:
        return None
    finally:
        if stream is not None:
            try:
                stream.close()
            except Exception:
                pass
        if output is not None:
            try:
                output.close()
            except Exception:
                pass


def _read_path(path: str, max_bytes: int) -> bytes | None:
    try:
        p = Path(path)
        if not p.is_file() or p.stat().st_size <= 0:
            return None
        with p.open("rb") as handle:
            return handle.read(max(0, int(max_bytes)) + 1)
    except OSError:
        return None


def load_attachment_bytes(item: dict) -> bytes | None:
    path = str(item.get("path") or item.get("uri") or "").strip()
    if not path:
        return None

    hinted_mime = str(item.get("mime") or "")
    hinted_kind = str(item.get("kind") or "")
    max_bytes = (
        MAX_IMAGE_BYTES
        if hinted_kind == "image" or hinted_mime.lower().startswith("image/")
        else MAX_DOC_BYTES
    )

    if path.startswith("content://"):
        return _read_android_uri(path, max_bytes)
    if path.startswith("file://"):
        parsed = urlparse(path)
        local_path = unquote(parsed.path)
        return _read_path(local_path, max_bytes)
    return _read_path(path, max_bytes)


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
