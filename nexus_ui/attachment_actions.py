"""UI actions for attachments using nexus_ui.attachments pickers."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup

from nexus_ui.attachments import format_attachment_note, pick_files, read_text_preview


class AttachmentActionsMixin:
    def open_plus_menu(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        popup = Popup(title="Dodaj załącznik", content=content, size_hint=(0.9, 0.48))

        def on_picked(items):
            for item in items:
                self.pending_attachments.append(item)
            self._refresh_attachment_bar()
            mode_note = "Wybrano z systemu. "
            self.chat_screen.status_text = mode_note + format_attachment_note(items)[:120]

        def pick_image(*_):
            popup.dismiss()
            mode = pick_files(on_picked, images_only=True)
            if mode == "failed":
                self.popup(
                    "Załączniki",
                    "Nie udało się otworzyć systemowego wyboru plików na tej platformie.",
                )

        def pick_any(*_):
            popup.dismiss()
            mode = pick_files(on_picked, images_only=False)
            if mode == "failed":
                self.popup(
                    "Załączniki",
                    "Nie udało się otworzyć systemowego wyboru plików na tej platformie.",
                )

        for label, handler in (
            ("Zdjęcie z urządzenia", pick_image),
            ("Dokument / plik", pick_any),
            ("Anuluj", lambda *_: popup.dismiss()),
        ):
            b = Button(text=label, size_hint_y=None, height=48)
            b.bind(on_release=handler)
            content.add_widget(b)
        popup.open()

    def _refresh_attachment_bar(self) -> None:
        bar = self.chat_screen.ids.get("attach_bar")
        if bar is None:
            return
        bar.clear_widgets()
        if not self.pending_attachments:
            bar.height = 0
            return
        bar.height = dp(36)
        for index, item in enumerate(list(self.pending_attachments[:6])):
            chip = BoxLayout(size_hint_x=None, width=dp(140), spacing=dp(4))
            name = str(item.get("name") or "plik")[:18]
            lab = Label(
                text=name,
                color=self.c_muted,
                font_size="10sp",
                size_hint_x=0.75,
            )
            rm = Button(
                text="×",
                size_hint_x=0.25,
                background_normal="",
                background_color=self.c_panel,
                color=self.c_text,
            )
            rm.bind(on_release=lambda _b, i=index: self._remove_attachment(i))
            chip.add_widget(lab)
            chip.add_widget(rm)
            bar.add_widget(chip)

    def _remove_attachment(self, index: int) -> None:
        if 0 <= index < len(self.pending_attachments):
            del self.pending_attachments[index]
        self._refresh_attachment_bar()

    def _compose_message_with_attachments(self, message: str) -> str:
        if not self.pending_attachments:
            return message
        note = format_attachment_note(self.pending_attachments)
        previews = []
        for item in self.pending_attachments[:3]:
            path = item.get("path") or ""
            if item.get("kind") == "document" and path and not str(path).startswith("content:"):
                text = read_text_preview(path, limit=2500)
                if text:
                    previews.append(
                        "--- Zawartość {}: ---\n{}".format(item.get("name", "plik"), text)
                    )
        parts = [p for p in (message, note, "\n\n".join(previews)) if p]
        return "\n".join(parts).strip()
