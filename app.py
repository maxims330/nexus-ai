"""NEXUS AI application entry built on NexusAppBase.

send_message has exactly one implementation path: RuntimeFixesMixin.
The legacy simplified variant that dropped binary attachments has been removed.
"""
from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from nexus_ui.app_base import NexusAppBase


class NexusApp(NexusAppBase):
    """Final application class. Mixins are installed explicitly in main.py."""

    def new_conversation(self) -> None:
        if self.request_in_progress:
            self.popup("Poczekaj", "Trwa generowanie odpowiedzi.")
            return
        self.conversations.create(title="Nowa rozmowa")
        self.history = []
        self.pending_attachments = []
        self.persist()
        self.render_history()
        self.go_chat()
        self.chat_screen.status_text = "Nowa rozmowa"

    def open_conversation(self, conversation_id: str) -> None:
        if self.request_in_progress:
            self.popup("Poczekaj", "Trwa generowanie odpowiedzi.")
            return
        item = self.conversations.set_active(conversation_id)
        if item is None:
            return
        self.history = list(item.get("messages") or [])
        self.pending_attachments = []
        self.persist()
        self.render_history()
        self.go_chat()

    def refresh_history_list(self) -> None:
        if not hasattr(self, "history_screen"):
            return
        ids = self.history_screen.ids
        if "conversation_list" not in ids:
            return
        box = ids.conversation_list
        box.clear_widgets()
        query = ""
        if "search_field" in ids:
            query = ids.search_field.text.strip()
        rows = (self.conversations.search(query) if query
                else self.conversations.list_visible())
        if not rows:
            box.add_widget(Label(text="Brak rozmow. Utworz nowy czat.",
                                 size_hint_y=None, height=dp(48),
                                 color=self.c_muted))
            return
        import time as _time
        for item in rows:
            line = BoxLayout(size_hint_y=None, height=dp(64),
                             spacing=dp(6), padding=(0, dp(4)))
            pin = "PIN · " if item.get("pinned") else ""
            title = pin + str(item.get("title") or "Rozmowa")
            updated = float(item.get("updated_at") or 0)
            try:
                date_str = (_time.strftime("%d.%m %H:%M", _time.localtime(updated))
                            if updated else "")
            except Exception:
                date_str = ""
            col = BoxLayout(orientation="vertical", size_hint_x=0.68)
            from kivy.factory import Factory
            btn = Factory.NexusButton(
                text=title, size_hint_y=None, height=dp(28),
                background_normal="", background_color=self.c_card,
                color=self.c_text, bold=True, font_size="13sp")
            btn.bind(on_release=lambda _b, cid=item["id"]: self.open_conversation(cid))
            dlab = Label(text=date_str, size_hint_y=None, height=dp(18),
                         font_size="10sp", color=self.c_muted, halign="left")
            col.add_widget(btn)
            col.add_widget(dlab)
            pin_btn = Factory.NexusButton(
                text="PIN", size_hint_x=None, width=dp(48),
                background_normal="", background_color=self.c_panel,
                color=self.c_accent_line if item.get("pinned") else self.c_muted,
                font_size="11sp", bold=True)
            pin_btn.bind(on_release=lambda _b, cid=item["id"]: self._pin_and_refresh(cid))
            del_btn = Factory.NexusButton(
                text="USUN", size_hint_x=None, width=dp(56),
                background_normal="", background_color=self.c_panel,
                color=self.c_muted, font_size="11sp")
            del_btn.bind(on_release=lambda _b, cid=item["id"]: self._delete_and_refresh(cid))
            line.add_widget(col)
            line.add_widget(pin_btn)
            line.add_widget(del_btn)
            box.add_widget(line)

    def _pin_and_refresh(self, conversation_id: str) -> None:
        self.conversations.toggle_pin(conversation_id)
        self.refresh_history_list()

    def _delete_and_refresh(self, conversation_id: str) -> None:
        self.conversations.delete(conversation_id)
        active = self.conversations.active()
        self.history = list(active.get("messages") or [])
        self.persist()
        self.refresh_history_list()
        self.render_history()
