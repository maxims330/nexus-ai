import threading
from pathlib import Path

import requests
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.factory import Factory
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView
from kivy.uix.widget import Widget

from nexus_ui.app_base import NexusAppBase
from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.storage import DEFAULT_SETTINGS


class NexusApp(NexusAppBase):
    def new_conversation(self) -> None:
        if self.request_in_progress:
            self.popup("Poczekaj", "Trwa generowanie odpowiedzi.")
            return
        self.conversations.create(title="Nowa rozmowa")
        print("NEXUS_NEW_CONVERSATION", flush=True)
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
        rows = self.conversations.search(query) if query else self.conversations.list_visible()
        if not rows:
            box.add_widget(
                Label(
                    text="Brak rozmów. Utwórz nowy czat.",
                    size_hint_y=None,
                    height=dp(48),
                    color=self.c_muted,
                )
            )
            return
        import time as _time
        for item in rows:
            line = BoxLayout(size_hint_y=None, height=dp(64), spacing=dp(6), padding=(0, dp(4)))
            pin = "» " if item.get("pinned") else ""
            title = pin + str(item.get("title") or "Rozmowa")
            updated = float(item.get("updated_at") or 0)
            try:
                date_str = _time.strftime("%d.%m %H:%M", _time.localtime(updated)) if updated else ""
            except Exception:
                date_str = ""
            col = BoxLayout(orientation="vertical", size_hint_x=0.68)
            btn = Factory.NexusButton(
                text=title,
                size_hint_y=None,
                height=dp(28),
                background_normal="",
                background_color=self.c_card,
                color=self.c_text,
                bold=True,
                font_size="13sp",
                halign="left",
                valign="middle",
                text_size=(None, None),
                padding=(dp(10), 0),
            )
            btn.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - dp(12), None)))
            btn.bind(on_release=lambda _b, cid=item["id"]: self.open_conversation(cid))
            dlab = Label(
                text=date_str,
                size_hint_y=None,
                height=dp(18),
                font_size="10sp",
                color=self.c_muted,
                halign="left",
                padding=(dp(10), 0),
            )
            col.add_widget(btn)
            col.add_widget(dlab)
            pin_btn = Factory.NexusButton(
                text="PIN",
                size_hint_x=None,
                width=dp(48),
                background_normal="",
                background_color=self.c_panel,
                color=self.c_accent_line if item.get("pinned") else self.c_muted,
                font_size="11sp",
                bold=True,
            )
            pin_btn.bind(on_release=lambda _b, cid=item["id"]: self._pin_and_refresh(cid))
            del_btn = Factory.NexusButton(
                text="USUŃ",
                size_hint_x=None,
                width=dp(56),
                background_normal="",
                background_color=self.c_panel,
                color=self.c_muted,
                font_size="11sp",
            )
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

    def send_message(self) -> None:
        if self.request_in_progress:
            return
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        if self.pending_attachments:
            names = ", ".join(a.get("name", "plik") for a in self.pending_attachments[:8])
            note = "[Załączniki lokalne: {}]".format(names)
            message = (message + "\n" + note).strip() if message else note
        if not message:
            return
        if len(message) > 4000:
            self.popup("Za długa wiadomość", "Limit to 4000 znaków.")
            return

        self.request_in_progress = True
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = True
            send_btn.text = "..."

        field.text = ""
        self.pending_attachments = []
        self._refresh_attachment_bar()
        self.history.append({"role": "user", "content": message})
        self.add_bubble(message, "user")
        self.persist()
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        if hasattr(self, "memory_store"):
            threading.Thread(
                target=self._capture_memory_background,
                args=(message,),
                daemon=True,
            ).start()
        threading.Thread(
            target=self._request_reply,
            args=(message, history_snapshot, memory_snapshot, settings_snapshot),
            daemon=True,
        ).start()

    def _capture_memory_background(self, message: str) -> None:
        """Conservative local memory extraction; never blocks chat generation."""
        try:
            saved = self.memory_store.capture_user_message(message)
            if saved:
                Clock.schedule_once(lambda _dt: self._after_memory_capture(), 0)
        except Exception:
            import logging
            logging.getLogger("NEXUS.memory").exception("Background memory capture failed")

    def _after_memory_capture(self) -> None:
        self.refresh_memory_cache()
        self.persist()
        self._refresh_settings_info()

    def _unlock_send(self) -> None:
        self.request_in_progress = False
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = False
            send_btn.text = "WYŚLIJ"

    def _request_reply(self, message, history_snapshot, memory_snapshot, settings_snapshot):
        base = str(settings_snapshot.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._show_error("Ustaw adres HTTPS serwera w menu."), 0
            )
            return
        thinking = str(settings_snapshot.get("thinking_mode") or "standard")
        length = settings_snapshot.get("response_length", "balanced")
        if thinking == "fast":
            length = "short"
        elif thinking == "deep":
            length = "detailed"
        # Retrieval is local and runs on this worker, never on the Kivy UI thread.
        if hasattr(self, "memory_store"):
            try:
                memory_snapshot = self.memory_store.context_for(message, limit=12)
            except Exception:
                import logging
                logging.getLogger("NEXUS.memory").exception("Memory retrieval failed")
        conversation_context = ""
        try:
            conversation_context = self.conversations.context_for(
                message, limit=6, max_chars=5000
            )
        except Exception:
            import logging
            logging.getLogger("NEXUS.memory").exception("Conversation retrieval failed")
        payload = {
            "message": message,
            "history": history_snapshot,
            "memory": memory_snapshot,
            "conversation_context": conversation_context,
            "assistant_name": settings_snapshot.get("assistant_name", "NEXUS"),
            "personality": settings_snapshot.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": settings_snapshot.get("custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": length,
        }
        try:
            response = requests.post(base + "/chat", json=payload, timeout=90)
            if response.status_code >= 400:
                detail = ""
                try:
                    detail = str(response.json().get("detail") or "")[:200]
                except ValueError:
                    detail = (response.text or "")[:200]
                raise requests.HTTPError(
                    "HTTP {} {}".format(response.status_code, detail).strip(),
                    response=response,
                )
            data = response.json()
            answer = normalize_reply(str(data.get("reply", "")))
            if not is_usable_reply(answer):
                raise ValueError(
                    "Otrzymano niepełną odpowiedź modelu. Spróbuj ponownie."
                )
            report = {
                "models_used": data.get("models_used", []),
                "model_answers": data.get("model_answers", []),
                "synthesis_model": data.get("synthesis_model"),
                "errors": data.get("errors", []),
            }
            Clock.schedule_once(lambda _dt: self._show_reply(answer, report), 0)
        except requests.exceptions.SSLError:
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Błąd SSL przy połączeniu HTTPS. Sprawdź certyfikat serwera."
                ),
                0,
            )
        except requests.exceptions.ConnectionError:
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Brak połączenia z backendem. Sprawdź internet i adres HTTPS."
                ),
                0,
            )
        except requests.exceptions.Timeout:
            Clock.schedule_once(
                lambda _dt: self._show_error("Serwer nie odpowiedział na czas (timeout)."),
                0,
            )
        except (requests.RequestException, ValueError) as exc:
            Clock.schedule_once(
                lambda _dt, e=str(exc)[:180]: self._show_error("Błąd odpowiedzi: " + e),
                0,
            )

    def _show_reply(self, answer, report=None) -> None:
        self.last_model_report = report or self.last_model_report
        self.history.append({"role": "assistant", "content": answer})
        self.persist()
        self.add_bubble(answer, "assistant")
        used = ", ".join(str(x) for x in (self.last_model_report.get("models_used") or [])[:3])
        self.chat_screen.status_text = ("Model: " + used) if used else "Gotowy"
        self._unlock_send()
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.08)

    def _show_error(self, message: str) -> None:
        self.chat_screen.status_text = message
        self._unlock_send()

    def copy_text(self, text: str) -> None:
        """Copy-icon under a NEXUS answer."""
        Clipboard.copy(str(text or ""))
        self.chat_screen.status_text = "Skopiowano odpowiedź"

    def copy_last_assistant(self) -> None:
        for item in reversed(self.history):
            if item.get("role") == "assistant":
                Clipboard.copy(str(item.get("content") or ""))
                self.chat_screen.status_text = "Skopiowano odpowiedź"
                return
        self.popup("Kopiuj", "Brak odpowiedzi asystenta do skopiowania.")

    def retry_last(self) -> None:
        if self.request_in_progress:
            return
        if not self.history or self.history[-1].get("role") != "assistant":
            self.popup("Ponów", "Brak odpowiedzi do ponowienia.")
            return
        self.history.pop()
        last_user = None
        for item in reversed(self.history):
            if item.get("role") == "user":
                last_user = item.get("content")
                break
        if not last_user:
            self.popup("Ponów", "Brak pytania użytkownika.")
            return
        if self.history and self.history[-1].get("role") == "user":
            self.history.pop()
        self.persist()
        self.render_history()
        field = self.chat_screen.ids.message_input
        field.text = last_user
        self.send_message()

    def open_plus_menu(self) -> None:
        from nexus_ui.sheets import open_menu

        def add_path_dialog():
            def save(value):
                if value:
                    self.pending_attachments.append(
                        {"name": Path(value).name[:80], "path": value[:500], "kind": "file"}
                    )
                    self._refresh_attachment_bar()
                return True

            self._open_text_editor(
                "Załącznik", "", on_save=save, hint="Ścieżka lub opis załącznika",
                height=dp(56), max_len=500,
            )

        def note_photo():
            self.pending_attachments.append(
                {"name": "zdjecie.jpg", "path": "", "kind": "image"}
            )
            self._refresh_attachment_bar()
            self.chat_screen.status_text = (
                "Załącznik obrazu: etykieta lokalna. Backend /chat przyjmuje tekst."
            )

        open_menu(
            self,
            (
                ("note", "Plik / dokument", add_path_dialog, False),
                ("image", "Zdjęcie (etykieta)", note_photo, False),
            ),
        )

    def _refresh_attachment_bar(self) -> None:
        bar = self.chat_screen.ids.get("attach_bar")
        if bar is None:
            return
        bar.clear_widgets()
        if not self.pending_attachments:
            bar.height = 0
            return
        bar.height = dp(28)
        names = ", ".join(a.get("name", "?") for a in self.pending_attachments[:5])
        bar.add_widget(
            Label(
                text="Załączniki: " + names,
                color=self.c_muted,
                font_size="10sp",
                halign="left",
                text_size=(None, None),
            )
        )

    def open_assistant_message_menu(self, message_index: int) -> None:
        if message_index < 0 or message_index >= len(self.history):
            return
        item = self.history[message_index]
        if item.get("role") != "assistant":
            return
        from nexus_ui.sheets import open_menu

        def copy_selected():
            Clipboard.copy(str(item.get("content") or ""))
            self.chat_screen.status_text = "Skopiowano tę odpowiedź"

        def edit_selected():
            self._open_text_editor(
                "Edytuj odpowiedź",
                str(item.get("content") or ""),
                on_save=save_edit,
                height=dp(220),
            )

        def save_edit(value):
            if not value:
                self.popup("Edycja", "Odpowiedź nie może być pusta.")
                return False
            self.history[message_index]["content"] = value[:8000]
            self.persist()
            self.render_history()
            self.chat_screen.status_text = "Zapisano edycję odpowiedzi"
            return True

        def retry_selected():
            if self.request_in_progress:
                return
            user_index = next(
                (i for i in range(message_index - 1, -1, -1)
                 if self.history[i].get("role") == "user"), None
            )
            if user_index is None:
                self.popup("Ponów", "Nie znaleziono pytania użytkownika.")
                return
            prompt = str(self.history[user_index].get("content") or "")
            self.history = self.history[:user_index]
            self.persist()
            self.render_history()
            self.chat_screen.ids.message_input.text = prompt
            self.send_message()

        open_menu(
            self,
            (
                ("copy", "Kopiuj", copy_selected, False),
                ("refresh", "Ponów odpowiedź", retry_selected, False),
                ("rename", "Edytuj odpowiedź", edit_selected, False),
            ),
        )

    def _open_text_editor(self, title, text, *, on_save, hint="", height=None, max_len=8000):
        """Compact editor sheet: field + Zapisz (primary) / Anuluj."""
        from nexus_ui.sheets import (
            action_bar, fit_popup_to_content, sheet_button, sheet_content, sheet_width,
        )

        content = sheet_content()
        field = Factory.NexusField(
            text=text, hint_text=hint, multiline=True,
            size_hint_y=None, height=height or dp(120),
        )
        content.add_widget(field)
        cancel = sheet_button("Anuluj", "secondary")
        save = sheet_button("Zapisz", "primary")
        content.add_widget(action_bar([cancel, save]))
        popup = Factory.NexusPopup(
            title=title, content=content, size_hint=(None, None),
            width=sheet_width(), height=dp(260),
        )

        def _save(*_):
            if on_save(field.text.strip()[:max_len]) is not False:
                popup.dismiss()

        save.bind(on_release=_save)
        cancel.bind(on_release=popup.dismiss)
        fit_popup_to_content(popup, content)
        popup.open()
        return popup

    def open_message_menu(self) -> None:
        from nexus_ui.sheets import open_menu, open_sheet

        if not any(i.get("role") == "assistant" for i in self.history):
            open_sheet(
                self,
                "Wiadomość",
                message="Nie ma jeszcze odpowiedzi do skopiowania ani ponowienia.",
                actions=(("Zamknij", None, "secondary"),),
            )
            return
        open_menu(
            self,
            (
                ("copy", "Kopiuj ostatnią odpowiedź", self.copy_last_assistant, False),
                ("refresh", "Ponów ostatnią odpowiedź", self.retry_last, False),
            ),
        )

    def _fill_settings_screen(self) -> None:
        # Same implementation as the one main.py installs (single source of truth).
        from nexus_ui.runtime_fixes import RuntimeFixesMixin

        RuntimeFixesMixin._fill_settings_screen(self)

    def save_settings_screen(self) -> None:
        ids = self.settings_screen.ids
        url = ids.api_url.text.strip().rstrip("/")
        if not url.startswith("https://"):
            self.popup("HTTPS", "Adres musi zaczynać się od https://")
            return
        from nexus_ui.storage import is_valid_backend_url
        if not is_valid_backend_url(url):
            self.popup("Adres", "Nieprawidłowy adres HTTPS.")
            return
        think = "standard"
        if "thinking_mode" in ids:
            think = {
                "Tryb szybki": "fast",
                "Tryb zwykły": "standard",
                "Tryb intensywny": "deep",
            }.get(ids.thinking_mode.text, "standard")
        multi = False
        if "multi_brain" in ids:
            multi = ids.multi_brain.text == "Włączone"
        self.settings.update(
            {
                "assistant_name": ids.assistant_name.text.strip()[:32] or "NEXUS",
                "api_url": url,
                "custom_instructions": ids.custom_instructions.text.strip()[:2000],
                "preferred_model": self.model_display_to_id.get(ids.model_select.text, "auto"),
                "response_length": {
                    "Krótka odpowiedź": "short",
                    "Zwykła długość": "balanced",
                    "Szczegółowa odpowiedź": "detailed",
                }.get(ids.response_length.text, "balanced"),
                "thinking_mode": think,
                "multi_brain": multi,
            }
        )
        self.apply_theme(self.settings.get("theme"), persist=True)
        self._sync_chat_header()
        self.chat_screen.status_text = "Ustawienia zapisane"
        self.go_chat()
        self.refresh_available_models()

    def open_memory_manager(self) -> None:
        from kivy.core.window import Window
        from nexus_ui.sheets import (
            action_bar, fit_popup_to_content, sheet_button, sheet_content, sheet_width,
            wrapped_label,
        )

        content = sheet_content()
        content.add_widget(
            wrapped_label(
                "Trwała pamięć NEXUSA. Wspomnienia są przechowywane lokalnie w SQLite i nie znikają przy zwykłej aktualizacji APK.",
                color=self.c_muted, font_size="13sp",
            )
        )
        search = Factory.NexusField(
            hint_text="Szukaj we wspomnieniach...", multiline=False,
            size_hint_y=None, height=dp(42),
        )
        content.add_widget(search)
        scroll = ScrollView(size_hint_y=None, do_scroll_x=False, bar_width=dp(2))
        list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=0)
        list_box.bind(minimum_height=list_box.setter("height"))
        scroll.add_widget(list_box)
        content.add_widget(scroll)

        def _fit_scroll(*_):
            scroll.height = min(list_box.height, Window.height * 0.42)

        list_box.bind(height=_fit_scroll)
        close = sheet_button("Zamknij", "secondary")
        add = sheet_button("Dodaj", "primary")
        export = sheet_button("Eksportuj", "secondary")
        content.add_widget(action_bar([close, export, add]))
        popup = Factory.NexusPopup(
            title="Pamięć długoterminowa", content=content, size_hint=(None, None),
            width=sheet_width(), height=dp(390),
        )
        popup.bind(on_dismiss=lambda *_: self._refresh_settings_info())
        self._memory_popup = popup

        def empty_state():
            box = BoxLayout(
                orientation="vertical", size_hint_y=None, spacing=dp(6),
                padding=(0, dp(14), 0, dp(10)),
            )
            box.bind(minimum_height=box.setter("height"))
            icon_row = BoxLayout(size_hint_y=None, height=dp(28))
            icon_row.add_widget(Widget())
            icon_row.add_widget(Factory.SheetEmptyIcon())
            icon_row.add_widget(Widget())
            box.add_widget(icon_row)
            box.add_widget(
                wrapped_label("Brak pasujących wspomnień", color=self.c_text,
                              font_size="15sp", halign="center")
            )
            box.add_widget(
                wrapped_label(
                    "NEXUS zapisuje wyraźne prośby o zapamiętanie i wybrane trwałe preferencje.",
                    color=self.c_muted, font_size="13sp", halign="center",
                )
            )
            return box

        def refresh(*_):
            list_box.clear_widgets()
            query = search.text.strip()
            rows = (
                self.memory_store.search(query, 100)
                if query else self.memory_store.list(100)
            )
            if not rows:
                list_box.add_widget(empty_state())
            for index, item in enumerate(rows):
                if index:
                    list_box.add_widget(Factory.Hairline())
                row = Factory.SheetRow()
                lab = wrapped_label(
                    "[{}] {}".format(item.get("category", "fact"), item.get("content", ""))[:900],
                    color=self.c_text, font_size="14sp",
                )
                holder = BoxLayout(orientation="vertical", padding=(0, dp(10)))
                holder.add_widget(Widget())
                holder.add_widget(lab)
                holder.add_widget(Widget())
                row.add_widget(holder)
                edit = Factory.SheetIconButton()
                edit.icon = "rename"
                delete = Factory.SheetIconButton()
                delete.icon = "trash"
                delete.danger = True
                edit.bind(on_release=lambda _b, record=dict(item): edit_memory(record))
                delete.bind(on_release=lambda _b, mid=item["id"]: delete_memory(mid))

                def _row_h(*_a, r=row, label=lab):
                    r.height = max(dp(52), label.height + dp(28))

                lab.bind(height=_row_h)
                _row_h()
                list_box.add_widget(row)
            _fit_scroll()

        def edit_memory(record=None):
            def save_item(value):
                value = str(value or "").strip()
                if not value:
                    return True
                if record is None:
                    saved = self.memory_store.add(value, "note", "manual")
                    if not saved:
                        self.popup("Pamięć", "Nie zapisano. Sprawdź treść lub usuń dane wrażliwe.")
                        return False
                elif not self.memory_store.update(record["id"], value):
                    self.popup("Pamięć", "Nie udało się zaktualizować wspomnienia.")
                    return False
                self.refresh_memory_cache()
                self.persist()
                refresh()
                return True

            self._open_text_editor(
                "Nowe wspomnienie" if record is None else "Edytuj wspomnienie",
                "" if record is None else str(record.get("content") or ""),
                on_save=save_item,
                hint="Np. Wolę krótkie, konkretne odpowiedzi",
                height=dp(120),
                max_len=700,
            )

        def delete_memory(memory_id):
            if self.memory_store.delete(memory_id):
                self.refresh_memory_cache()
                self.persist()
                refresh()

        def export_memory(*_):
            Clipboard.copy(self.memory_store.export_json())
            self.chat_screen.status_text = "Eksport pamięci skopiowany do schowka"

        add.bind(on_release=lambda *_: edit_memory())
        export.bind(on_release=export_memory)
        close.bind(on_release=popup.dismiss)
        search.bind(text=refresh)
        refresh()
        fit_popup_to_content(popup, content)
        popup.open()

    def confirm_clear_history(self) -> None:
        self._confirm_destructive(
            "Wyczyścić rozmowę?",
            "Wszystkie wiadomości w aktywnej rozmowie zostaną usunięte. "
            "Tej operacji nie można cofnąć.",
            "Usuń rozmowę",
            lambda: self._clear_history(None),
        )

    def _clear_history(self, popup) -> None:
        self.history = []
        self.persist()
        self.render_history()
        if popup is not None:
            popup.dismiss()
        self.chat_screen.status_text = "Rozmowa wyczyszczona"

    def popup(self, title: str, message: str) -> None:
        from nexus_ui.sheets import open_sheet

        open_sheet(self, title, message=message, actions=(("OK", None, "link"),))
