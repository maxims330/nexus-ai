"""Runtime patches applied at launch to keep the app fully usable."""

from __future__ import annotations

import threading
import logging
import re
from pathlib import Path

import requests
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.factory import Factory

from nexus_ui.attachments import pick_files
from nexus_ui.file_payload import build_chat_attachments
from nexus_ui.ghost_session import prepare_chat_payload, handle_invalid_session_retry
from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.storage import DEFAULT_SETTINGS, save_json
from nexus_ui.themes import THEMES, normalize_theme


class RuntimeFixesMixin:
    """Overrides that fix crash paths and complete attachment send flow."""

    def _collect_local_crash_diagnostics(self, limit: int = 18000) -> str:
        candidates = []
        runtime_path = getattr(self, "runtime_log_path", None)
        if runtime_path:
            candidates.append(("runtime", Path(runtime_path)))
        data_dir = Path(getattr(self, "user_data_dir", "."))
        candidates.extend((
            ("python-crash", data_dir / "nexus-crash.log"),
            ("native-crash", data_dir / "nexus-native-crash.log"),
        ))
        chunks = []
        remaining = max(0, min(int(limit), 18000))
        for label, path in candidates:
            try:
                if not path.is_file() or remaining <= 0:
                    continue
                with path.open("r", encoding="utf-8", errors="replace") as handle:
                    tail_size = min(remaining, 7000)
                    handle.seek(max(0, path.stat().st_size - tail_size))
                    content = handle.read()[-tail_size:]
                if not content.strip():
                    continue
                content = re.sub(
                    r"(?i)(authorization\s*[:=]\s*bearer\s+)\S+",
                    r"\1[REDACTED]", content)
                content = re.sub(
                    r"(?i)((?:api[_-]?key|token|password|secret)\s*[:=]\s*)[^\s,;]+",
                    r"\1[REDACTED]", content)
                content = re.sub(
                    r"(?i)\b(?:sk-[a-zA-Z0-9_-]{8,}|or-v1-[a-zA-Z0-9_-]{8,}"
                    r"|gsk_[a-zA-Z0-9_-]{8,}|xai-[a-zA-Z0-9_-]{8,})\b",
                    "[REDACTED]", content)
                chunks.append("=== {} ===\n{}".format(label, content))
                remaining -= len(content)
            except (OSError, ValueError):
                logging.getLogger("NEXUS.runtime").exception(
                    "Could not read local diagnostic source: %s", label)
        return "\n\n".join(chunks)[-limit:]

    def _fill_settings_screen(self) -> None:
        ids = self.settings_screen.ids
        if "assistant_name" not in ids:
            return
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        if "api_url" in ids:
            ids.api_url.text = self.settings.get("api_url",
                                                 DEFAULT_SETTINGS["api_url"])
        if "client_token" in ids:
            ids.client_token.text = self.settings.get("client_token", "")
        if "custom_instructions" in ids:
            ids.custom_instructions.text = self.settings.get(
                "custom_instructions", "")
        if "theme_select" in ids:
            key = self.settings.get("theme", "mint")
            ids.theme_select.text = THEMES[normalize_theme(key)]["label"]
        length_map = {
            "short": "Krotka odpowiedz",
            "balanced": "Zwykla dlugosc",
            "detailed": "Szczegolowa odpowiedz",
        }
        if "response_length" in ids:
            ids.response_length.text = length_map.get(
                self.settings.get("response_length", "balanced"),
                "Zwykla dlugosc")
        think_map = {
            "fast": "Tryb szybki",
            "standard": "Tryb zwykly",
            "deep": "Tryb intensywny",
        }
        if "thinking_mode" in ids:
            ids.thinking_mode.text = think_map.get(
                self.settings.get("thinking_mode", "standard"), "Tryb zwykly")
        # Only one independent zero-cost provider is currently verified.
        self.settings["multi_brain"] = False
        if "multi_brain" in ids:
            ids.multi_brain.text = "Wylaczone"
        if "model_select" in ids:
            ids.model_select.values = tuple(
                item["label"] for item in self.model_options)
            selected = self.settings.get("preferred_model", "auto")
            ids.model_select.text = next(
                (item["label"] for item in self.model_options
                 if item["id"] == selected),
                self.model_options[0]["label"])

    def open_plus_menu(self) -> None:
        content = BoxLayout(orientation="vertical", padding=12, spacing=8)
        popup = Factory.NexusPopup(
            title="Dodaj zalacznik", content=content,
            size_hint=(0.9, None), height=dp(250))

        def on_picked(items):
            added = []
            slots = max(0, 3 - len(self.pending_attachments))
            for item in items[:slots]:
                path = str(item.get("path") or item.get("uri") or "").strip()
                name = str(item.get("name") or "").strip()
                if not path or not name:
                    continue
                self.pending_attachments.append(item)
                added.append(name)
            self._refresh_attachment_bar()
            if len(items) > slots:
                self.chat_screen.status_text = (
                    "Limit to 3 zalaczniki. Nadmiarowe pliki pominieto.")
            elif added:
                self.chat_screen.status_text = "Dodano: " + ", ".join(added[:3])
            else:
                self.chat_screen.status_text = (
                    "Nie dodano pliku - brak dostepu do danych.")

        def pick_image(*_):
            popup.dismiss()
            if pick_files(on_picked, images_only=True) == "failed":
                self.popup("Pliki",
                           "Nie mozna otworzyc wyboru zdjec na tym urzadzeniu.")

        def pick_any(*_):
            popup.dismiss()
            if pick_files(on_picked, images_only=False) == "failed":
                self.popup("Pliki",
                           "Nie mozna otworzyc wyboru plikow na tym urzadzeniu.")

        for label, handler, accent in (
            ("Zdjęcie z urządzenia", pick_image, True),
            ("Dokument lub plik", pick_any, False),
            ("Anuluj", lambda *_: popup.dismiss(), False),
        ):
            b = Factory.NexusButton(text=label, size_hint_y=None,
                                    height=dp(52), accent=accent)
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
        bar.height = dp(42)
        for index, item in enumerate(list(self.pending_attachments[:6])):
            chip = BoxLayout(size_hint_x=None, width=dp(174),
                             spacing=dp(5), padding=(dp(7), dp(3)))
            lab = Label(
                text=("IMG " if item.get("kind") == "image" else "DOC ")
                     + str(item.get("name") or "plik")[:18],
                color=self.c_text, font_size="10sp",
                size_hint_x=0.82, halign="left", valign="middle",
                text_size=(dp(130), None))
            rm = Factory.NexusButton(text="x", size_hint_x=None,
                                     width=dp(30), height=dp(30))
            rm.bind(on_release=lambda _b, i=index: self._remove_attachment(i))
            chip.add_widget(lab)
            chip.add_widget(rm)
            bar.add_widget(chip)

    def _remove_attachment(self, index: int) -> None:
        if 0 <= index < len(self.pending_attachments):
            del self.pending_attachments[index]
        self._refresh_attachment_bar()

    def _compose_outgoing(self, message: str) -> str:
        text = (message or "").strip()
        pending = getattr(self, "pending_attachments", None) or []
        if not pending:
            return text
        names = [str(item.get("name") or "plik") for item in pending[:3]]
        note = "[Zalaczniki: " + ", ".join(names) + "]"
        if text:
            return text + "\n" + note
        return note

    def send_message(self) -> None:
        """Prepare attachments off the UI thread, then start the network request."""
        if self.request_in_progress:
            return
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        pending = list(getattr(self, "pending_attachments", []) or [])
        if len(message) > 4000:
            self.popup("Za dluga wiadomosc",
                       "Limit to 4000 znakow. Skroc wiadomosc przed wyslaniem.")
            return
        if len(pending) > 3:
            self.popup("Za duzo zalacznikow",
                       "Jedna wiadomosc moze zawierac maksymalnie 3 pliki.")
            return
        if not message and not pending:
            return

        self.request_in_progress = True
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = True
        self.chat_screen.status_text = "Przygotowuje zalaczniki..."
        threading.Thread(
            target=self._prepare_outgoing_worker,
            args=(message, pending),
            daemon=True,
            name="NEXUS-attachment-prepare",
        ).start()

    def _prepare_outgoing_worker(self, message: str, pending: list) -> None:
        try:
            api_attachments, load_errors = build_chat_attachments(pending)
            Clock.schedule_once(
                lambda _dt: self._finish_outgoing_preparation(
                    message, pending, api_attachments, load_errors), 0)
        except Exception as exc:
            logging.getLogger("NEXUS.runtime").exception(
                "Attachment preparation failed")
            Clock.schedule_once(
                lambda _dt, error=type(exc).__name__: self._show_error(
                    "Nie udalo sie przygotowac zalacznikow (" + error + ")."), 0)

    def _finish_outgoing_preparation(self, message, pending,
                                     api_attachments, load_errors) -> None:
        try:
            self._finish_outgoing_preparation_impl(
                message, pending, api_attachments, load_errors)
        except Exception as exc:
            logging.getLogger("NEXUS.runtime").exception(
                "Could not finalize outgoing message")
            self._unlock_send()
            self.chat_screen.status_text = (
                "Nie udalo sie przygotowac wiadomosci ("
                + type(exc).__name__ + ").")

    def _finish_outgoing_preparation_impl(self, message, pending,
                                          api_attachments, load_errors) -> None:
        if load_errors:
            self.popup(
                "Zalaczniki",
                "Nie udalo sie odczytac: " + "; ".join(load_errors[:3])
                + ". Pliki pozostaly na liscie.")
            self._unlock_send()
            return
        if not message and not api_attachments:
            self._unlock_send()
            return
        outgoing = message or "Przeanalizuj zalaczony plik."
        field = self.chat_screen.ids.message_input
        if field.text.strip() == message:
            field.text = ""

        remaining = list(self.pending_attachments)
        for item in pending:
            try:
                remaining.remove(item)
            except ValueError:
                pass
        self.pending_attachments = remaining
        self._refresh_attachment_bar()

        display = outgoing
        if api_attachments:
            display += "\n[" + ", ".join(a["name"] for a in api_attachments) + "]"
        self.history.append({"role": "user", "content": display[:4000]})
        self.add_bubble(display[:2000] + ("..." if len(display) > 2000 else ""),
                        "user")
        self.persist()
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedz..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        threading.Thread(
            target=self._request_reply,
            args=(outgoing[:4000], history_snapshot, memory_snapshot,
                  settings_snapshot, api_attachments),
            daemon=True,
            name="NEXUS-chat-request",
        ).start()

    def _request_reply(self, message, history_snapshot, memory_snapshot,
                       settings_snapshot, api_attachments=None):
        try:
            self._request_reply_impl(message, history_snapshot,
                                     memory_snapshot, settings_snapshot,
                                     api_attachments)
        except Exception as exc:
            logging.getLogger("NEXUS.runtime").exception(
                "Unhandled chat worker failure")
            Clock.schedule_once(
                lambda _dt, error=type(exc).__name__: self._show_error(
                    "Wystapil nieoczekiwany blad NEXUS (" + error + ")."), 0)

    def _request_reply_impl(self, message, history_snapshot, memory_snapshot,
                            settings_snapshot, api_attachments=None):
        self.last_operation = "chat_request"
        logging.getLogger("NEXUS.runtime").info("Starting chat request")
        base = str(settings_snapshot.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Ustaw adres HTTPS serwera w Ustawieniach."), 0)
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
            "personality": settings_snapshot.get(
                "personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": settings_snapshot.get(
                "custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": length,
            "multi_brain": False,
        }
        if api_attachments:
            payload["attachments"] = api_attachments
        prepared, error = prepare_chat_payload(
            base, message, settings_snapshot, self._save_settings_sync)
        if error:
            Clock.schedule_once(lambda _dt, m=error: self._show_error(m), 0)
            return
        if prepared.get("session_id"):
            payload["session_id"] = prepared["session_id"]
        if need_diagnostics(payload):
            payload["diagnostics"] = self._collect_local_crash_diagnostics()

        try:
            response, error = handle_invalid_session_retry(
                base, payload, settings_snapshot, self._save_settings_sync,
                requests.post)
            if error:
                raise ValueError(error)
            if response.status_code >= 400:
                detail = ""
                try:
                    detail = str(response.json().get("detail") or "")[:200]
                except ValueError:
                    detail = (response.text or "")[:200]
                raise requests.HTTPError(
                    "HTTP {} {}".format(response.status_code, detail).strip(),
                    response=response)
            data = response.json()
            answer = normalize_reply(str(data.get("reply", "")))
            if not is_usable_reply(answer):
                raise ValueError(
                    "Otrzymano niepelna odpowiedz modelu. Sprobuj ponownie.")
            report = {
                "models_used": data.get("models_used", []),
                "model_answers": data.get("model_answers", []),
                "synthesis_model": data.get("synthesis_model"),
                "errors": data.get("errors", []),
            }
            Clock.schedule_once(
                lambda _dt: self._show_reply(answer, report), 0)
        except requests.exceptions.SSLError:
            logging.getLogger("NEXUS.runtime").exception("SSL failure")
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Blad SSL przy polaczeniu HTTPS. Sprawdz certyfikat serwera."), 0)
        except requests.exceptions.ConnectionError:
            logging.getLogger("NEXUS.runtime").exception("Connection failure")
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Brak polaczenia z backendem. Sprawdz internet i adres HTTPS."), 0)
        except requests.exceptions.Timeout:
            logging.getLogger("NEXUS.runtime").exception("Request timeout")
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Serwer nie odpowiedzial na czas (timeout)."), 0)
        except (requests.RequestException, ValueError) as exc:
            logging.getLogger("NEXUS.runtime").exception("Request failed")
            Clock.schedule_once(
                lambda _dt, e=str(exc)[:180]: self._show_error(
                    "Blad odpowiedzi: " + e), 0)

    def _save_settings_sync(self, settings) -> None:
        try:
            save_json(self.settings_path, settings)
        except Exception:
            logging.getLogger("NEXUS.runtime").exception(
                "Could not persist settings")

    def _save_ghost_session_token(self, token: str) -> None:
        if token and len(token) >= 32:
            self.settings["ghost_session_token"] = token
            self.persist()

    def _show_reply(self, answer, report=None) -> None:
        try:
            if isinstance(report, dict):
                self.last_model_report = report
            self.history.append({"role": "assistant", "content": answer})
            try:
                self.persist()
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Reply received but persistence failed")
            try:
                self.add_bubble(answer, "assistant")
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Reply received but bubble rendering failed")
            try:
                used = ", ".join(
                    str(x) for x in
                    (self.last_model_report.get("models_used") or [])[:3])
                self.chat_screen.status_text = (
                    ("Model: " + used) if used else "Gotowy")
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Reply received but status update failed")
        except Exception:
            logging.getLogger("NEXUS.runtime").exception(
                "Unexpected failure while finalizing reply")
        finally:
            try:
                self._unlock_send()
            except Exception:
                logging.getLogger("NEXUS.runtime").exception(
                    "Could not unlock send button")


def need_diagnostics(payload: dict) -> bool:
    message = str(payload.get("message") or "").lower()
    return any(term in message for term in (
        "napraw", "mam blad", "nie dziala", "crash", "wywala",
        "bug", "error", "raport diagnostyczny"))
