import threading
from pathlib import Path

import requests
from kivy.clock import Clock
from kivy.core.clipboard import Clipboard
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from nexus_ui.app_base import NexusAppBase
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
                    text="Brak rozmow. Utworz nowy czat.",
                    size_hint_y=None,
                    height=dp(48),
                    color=self.c_muted,
                )
            )
            return
        for item in rows:
            line = BoxLayout(size_hint_y=None, height=dp(56), spacing=dp(6))
            pin = "* " if item.get("pinned") else ""
            btn = Button(
                text=pin + str(item.get("title") or "Rozmowa"),
                size_hint_x=0.72,
                background_normal="",
                background_color=self.c_card,
                color=self.c_text,
                halign="left",
                valign="middle",
                text_size=(None, None),
            )
            btn.bind(size=lambda w, s: setattr(w, "text_size", (s[0] - 10, None)))
            btn.bind(on_release=lambda _b, cid=item["id"]: self.open_conversation(cid))
            pin_btn = Button(
                text="PIN",
                size_hint_x=0.14,
                background_normal="",
                background_color=self.c_panel,
                color=self.c_muted,
            )
            pin_btn.bind(on_release=lambda _b, cid=item["id"]: self._pin_and_refresh(cid))
            del_btn = Button(
                text="X",
                size_hint_x=0.14,
                background_normal="",
                background_color=self.c_panel,
                color=self.c_muted,
            )
            del_btn.bind(on_release=lambda _b, cid=item["id"]: self._delete_and_refresh(cid))
            line.add_widget(btn)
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

    def send_message(self) -> None:
        if self.request_in_progress:
            return
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        if self.pending_attachments:
            names = ", ".join(a.get("name", "plik") for a in self.pending_attachments[:8])
            note = "[Zalaczniki lokalne: {}]".format(names)
            message = (message + "\n" + note).strip() if message else note
        if not message:
            return
        if len(message) > 4000:
            self.popup("Za dluga wiadomosc", "Limit to 4000 znakow.")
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
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedz..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        threading.Thread(
            target=self._request_reply,
            args=(message, history_snapshot, memory_snapshot, settings_snapshot),
            daemon=True,
        ).start()

    def _unlock_send(self) -> None:
        self.request_in_progress = False
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = False
            send_btn.text = "WYSLIJ"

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
        payload = {
            "message": message,
            "history": history_snapshot,
            "memory": memory_snapshot,
            "assistant_name": settings_snapshot.get("assistant_name", "NEXUS"),
            "personality": settings_snapshot.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": settings_snapshot.get("custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": length,
            "thinking_mode": thinking,
            "multi_brain": bool(settings_snapshot.get("multi_brain")),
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
            answer = str(data.get("reply", "")).strip()
            if not answer:
                raise ValueError("Pusta odpowiedz serwera.")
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
                    "Blad SSL przy polaczeniu HTTPS. Sprawdz certyfikat serwera."
                ),
                0,
            )
        except requests.exceptions.ConnectionError:
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Brak polaczenia z backendem. Sprawdz internet i adres HTTPS."
                ),
                0,
            )
        except requests.exceptions.Timeout:
            Clock.schedule_once(
                lambda _dt: self._show_error("Serwer nie odpowiedzial na czas (timeout)."),
                0,
            )
        except (requests.RequestException, ValueError) as exc:
            Clock.schedule_once(
                lambda _dt, e=str(exc)[:180]: self._show_error("Blad odpowiedzi: " + e),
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

    def copy_last_assistant(self) -> None:
        for item in reversed(self.history):
            if item.get("role") == "assistant":
                Clipboard.copy(str(item.get("content") or ""))
                self.chat_screen.status_text = "Skopiowano odpowiedz"
                return
        self.popup("Kopiuj", "Brak odpowiedzi asystenta do skopiowania.")

    def retry_last(self) -> None:
        if self.request_in_progress:
            return
        if not self.history or self.history[-1].get("role") != "assistant":
            self.popup("Ponow", "Brak odpowiedzi do ponowienia.")
            return
        self.history.pop()
        last_user = None
        for item in reversed(self.history):
            if item.get("role") == "user":
                last_user = item.get("content")
                break
        if not last_user:
            self.popup("Ponow", "Brak pytania uzytkownika.")
            return
        self.persist()
        self.render_history()
        field = self.chat_screen.ids.message_input
        field.text = last_user
        # Remove trailing user message so send_message re-appends once.
        if self.history and self.history[-1].get("role") == "user":
            self.history.pop()
        self.send_message()

    def open_plus_menu(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        popup = Popup(title="Dodaj", content=content, size_hint=(0.88, 0.42))

        def add_path_dialog(*_):
            popup.dismiss()
            field = TextInput(hint_text="Sciezka do pliku lub opis zalacznika", multiline=False)
            form = BoxLayout(orientation="vertical", padding=10, spacing=8)
            form.add_widget(field)
            actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
            ok = Button(text="Dodaj")
            cancel = Button(text="Anuluj")
            actions.add_widget(ok)
            actions.add_widget(cancel)
            form.add_widget(actions)
            editor = Popup(title="Zalacznik", content=form, size_hint=(0.9, 0.4))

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

        def note_photo(*_):
            popup.dismiss()
            self.pending_attachments.append(
                {"name": "zdjecie.jpg", "path": "", "kind": "image"}
            )
            self._refresh_attachment_bar()
            self.chat_screen.status_text = (
                "Zalacznik obrazu: lokalna etykieta. Backend /chat przyjmuje tekst; "
                "pelny upload wymaga endpointu plikow."
            )

        for label, handler in (
            ("Plik / dokument", add_path_dialog),
            ("Zdjecie (etykieta)", note_photo),
            ("Anuluj", lambda *_: popup.dismiss()),
        ):
            b = Button(text=label, size_hint_y=None, height=44)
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
                text="Zalaczniki: " + names,
                color=self.c_muted,
                font_size="10sp",
                halign="left",
                text_size=(None, None),
            )
        )

    def open_message_menu(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        popup = Popup(title="Wiadomosc", content=content, size_hint=(0.88, 0.4))
        for label, handler in (
            ("Kopiuj ostatnia odpowiedz", lambda *_: (popup.dismiss(), self.copy_last_assistant())),
            ("Ponow ostatnia odpowiedz", lambda *_: (popup.dismiss(), self.retry_last())),
            ("Anuluj", lambda *_: popup.dismiss()),
        ):
            b = Button(text=label, size_hint_y=None, height=44)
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
        ids.theme_select.text = self.settings.get("theme", "mint").upper()
        if self.settings.get("theme") == "phantom":
            ids.theme_select.text = "PHANTOM"
        length_map = {"short": "Krotka", "balanced": "Standardowa", "detailed": "Rozwinieta"}
        ids.response_length.text = length_map.get(
            self.settings.get("response_length", "balanced"), "Standardowa"
        )
        think_map = {"fast": "Szybki", "standard": "Standardowy", "deep": "Intensywny"}
        if "thinking_mode" in ids:
            ids.thinking_mode.text = think_map.get(
                self.settings.get("thinking_mode", "standard"), "Standardowy"
            )
        if "multi_brain" in ids:
            ids.multi_brain.text = (
                "Wlaczone" if self.settings.get("multi_brain") else "Wylaczone"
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
            self.popup("HTTPS", "Adres musi zaczynac sie od https://")
            return
        from nexus_ui.storage import is_valid_backend_url
        from nexus_ui.themes import label_to_key

        if not is_valid_backend_url(url):
            self.popup("Adres", "Nieprawidlowy adres HTTPS.")
            return
        think = {"Szybki": "fast", "Standardowy": "standard", "Intensywny": "deep"}.get(
            getattr(ids, "thinking_mode", None) and ids.thinking_mode.text, "standard"
        )
        if "thinking_mode" in ids:
            think = {"Szybki": "fast", "Standardowy": "standard", "Intensywny": "deep"}.get(
                ids.thinking_mode.text, "standard"
            )
        multi = False
        if "multi_brain" in ids:
            multi = ids.multi_brain.text == "Wlaczone"
        self.settings.update(
            {
                "assistant_name": ids.assistant_name.text.strip()[:32] or "NEXUS",
                "api_url": url,
                "custom_instructions": ids.custom_instructions.text.strip()[:2000],
                "preferred_model": self.model_display_to_id.get(ids.model_select.text, "auto"),
                "response_length": {
                    "Krotka": "short",
                    "Standardowa": "balanced",
                    "Rozwinieta": "detailed",
                }.get(ids.response_length.text, "balanced"),
                "thinking_mode": think,
                "multi_brain": multi,
                "theme": label_to_key(ids.theme_select.text),
            }
        )
        self.apply_theme(self.settings["theme"], persist=True)
        self._sync_chat_header()
        self.chat_screen.status_text = "Ustawienia zapisane"
        self.go_chat()
        self.refresh_available_models()

    def refresh_hub_status(self) -> None:
        lines = [
            "Wersja UI: 0.5.0",
            "Motyw: " + str(self.theme_name).upper(),
            "Model: " + str(self.settings.get("preferred_model", "auto")),
            "Thinking: " + str(self.settings.get("thinking_mode", "standard")),
            "Multi-Brain: " + ("on" if self.settings.get("multi_brain") else "off"),
            "Rozmowy: " + str(len(self.conversations.list_visible())),
            "Pamiec: " + str(len(self.memory)),
            "Backend: " + str(self.settings.get("api_url", ""))[:48],
        ]
        report = self.last_model_report or {}
        if report.get("models_used"):
            lines.append("Ostatnie modele: " + ", ".join(map(str, report["models_used"][:4])))
        if report.get("errors"):
            lines.append("Ostatnie bledy CORE: " + str(report["errors"])[:80])
        text = "\n".join(lines)
        self.hub_screen.status_text = text
        if "hub_body" in self.hub_screen.ids:
            self.hub_screen.ids.hub_body.text = text

    def open_memory_manager(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=10)
        rows = BoxLayout(orientation="vertical", spacing=7, size_hint_y=None)
        rows.bind(minimum_height=rows.setter("height"))
        scroll = ScrollView(do_scroll_x=False)
        scroll.add_widget(rows)
        content.add_widget(scroll)
        popup = Popup(title="PAMIEC NEXUSA", content=content, size_hint=(0.94, 0.82))

        def refresh():
            rows.clear_widgets()
            if not self.memory:
                rows.add_widget(
                    Label(
                        text="Pamiec pusta. Dodaj informacje do zapamietania.",
                        size_hint_y=None,
                        height=64,
                    )
                )
            for index, item in enumerate(list(self.memory)):
                line = BoxLayout(size_hint_y=None, height=60, spacing=5)
                label = Label(text=item, halign="left", valign="middle", size_hint_x=0.62)
                label.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None)))
                edit = Button(text="EDYTUJ", size_hint_x=0.2)
                delete = Button(text="USUN", size_hint_x=0.18)
                edit.bind(on_release=lambda _b, i=index: edit_memory(i))
                delete.bind(on_release=lambda _b, i=index: delete_memory(i))
                line.add_widget(label)
                line.add_widget(edit)
                line.add_widget(delete)
                rows.add_widget(line)

        def edit_memory(index=None):
            is_new = index is None
            field = TextInput(
                text="" if is_new else self.memory[index],
                hint_text="Co NEXUS ma zapamietac?",
                multiline=True,
            )
            form = BoxLayout(orientation="vertical", padding=10, spacing=8)
            form.add_widget(field)
            actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
            save = Button(text="ZAPISZ")
            cancel = Button(text="ANULUJ")
            actions.add_widget(save)
            actions.add_widget(cancel)
            form.add_widget(actions)
            editor = Popup(
                title="NOWA INFORMACJA" if is_new else "EDYTUJ",
                content=form,
                size_hint=(0.9, 0.55),
            )

            def save_item(*_):
                value = field.text.strip()[:500]
                if value:
                    if is_new:
                        if len(self.memory) >= 50:
                            self.popup("Limit", "Maksymalnie 50 pozycji pamieci.")
                            return
                        self.memory.append(value)
                    else:
                        self.memory[index] = value
                    self.persist()
                    refresh()
                editor.dismiss()

            save.bind(on_release=save_item)
            cancel.bind(on_release=editor.dismiss)
            editor.open()

        def delete_memory(index):
            del self.memory[index]
            self.persist()
            refresh()

        add = Button(text="DODAJ", size_hint_y=None, height=44)
        close = Button(text="ZAMKNIJ", size_hint_y=None, height=42)
        add.bind(on_release=lambda *_: edit_memory())
        close.bind(on_release=popup.dismiss)
        content.add_widget(add)
        content.add_widget(close)
        refresh()
        popup.open()

    def confirm_clear_history(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=12)
        content.add_widget(Label(text="Wyczyscic aktywna rozmowe?"))
        actions = BoxLayout(size_hint_y=None, height=44, spacing=8)
        popup = Popup(title="Potwierdz", content=content, size_hint=(0.85, 0.3))
        yes = Button(text="Usun")
        no = Button(text="Anuluj")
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
        Popup(title=title, content=Label(text=message), size_hint=(0.85, 0.3)).open()
