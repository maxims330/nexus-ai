"""Runtime patches applied at launch to keep the app fully usable."""

from __future__ import annotations

import threading
import logging
import re
from pathlib import Path

import requests
from nexus_ui.ghost_session import prepare_chat_payload, handle_invalid_session_retry
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.factory import Factory

from nexus_ui.attachments import pick_files
from nexus_ui.file_payload import build_chat_attachments
from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.storage import DEFAULT_SETTINGS, save_json


class RuntimeFixesMixin:
    """Overrides that fix crash paths and complete attachment send flow."""

    def _collect_local_crash_diagnostics(self, limit: int = 18000) -> str:
        """Read bounded local crash logs for an explicitly requested repair."""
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
                    r"(?i)(authorization\\s*[:=]\\s*bearer\\s+)\\S+",
                    r"\\1[REDACTED]", content,
                )
                content = re.sub(
                    r"(?i)((?:api[_-]?key|token|password|secret)\\s*[:=]\\s*)[^\\s,;]+",
                    r"\\1[REDACTED]", content,
                )
                content = re.sub(
                    r"(?i)\\b(?:sk-[a-zA-Z0-9_-]{8,}|or-v1-[a-zA-Z0-9_-]{8,}|gsk_[a-zA-Z0-9_-]{8,}|xai-[a-zA-Z0-9_-]{8,})\\b",
                    "[REDACTED]", content,
                )
                chunks.append("=== {} ===\\n{}".format(label, content))
                remaining -= len(content)
            except (OSError, ValueError):
                logging.getLogger("NEXUS.runtime").exception(
                    "Could not read local diagnostic source: %s", label
                )
        return "\\n\\n".join(chunks)[-limit:]


    def _fill_settings_screen(self) -> None:
        ids = self.settings_screen.ids
        if "assistant_name" not in ids:
            return
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        if "api_url" in ids:
            ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        if "custom_instructions" in ids:
            ids.custom_instructions.text = self.settings.get("custom_instructions", "")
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
        popup = Factory.NexusPopup(
            title="Dodaj załącznik", content=content,
            size_hint=(0.9, None), height=dp(250)
        )

        def on_picked(items):
            # Only keep items that have a path/uri from the system picker.
            added = []
            for item in items:
                path = str(item.get("path") or item.get("uri") or "").strip()
                name = str(item.get("name") or "").strip()
                if not path or not name:
                    continue
                self.pending_attachments.append(item)
                added.append(name)
            self._refresh_attachment_bar()
            if added:
                self.chat_screen.status_text = "Dodano: " + ", ".join(added[:3])
            else:
                self.chat_screen.status_text = "Nie dodano pliku — brak dostępu do danych."

        def pick_image(*_):
            popup.dismiss()
            if pick_files(on_picked, images_only=True) == "failed":
                self.popup("Pliki", "Nie można otworzyć wyboru zdjęć na tym urządzeniu.")

        def pick_any(*_):
            popup.dismiss()
            if pick_files(on_picked, images_only=False) == "failed":
                self.popup("Pliki", "Nie można otworzyć wyboru plików na tym urządzeniu.")

        for label, handler, accent in (
            ("＋  Zdjęcie z urządzenia", pick_image, True),
            ("▤  Dokument lub plik", pick_any, False),
            ("Anuluj", lambda *_: popup.dismiss(), False),
        ):
            b = Factory.NexusButton(
                text=label, size_hint_y=None, height=dp(52), accent=accent
            )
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
            chip = BoxLayout(
                size_hint_x=None, width=dp(174), spacing=dp(5),
                padding=(dp(7), dp(3))
            )
            lab = Label(
                text=("▧ " if item.get("kind") == "image" else "▤ ")
                     + str(item.get("name") or "plik")[:18],
                color=self.c_text,
                font_size="10sp",
                size_hint_x=0.82,
                halign="left",
                valign="middle",
                text_size=(dp(130), None),
            )
            rm = Factory.NexusButton(
                text="×", size_hint_x=None, width=dp(30), height=dp(30)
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
        """Text shown/sent for the user turn. Binary attachments travel via API field."""
        text = (message or "").strip()
        pending = getattr(self, "pending_attachments", None) or []
        if not pending:
            return text
        names = [str(item.get("name") or "plik") for item in pending[:3]]
        note = "[Załączniki: " + ", ".join(names) + "]"
        if text:
            return text + "\n" + note
        return note

    def send_message(self) -> None:
        if self.request_in_progress:
            return
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        pending = list(getattr(self, "pending_attachments", []) or [])
        api_attachments, load_errors = build_chat_attachments(pending)
        if load_errors:
            self.popup(
                "Załączniki",
                "Nie udało się odczytać: " + "; ".join(load_errors[:3])
                + ". Załączniki pozostały na liście. Usuń niedostępny plik lub wybierz go ponownie.",
            )
            return
        if not message and not api_attachments:
            return
        if not message:
            message = "Przeanalizuj załączony plik." if api_attachments else ""
        if not message:
            return

        self.request_in_progress = True
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = True
            send_btn.text = "…"

        field.text = ""
        self.pending_attachments = []
        self._refresh_attachment_bar()

        display = self._compose_outgoing(message) if not api_attachments else message
        if api_attachments:
            display = message + "\n[" + ", ".join(a["name"] for a in api_attachments) + "]"
        self.history.append({"role": "user", "content": display[:4000]})
        self.add_bubble(display[:2000] + ("…" if len(display) > 2000 else ""), "user")
        self.persist()
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        threading.Thread(
            target=self._request_reply,
            args=(
                message[:4000],
                history_snapshot,
                memory_snapshot,
                settings_snapshot,
                api_attachments,
            ),
            daemon=True,
        ).start()

    def _request_reply(
        self, message, history_snapshot, memory_snapshot, settings_snapshot, api_attachments=None
    ):
        self.last_operation = "chat_request"
        logging.getLogger("NEXUS.runtime").info("Starting chat request")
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
            "attachments": api_attachments or [],
        }
        # Attach Ghost Hand session token only for repair-related messages
        def _save(s):
            if hasattr(self, "settings_path"):
                save_json(self.settings_path, s)
        ghost_payload, ghost_err = prepare_chat_payload(base, message, self.settings, _save)
        if ghost_err:
            Clock.schedule_once(lambda _dt: self._show_error(ghost_err), 0)
            self.request_in_progress = False
            return
        payload.update(ghost_payload)

        lower_message = (message or "").lower()
        repair_intent = any(term in lower_message for term in (
            "napraw", "mam błąd", "mam blad", "nie działa", "nie dziala",
            "crash", "wywala", "bug", "error", "raport diagnostyczny",
            "traceback", "logi",
        ))
        if repair_intent:
            diagnostics = self._collect_local_crash_diagnostics()
            if diagnostics:
                payload["diagnostics"] = diagnostics
                logging.getLogger("NEXUS.runtime").info(
                    "Attached local crash diagnostics to explicit repair request"
                )

        try:
            response, retry_err = handle_invalid_session_retry(
                base, payload, self.settings, _save, requests.post
            )
            if retry_err:
                Clock.schedule_once(lambda _dt: self._show_error(retry_err), 0)
                self.request_in_progress = False
                return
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
            notes = data.get("attachment_notes") or []
            if notes:
                answer = answer + "\n\n(" + "; ".join(str(n) for n in notes[:3]) + ")"
            report = {
                "models_used": data.get("models_used", []),
                "model_answers": data.get("model_answers", []),
                "synthesis_model": data.get("synthesis_model"),
                "errors": data.get("errors", []),
            }
            logging.getLogger("NEXUS.runtime").info("Backend reply received; scheduling UI finalization")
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
