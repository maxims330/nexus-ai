"""Attachment picking for NEXUS mobile.

Android: ACTION_GET_CONTENT + ContentResolver metadata (name, MIME).
Never stores filter strings like image/* as the file MIME.
Desktop: Kivy filechooser.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Callable

from nexus_ui.mimeutil import kind_from_mime, sniff_mime

AttachmentCallback = Callable[[list[dict]], None]


def _meta_from_path(path: str) -> dict:
    p = Path(path)
    raw = b""
    try:
        if p.is_file() and p.stat().st_size <= 3 * 1024 * 1024:
            raw = p.read_bytes()[:64]
    except OSError:
        raw = b""
    mime = sniff_mime(raw, p.name, mimetypes.guess_type(str(p))[0] or "")
    size = 0
    try:
        size = p.stat().st_size if p.is_file() else 0
    except OSError:
        size = 0
    return {
        "name": (p.name or "plik")[:120],
        "path": str(p)[:800],
        "uri": str(p)[:800],
        "kind": kind_from_mime(mime),
        "mime": mime,
        "size": int(size),
    }


def _resolve_android_meta(activity, uri) -> dict:
    """Read display name and MIME from ContentResolver — not from Intent filter."""
    name = "zalacznik"
    mime = "application/octet-stream"
    try:
        resolver = activity.getContentResolver()
        try:
            detected = resolver.getType(uri)
            if detected:
                mime = str(detected)
        except Exception:
            pass
        cursor = resolver.query(uri, None, None, None, None)
        if cursor is not None:
            try:
                name_index = cursor.getColumnIndex("_display_name")
                if cursor.moveToFirst() and name_index >= 0:
                    name = str(cursor.getString(name_index) or name)
            finally:
                cursor.close()
    except Exception:
        pass
    if mime in {"*/*", "image/*", "application/*", "text/*", ""}:
        mime = mimetypes.guess_type(name)[0] or "application/octet-stream"
    uri_s = str(uri.toString())
    return {
        "name": name[:120],
        "path": uri_s[:800],
        "uri": uri_s[:800],
        "kind": kind_from_mime(mime),
        "mime": mime,
        "size": 0,
    }


def pick_with_android_intent(on_result: AttachmentCallback, images_only: bool = False) -> bool:
    try:
        from jnius import autoclass  # type: ignore
        from android import activity  # type: ignore
    except Exception:
        return False

    Intent = autoclass("android.content.Intent")
    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    current = PythonActivity.mActivity
    intent = Intent(Intent.ACTION_GET_CONTENT)
    # Filter only for the picker UI; final MIME comes from ContentResolver.
    intent.setType("image/*" if images_only else "*/*")
    intent.addCategory(Intent.CATEGORY_OPENABLE)
    intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
    REQUEST = 9101

    def _on_activity_result(request_code, result_code, intent_data):
        if request_code != REQUEST:
            return
        try:
            activity.unbind(on_activity_result=_on_activity_result)
        except Exception:
            pass
        Activity = autoclass("android.app.Activity")
        if result_code != Activity.RESULT_OK or intent_data is None:
            return
        uri = intent_data.getData()
        if uri is None:
            return
        meta = _resolve_android_meta(current, uri)
        on_result([meta])

    activity.bind(on_activity_result=_on_activity_result)
    try:
        current.startActivityForResult(intent, REQUEST)
    except Exception:
        try:
            activity.unbind(on_activity_result=_on_activity_result)
        except Exception:
            pass
        return False
    return True


def pick_with_kivy_filechooser(on_result: AttachmentCallback, filters=None) -> bool:
    try:
        from kivy.uix.filechooser import FileChooserListView
        from kivy.uix.boxlayout import BoxLayout
        from kivy.uix.button import Button
        from kivy.uix.popup import Popup
    except Exception:
        return False

    content = BoxLayout(orientation="vertical")
    chooser = FileChooserListView(filters=filters or ["*"], path=str(Path.home()))
    content.add_widget(chooser)
    actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
    ok = Button(text="Wybierz")
    cancel = Button(text="Anuluj")
    actions.add_widget(ok)
    actions.add_widget(cancel)
    content.add_widget(actions)
    popup = Popup(title="Wybierz plik", content=content, size_hint=(0.95, 0.9))

    def _ok(*_):
        selected = list(chooser.selection or [])
        popup.dismiss()
        if not selected:
            return
        on_result([_meta_from_path(p) for p in selected[:3]])

    ok.bind(on_release=_ok)
    cancel.bind(on_release=popup.dismiss)
    popup.open()
    return True


def pick_files(on_result: AttachmentCallback, images_only: bool = False) -> str:
    if pick_with_android_intent(on_result, images_only=images_only):
        return "android"
    filters = ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif"] if images_only else ["*"]
    if pick_with_kivy_filechooser(on_result, filters=filters):
        return "desktop"
    return "failed"


def format_attachment_note(items: list[dict]) -> str:
    """Return a short, readable note describing selected attachments."""
    names = [str(item.get("name") or "plik")[:100] for item in items[:6]]
    if not names:
        return ""
    return "Załączniki: " + ", ".join(names)


def read_text_preview(path: str, limit: int = 2500) -> str:
    """Read a bounded preview from a local plain-text file only."""
    value = str(path or "").strip()
    if not value or value.startswith(("content:", "content://", "file://")):
        return ""
    allowed = {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".log"}
    target = Path(value)
    if target.suffix.lower() not in allowed or limit <= 0:
        return ""
    try:
        raw = target.read_bytes()[: min(limit * 4, 16_000)]
    except OSError:
        return ""
    return raw.decode("utf-8-sig", errors="replace")[:limit].strip()
