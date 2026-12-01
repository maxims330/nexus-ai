"""Attachment picking for NEXUS mobile.

On Android uses system ACTION_GET_CONTENT via pyjnius when available.
On desktop uses Kivy filechooser. Never claims a file was uploaded to the
model unless the backend accepts binary content.
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from typing import Callable


AttachmentCallback = Callable[[list[dict]], None]


def _meta_from_path(path: str, kind_hint: str = "file") -> dict:
    p = Path(path)
    mime, _ = mimetypes.guess_type(str(p))
    mime = mime or "application/octet-stream"
    kind = kind_hint
    if mime.startswith("image/"):
        kind = "image"
    elif mime.startswith("text/") or p.suffix.lower() in {".txt", ".md", ".py", ".json", ".csv"}:
        kind = "document"
    size = 0
    try:
        size = p.stat().st_size if p.is_file() else 0
    except OSError:
        size = 0
    return {
        "name": p.name[:120] or "plik",
        "path": str(p)[:800],
        "kind": kind,
        "mime": mime,
        "size": int(size),
    }


def pick_with_android_intent(on_result: AttachmentCallback, mime: str = "*/*") -> bool:
    """Launch Android document picker. Returns True if intent was started."""
    try:
        from jnius import autoclass, cast  # type: ignore
        from android import activity  # type: ignore
        from android.permissions import Permission, request_permissions  # type: ignore
    except Exception:
        return False

    try:
        request_permissions(
            [
                Permission.READ_EXTERNAL_STORAGE,
                Permission.READ_MEDIA_IMAGES,
            ]
        )
    except Exception:
        pass

    Intent = autoclass("android.content.Intent")
    PythonActivity = autoclass("org.kivy.android.PythonActivity")
    current = PythonActivity.mActivity
    intent = Intent(Intent.ACTION_GET_CONTENT)
    intent.setType(mime or "*/*")
    intent.addCategory(Intent.CATEGORY_OPENABLE)
    REQUEST = 9101

    def _on_activity_result(request_code, result_code, intent_data):
        if request_code != REQUEST:
            return
        Activity = autoclass("android.app.Activity")
        if result_code != Activity.RESULT_OK or intent_data is None:
            return
        uri = intent_data.getData()
        if uri is None:
            return
        # Resolve display name; path may be content://
        name = "zalacznik"
        try:
            resolver = current.getContentResolver()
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
        uri_s = str(uri.toString())
        kind = "image" if (mime or "").startswith("image") else "file"
        on_result(
            [
                {
                    "name": name[:120],
                    "path": uri_s[:800],
                    "kind": kind,
                    "mime": mime or "application/octet-stream",
                    "size": 0,
                    "uri": uri_s[:800],
                }
            ]
        )

    activity.bind(on_activity_result=_on_activity_result)
    current.startActivityForResult(intent, REQUEST)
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
        on_result([_meta_from_path(p) for p in selected[:5]])

    ok.bind(on_release=_ok)
    cancel.bind(on_release=popup.dismiss)
    popup.open()
    return True


def pick_files(on_result: AttachmentCallback, images_only: bool = False) -> str:
    """Try native Android, then desktop chooser.

    Returns mode used: 'android', 'desktop', or 'failed'.
    """
    mime = "image/*" if images_only else "*/*"
    if pick_with_android_intent(on_result, mime=mime):
        return "android"
    filters = ["*.png", "*.jpg", "*.jpeg", "*.webp", "*.gif"] if images_only else ["*"]
    if pick_with_kivy_filechooser(on_result, filters=filters):
        return "desktop"
    return "failed"


def format_attachment_note(items: list[dict]) -> str:
    if not items:
        return ""
    parts = []
    for item in items[:8]:
        parts.append(
            "{name} ({kind}, {mime})".format(
                name=item.get("name", "plik"),
                kind=item.get("kind", "file"),
                mime=item.get("mime", "?"),
            )
        )
    return "[Załączniki lokalne — backend /chat przyjmuje tekst: " + "; ".join(parts) + "]"


def read_text_preview(path: str, limit: int = 4000) -> str:
    """Read a small text file for inclusion in the chat message body."""
    try:
        data = Path(path).read_text(encoding="utf-8", errors="replace")
        return data[:limit]
    except OSError:
        return ""
