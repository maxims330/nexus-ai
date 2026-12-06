import threading
import logging
from pathlib import Path

import requests
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.factory import Factory
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.scrollview import ScrollView

from nexus_ui.app_base import NexusAppBase
from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.storage import DEFAULT_SETTINGS


class NexusApp(NexusAppBase):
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
            pin = "PIN · " if item.get("pinned") else ""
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
            send_btn.text = ""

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
        threading.Thread(target=self._capture_memory_background, args=(message,), daemon=True).start()
        threading.Thread(
            target=self._request_reply,
            args=(message, history_snapshot, memory_snapshot, settings_snapshot),
            daemon=True,
        ).start()

    def _capture_memory_background(self, message: str) -> None:
        """Conservative local extraction; never blocks the reply/model pipeline."""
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

    def _unlock_send(self) -> None:
        self.request_in_progress = False
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = False
            send_btn.text = ""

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
        # Local memory retrieval runs on this worker, never on the UI thread.
        if hasattr(self, "memory_store"):
            try:
                memory_snapshot = self.memory_store.context_for(message, limit=12)
            except Exception:
                import logging
                logging.getLogger("NEXUS.memory").exception("Memory retrieval failed")
        payload = {
            "message": message,
            "history": history_snapshot,
            "memory": memory_snapshot,
            "assistant_name": settings_snapshot.get("assistant_name", "NEXUS"),
            "personality": settings_snapshot.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": settings_snapshot.get("custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": length,
        }
        lower_message = message.lower()
        repair_intent = any(term in lower_message for term in (
            "napraw", "mam błąd", "mam blad", "nie działa", "nie dziala",
            "crash", "wywala", "bug", "error", "raport diagnostyczny",
        ))
        try:
            session_token = str(settings_snapshot.get("ghost_session_token") or "").strip()
            if repair_intent and not session_token:
                session_response = requests.post(base + "/ghost/session", timeout=20)
                session_response.raise_for_status()
                session_token = str(session_response.json().get("session_token") or "").strip()
                if len(session_token) < 32:
                    raise ValueError("Serwer nie zwrócił prawidłowej sesji autonaprawy.")
                Clock.schedule_once(
                    lambda _dt, token=session_token: self._save_ghost_session_token(token), 0
                )
            if session_token:
                payload["session_id"] = session_token
            if repair_intent:
                log_path = getattr(self, "runtime_log_path", None)
                if log_path and Path(log_path).is_file():
                    try:
                        with Path(log_path).open("r", encoding="utf-8", errors="replace") as handle:
                            handle.seek(max(0, Path(log_path).stat().st_size - 14000))
                            payload["diagnostics"] = handle.read()[-12000:]
                    except OSError:
                        payload["diagnostics"] = ""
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
            if any(
                isinstance(item, dict) and item.get("code") == "invalid_session"
                for item in (data.get("errors") or [])
            ):
                # Render may restart and lose its ephemeral Ghost Hand SQLite file.
                # Refresh the opaque token once, then retry the same request.
                session_response = requests.post(base + "/ghost/session", timeout=20)
                session_response.raise_for_status()
                session_token = str(session_response.json().get("session_token") or "").strip()
                if len(session_token) < 32:
                    raise ValueError("Nie udało się odnowić sesji autonaprawy.")
                payload["session_id"] = session_token
                Clock.schedule_once(
                    lambda _dt, token=session_token: self._save_ghost_session_token(token), 0
                )
                response = requests.post(base + "/chat", json=payload, timeout=90)
                response.raise_for_status()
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
            logging.getLogger("NEXUS.runtime").exception("NEXUS backend SSL failure")
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Błąd SSL przy połączeniu HTTPS. Sprawdź certyfikat serwera."
                ),
                0,
            )
        except requests.exceptions.ConnectionError:
            logging.getLogger("NEXUS.runtime").exception("NEXUS backend connection failure")
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Brak połączenia z backendem. Sprawdź internet i adres HTTPS."
                ),
                0,
            )
        except requests.exceptions.Timeout:
            logging.getLogger("NEXUS.runtime").exception("NEXUS backend request timeout")
            Clock.schedule_once(
                lambda _dt: self._show_error("Serwer nie odpowiedział na czas (timeout)."),
                0,
            )
        except (requests.RequestException, ValueError) as exc:
            logging.getLogger("NEXUS.runtime").exception("NEXUS request failed")
            Clock.schedule_once(
                lambda _dt, e=str(exc)[:180]: self._show_error("Błąd odpowiedzi: " + e),
                0,
            )

    def _save_ghost_session_token(self, token: str) -> None:
        if token and len(token) >= 32:
            self.settings["ghost_session_token"] = token
            self.persist()

    def _show_reply(self, answer, report=None) -> None:
        """Render a completed reply defensively so a secondary UI/storage error
        cannot terminate the conversation flow after the backend has responded.
        """
        try:
            if isinstance(report, dict):
                self.last_model_report = report
            self.history.append({"role": "assistant", "content": answer})
            try:
                self.persist()
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Reply received but conversation persistence failed"
                )
            try:
                self.add_bubble(answer, "assistant")
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Reply received but assistant bubble rendering failed"
                )
            try:
                used = ", ".join(
                    str(x) for x in (self.last_model_report.get("models_used") or [])[:3]
                )
                self.chat_screen.status_text = ("Model: " + used) if used else "Gotowy"
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Reply received but chat status update failed"
                )
        except Exception:
            logging.getLogger("NEXUS.runtime").exception(
                "Unexpected failure while finalizing assistant reply"
            )
            try:
                self.chat_screen.status_text = "Odpowiedź odebrana, wystąpił błąd wyświetlania."
            except Exception:
                pass
        finally:
            try:
                self._unlock_send()
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Failed to unlock send control after reply"
                )
        try:
            Clock.schedule_once(
                lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0),
                0.08,
            )
        except Exception:
            logging.getLogger("NEXUS.runtime").exception(
                "Failed to schedule chat scroll after reply"
            )

    def _show_error(self, message: str) -> None:
        self.chat_screen.status_text = message
        self._unlock_send()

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
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        popup = Factory.NexusPopup(title="Dodaj", content=content, size_hint=(0.88, 0.42))

        def add_path_dialog(*_):
            popup.dismiss()
            field = Factory.NexusField(hint_text="Ścieżka lub opis załącznika", multiline=False)
            form = BoxLayout(orientation="vertical", padding=10, spacing=8)
            form.add_widget(field)
            actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
            ok = Factory.NexusButton(text="Dodaj")
            cancel = Factory.NexusButton(text="Anuluj")
            actions.add_widget(ok)
            actions.add_widget(cancel)
            form.add_widget(actions)
            editor = Factory.NexusPopup(title="Załącznik", content=form, size_hint=(0.9, 0.4))

            def save(*_):
                name = field.text.strip()
                if name:
                    self.pending_attachments.append(
                        {"name": Path(name).name[:80], "path": name[:500], "kind": "file"}
                    )
                    self._refresh_attachment_bar()
                editor.dismiss()

            ok.bind(on_release=save)
            cancel.bind(on_release=editor.dismiss)
            editor.open()

        for label, handler in (
            ("Plik / dokument", add_path_dialog),
            ("Anuluj", lambda *_: popup.dismiss()),
        ):
            b = Factory.NexusButton(text=label, size_hint_y=None, height=44)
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
        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        popup = Factory.NexusPopup(
            title="Odpowiedź NEXUSA", content=content,
            size_hint=(0.88, None), height=dp(250)
        )

        def copy_selected(*_):
            Clipboard.copy(str(item.get("content") or ""))
            popup.dismiss()
            self.chat_screen.status_text = "Skopiowano tę odpowiedź"

        def edit_selected(*_):
            popup.dismiss()
            editor_box = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
            editor = Factory.NexusField(text=str(item.get("content") or ""), multiline=True)
            editor_box.add_widget(editor)
            actions = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(8))
            save_btn = Factory.NexusButton(text="Zapisz", accent=True)
            cancel_btn = Factory.NexusButton(text="Anuluj")
            actions.add_widget(save_btn)
            actions.add_widget(cancel_btn)
            editor_box.add_widget(actions)
            edit_popup = Factory.NexusPopup(
                title="Edytuj odpowiedź", content=editor_box,
                size_hint=(0.94, 0.78)
            )

            def save_edit(*_args):
                value = editor.text.strip()
                if not value:
                    self.popup("Edycja", "Odpowiedź nie może być pusta.")
                    return
                self.history[message_index]["content"] = value[:8000]
                self.persist()
                self.render_history()
                self.chat_screen.status_text = "Zapisano edycję odpowiedzi"
                edit_popup.dismiss()

            save_btn.bind(on_release=save_edit)
            cancel_btn.bind(on_release=edit_popup.dismiss)
            edit_popup.open()

        def retry_selected(*_):
            popup.dismiss()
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

        for label, handler, accent in (
            ("Kopiuj", copy_selected, False),
            ("Edytuj odpowiedź", edit_selected, False),
            ("Ponów odpowiedź", retry_selected, True),
            ("Zamknij", lambda *_: popup.dismiss(), False),
        ):
            button = Factory.NexusButton(
                text=label, size_hint_y=None, height=dp(44), accent=accent
            )
            button.bind(on_release=handler)
            content.add_widget(button)
        popup.open()

    def open_message_menu(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        popup = Factory.NexusPopup(title="Wiadomość", content=content, size_hint=(0.88, 0.4))
        for label, handler in (
            ("Kopiuj ostatnią odpowiedź", lambda *_: (popup.dismiss(), self.copy_last_assistant())),
            ("Ponów ostatnią odpowiedź", lambda *_: (popup.dismiss(), self.retry_last())),
            ("Anuluj", lambda *_: popup.dismiss()),
        ):
            b = Factory.NexusButton(text=label, size_hint_y=None, height=44)
            b.bind(on_release=handler)
            content.add_widget(b)
        popup.open()

    def _fill_settings_screen(self) -> None:
        ids = self.settings_screen.ids
        if "assistant_name" not in ids:
            return
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        # Theme is controlled by the live theme tiles, not a removed legacy spinner.
        length_map = {
            "short": "Krótka odpowiedź",
            "balanced": "Zwykła długość",
            "detailed": "Szczegółowa odpowiedź",
        }
        ids.response_length.text = length_map.get(
            self.settings.get("response_length", "balanced"), "Zwykła długość"
        )
        think_map = {
            "fast": "Tryb szybki",
            "standard": "Tryb zwykły",
            "deep": "Tryb intensywny",
        }
        if "thinking_mode" in ids:
            ids.thinking_mode.text = think_map.get(
                self.settings.get("thinking_mode", "standard"), "Tryb zwykły"
            )
        if "multi_brain" in ids:
            ids.multi_brain.text = (
                "Włączone" if self.settings.get("multi_brain") else "Wyłączone"
            )
        ids.model_select.values = tuple(item["label"] for item in self.model_options)
        selected = self.settings.get("preferred_model", "auto")
        ids.model_select.text = next(
            (item["label"] for item in self.model_options if item["id"] == selected),
            self.model_options[0]["label"],
        )

    def save_settings_screen(self) -> None:
        ids = self.settings_screen.ids
        url = ids.api_url.text.strip().rstrip("/")
        if not url.startswith("https://"):
            self.popup("HTTPS", "Adres musi zaczynać się od https://")
            return
        from nexus_ui.storage import is_valid_backend_url
        from nexus_ui.themes import normalize_theme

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
                "theme": normalize_theme(self.settings.get("theme", "mint")),
            }
        )
        self.apply_theme(self.settings["theme"], persist=True)
        self._sync_chat_header()
        self.chat_screen.status_text = "Ustawienia zapisane"
        self.go_chat()
        self.refresh_available_models()

    def open_memory_manager(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        search = Factory.NexusField(hint_text="Szukaj w pamięci...", multiline=False,
                                    size_hint_y=None, height=dp(42))
        content.add_widget(search)
        scroll = ScrollView(size_hint=(1, 1))
        list_box = BoxLayout(orientation="vertical", size_hint_y=None, spacing=6)
        list_box.bind(minimum_height=list_box.setter("height"))
        scroll.add_widget(list_box)
        content.add_widget(scroll)
        popup = Factory.NexusPopup(title="Pamięć długoterminowa", content=content,
                                   size_hint=(0.94, 0.78))

        def refresh(*_args):
            list_box.clear_widgets()
            query = search.text.strip()
            rows = self.memory_store.search(query, 100) if query else self.memory_store.list(100)
            if not rows:
                list_box.add_widget(Label(
                    text="Nie ma jeszcze pasujących wspomnień. NEXUS zapamiętuje ważne informacje z rozmów.",
                    size_hint_y=None, height=dp(58), color=self.c_muted
                ))
            for item in rows:
                row = BoxLayout(size_hint_y=None, height=dp(66), spacing=dp(6))
                label = Label(
                    text="[{}] {}".format(item["category"], item["content"]),
                    size_hint_x=0.72, color=self.c_text, halign="left", valign="middle",
                    font_size="11sp"
                )
                label.bind(size=lambda widget, size: setattr(widget, "text_size", (size[0], None)))
                edit = Factory.NexusButton(text="Edytuj", size_hint_x=None, width=dp(62))
                delete = Factory.NexusButton(text="Usuń", size_hint_x=None, width=dp(54))
                edit.bind(on_release=lambda _b, record=dict(item): edit_memory(record))
                delete.bind(on_release=lambda _b, mid=item["id"]: delete_memory(mid))
                row.add_widget(label)
                row.add_widget(edit)
                row.add_widget(delete)
                list_box.add_widget(row)

        def edit_memory(record=None):
            is_new = record is None
            field = Factory.NexusField(
                text="" if is_new else record["content"], multiline=True
            )
            form = BoxLayout(orientation="vertical", padding=dp(10), spacing=dp(8))
            form.add_widget(field)
            actions = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
            save = Factory.NexusButton(text="Zapisz", accent=True)
            cancel = Factory.NexusButton(text="Anuluj")
            actions.add_widget(save)
            actions.add_widget(cancel)
            form.add_widget(actions)
            editor = Factory.NexusPopup(
                title="Nowe wspomnienie" if is_new else "Edytuj wspomnienie",
                content=form, size_hint=(0.92, 0.58)
            )

            def save_item(*_args):
                value = field.text.strip()
                if not value:
                    self.popup("Pamięć", "Treść nie może być pusta.")
                    return
                if is_new:
                    saved = self.memory_store.add(value, "note", "manual")
                else:
                    saved = self.memory_store.update(record["id"], value)
                if not saved:
                    self.popup("Pamięć", "Nie zapisano. Sprawdź treść lub czy nie zawiera danych wrażliwych.")
                    return
                self.refresh_memory_cache()
                self.persist()
                refresh()
                editor.dismiss()

            save.bind(on_release=save_item)
            cancel.bind(on_release=editor.dismiss)
            editor.open()

        def delete_memory(memory_id):
            if self.memory_store.delete(memory_id):
                self.refresh_memory_cache()
                self.persist()
                refresh()

        actions = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        add = Factory.NexusButton(text="Dodaj")
        export = Factory.NexusButton(text="Eksportuj")
        close = Factory.NexusButton(text="Zamknij")
        add.bind(on_release=lambda *_: edit_memory())
        export.bind(on_release=lambda *_: (
            Clipboard.copy(self.memory_store.export_json()),
            setattr(self.chat_screen, "status_text", "Eksport pamięci skopiowany")
        ))
        close.bind(on_release=popup.dismiss)
        actions.add_widget(add)
        actions.add_widget(export)
        actions.add_widget(close)
        content.add_widget(actions)
        search.bind(text=refresh)
        refresh()
        popup.open()

    def confirm_clear_history(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(Label(text="Wyczyścić aktywną rozmowę?"))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        popup = Factory.NexusPopup(title="Potwierdź", content=content, size_hint=(0.85, 0.3))
        yes = Factory.NexusButton(text="Usuń")
        no = Factory.NexusButton(text="Anuluj")
        actions.add_widget(yes)
        actions.add_widget(no)
        content.add_widget(actions)
        yes.bind(on_release=lambda *_: self._clear_history(popup))
        no.bind(on_release=popup.dismiss)
        popup.open()

    def _clear_history(self, popup) -> None:
        self.history = []
        self.persist()
        self.render_history()
        popup.dismiss()
        self.chat_screen.status_text = "Rozmowa wyczyszczona"

    def popup(self, title: str, message: str) -> None:
        Factory.NexusPopup(title=title, content=Label(text=message), size_hint=(0.85, 0.3)).open()
