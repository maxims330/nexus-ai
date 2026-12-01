"""Runtime patches applied at launch to keep the app fully usable."""

from __future__ import annotations

import threading
from pathlib import Path

import requests
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup

from nexus_ui.attachments import format_attachment_note, pick_files, read_text_preview
from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.storage import DEFAULT_SETTINGS


class RuntimeFixesMixin:
    """Overrides that fix crash paths and complete attachment send flow."""

    def _fill_settings_screen(self) -> None:
        ids = self.settings_screen.ids
        if "assistant_name" not in ids:
            return
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        if "api_url" in ids:
            ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        if "custom_instructions" in ids:
            ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        # theme_select may be absent when theme tiles are used — never crash
        if "theme_select" in ids:
            key = self.settings.get("theme", "mint")
            ids.theme_select.text = "NEXUS RED" if key == "mint" else str(key).upper()
        length_map = {
            "short": "Krótka odpowiedź",
            "balanced": "Zwykła długość",
            "detailed": "Szczegółowa odpowiedź",
        }
        if "response_length" in ids:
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
        if "model_select" in ids:
            ids.model_select.values = tuple(item["label"] for item in self.model_options)
            selected = self.settings.get("preferred_model", "auto")
            ids.model_select.text = next(
                (item["label"] for item in self.model_options if item["id"] == selected),
                self.model_options[0]["label"],
            )

    def open_plus_menu(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        popup = Popup(title="Dodaj załącznik", content=content, size_hint=(0.9, 0.5))

        def on_picked(items):
            for item in items:
                self.pending_attachments.append(item)
            self._refresh_attachment_bar()
            self.chat_screen.status_text = "Dodano: " + ", ".join(
                i.get("name", "plik") for i in items[:3]
            )

        def pick_image(*_):
            popup.dismiss()
            if pick_files(on_picked, images_only=True) == "failed":
                self.popup("Pliki", "Nie można otworzyć wyboru zdjęć na tym urządzeniu.")

        def pick_any(*_):
            popup.dismiss()
            if pick_files(on_picked, images_only=False) == "failed":
                self.popup("Pliki", "Nie można otworzyć wyboru plików na tym urządzeniu.")

        for label, handler in (
            ("Zdjęcie", pick_image),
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
        if not getattr(self, "pending_attachments", None):
            bar.height = 0
            return
        bar.height = dp(36)
        for index, item in enumerate(list(self.pending_attachments[:6])):
            chip = BoxLayout(size_hint_x=None, width=dp(150), spacing=dp(4))
            lab = Label(
                text=str(item.get("name") or "plik")[:18],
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

    def _compose_outgoing(self, message: str) -> str:
        if not self.pending_attachments:
            return message
        note = format_attachment_note(self.pending_attachments)
        previews = []
        for item in self.pending_attachments[:3]:
            path = str(item.get("path") or "")
            if path.startswith("content:"):
                previews.append(
                    "(Plik systemowy: {} — treść binarna wymaga modelu vision / upload.)".format(
                        item.get("name", "plik")
                    )
                )
                continue
            if item.get("kind") in ("document", "file") and path:
                text = read_text_preview(path, limit=3000)
                if text:
                    previews.append(
                        "--- {} ---\n{}".format(item.get("name", "plik"), text)
                    )
            elif item.get("kind") == "image" and path:
                previews.append(
                    "(Obraz: {} — dołączony lokalnie; opisz proszę, co sprawdzić na zdjęciu.)".format(
                        item.get("name", "zdjęcie")
                    )
                )
        parts = [p for p in (message, note, "\n\n".join(previews)) if p]
        return "\n".join(parts).strip()

    def send_message(self) -> None:
        if self.request_in_progress:
            return
        field = self.chat_screen.ids.message_input
        raw = field.text.strip()
        message = self._compose_outgoing(raw)
        if not message:
            return
        if len(message) > 12000:
            message = message[:12000]
        self.request_in_progress = True
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = True
            send_btn.text = "..."
        field.text = ""
        self.pending_attachments = []
        self._refresh_attachment_bar()
        self.history.append({"role": "user", "content": message})
        self.add_bubble(message[:2000] + ("…" if len(message) > 2000 else ""), "user")
        self.persist()
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        threading.Thread(
            target=self._request_reply,
            args=(message, history_snapshot, memory_snapshot, settings_snapshot),
            daemon=True,
        ).start()

    def _request_reply(self, message, history_snapshot, memory_snapshot, settings_snapshot):
        base = str(settings_snapshot.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._show_error("Ustaw adres HTTPS serwera w Ustawieniach."), 0
            )
            return
        thinking = str(settings_snapshot.get("thinking_mode") or "standard")
        length = settings_snapshot.get("response_length", "balanced")
        if thinking == "fast":
            length = "short"
        elif thinking == "deep":
            length = "detailed"
        payload = {
            "message": message[:4000],
            "history": history_snapshot,
            "memory": memory_snapshot,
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
                raise ValueError("Niepełna odpowiedź modelu — spróbuj ponownie.")
            report = {
                "models_used": data.get("models_used", []),
                "model_answers": data.get("model_answers", []),
                "synthesis_model": data.get("synthesis_model"),
                "errors": data.get("errors", []),
            }
            Clock.schedule_once(lambda _dt: self._show_reply(answer, report), 0)
        except requests.exceptions.SSLError:
            Clock.schedule_once(
                lambda _dt: self._show_error("Błąd SSL HTTPS. Sprawdź certyfikat serwera."), 0
            )
        except requests.exceptions.ConnectionError:
            Clock.schedule_once(
                lambda _dt: self._show_error("Brak połączenia z backendem."), 0
            )
        except requests.exceptions.Timeout:
            Clock.schedule_once(
                lambda _dt: self._show_error("Timeout serwera."), 0
            )
        except (requests.RequestException, ValueError) as exc:
            Clock.schedule_once(
                lambda _dt, e=str(exc)[:180]: self._show_error("Błąd: " + e), 0
            )
