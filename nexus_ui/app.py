import threading

import requests
from kivy.clock import Clock
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.uix.scrollview import ScrollView
from kivy.uix.textinput import TextInput

from nexus_ui.app_base import NexusAppBase
from nexus_ui.storage import DEFAULT_SETTINGS


class NexusApp(NexusAppBase):
    def send_message(self) -> None:
        if self.request_in_progress:
            return
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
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
            send_btn.text = "WYSLij".upper().replace("WSLIJ", "WYSLIJ") if False else "WYSLIJ"

    def _request_reply(self, message, history_snapshot, memory_snapshot, settings_snapshot):
        base = str(settings_snapshot.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._show_error("Ustaw adres HTTPS serwera w menu."), 0
            )
            return
        payload = {
            "message": message,
            "history": history_snapshot,
            "memory": memory_snapshot,
            "assistant_name": settings_snapshot.get("assistant_name", "NEXUS"),
            "personality": settings_snapshot.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": settings_snapshot.get("custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": settings_snapshot.get("response_length", "balanced"),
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
        self.chat_screen.status_text = "Gotowy"
        self._unlock_send()
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.08)

    def _show_error(self, message: str) -> None:
        self.chat_screen.status_text = message
        self._unlock_send()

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
        content.add_widget(Label(text="Usunac lokalna historie rozmow?"))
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
        self.chat_screen.status_text = "Historia wyczyszczona"

    def popup(self, title: str, message: str) -> None:
        Popup(title=title, content=Label(text=message), size_hint=(0.85, 0.3)).open()
