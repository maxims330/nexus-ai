"""Runtime patches applied at launch to keep the app fully usable."""

from __future__ import annotations

import threading
import uuid

import requests
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.button import Button
from kivy.uix.label import Label
from kivy.uix.popup import Popup
from kivy.factory import Factory

from nexus_ui.attachments import pick_files
from nexus_ui.file_payload import build_chat_attachments
from nexus_ui.ghost_hand_client import (
    format_ghost_hand_status,
    ghost_hand_reply_text,
    should_route_to_ghost_hand,
)
from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.storage import DEFAULT_SETTINGS


class RuntimeFixesMixin:
    """Overrides that fix crash paths and complete attachment send flow."""

    def _fill_settings_screen(self) -> None:
        ids = self.settings_screen.ids
        if "assistant_name" not in ids:
            return
        # Setting widget values fires their on_text autosave callbacks; while
        # loading they must not write half-filled state back to settings.
        self._settings_loading = True
        try:
            ids.assistant_name.text = str(self.settings.get("assistant_name", "NEXUS"))
            if "api_url" in ids:
                ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
            if "custom_instructions" in ids:
                ids.custom_instructions.text = self.settings.get("custom_instructions", "")
            if "theme_select" in ids:  # legacy layouts with a theme spinner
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
                from nexus_ui.settings_actions import model_spinner_state

                values, text, mapping = model_spinner_state(
                    self.model_options,
                    self.model_display_to_id,
                    self.settings.get("preferred_model", "auto"),
                )
                self.model_display_to_id = mapping
                ids.model_select.values = values
                ids.model_select.text = text
        finally:
            self._settings_loading = False
        self._refresh_settings_info()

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
            send_btn.text = "..."

        field.text = ""
        self.pending_attachments = []
        self._refresh_attachment_bar()

        display = self._compose_outgoing(message) if not api_attachments else message
        if api_attachments:
            display = message + "\n[" + ", ".join(a["name"] for a in api_attachments) + "]"
        self.history.append({"role": "user", "content": display[:4000]})
        self.add_bubble(display[:2000] + ("…" if len(display) > 2000 else ""), "user")
        self.persist()
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        if hasattr(self, "memory_store"):
            threading.Thread(
                target=self._capture_memory_background,
                args=(message,),
                daemon=True,
            ).start()
        caps = getattr(self, "_capabilities", None) or {}
        if should_route_to_ghost_hand(message, caps) and not api_attachments:
            self.chat_screen.status_text = "Ghost Hand…"
            self._dispatch_ghost_hand(
                message[:2000],
                history_snapshot,
                memory_snapshot,
                settings_snapshot,
            )
            return
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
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

    def _dispatch_ghost_hand(
        self, message, history_snapshot, memory_snapshot, settings_snapshot
    ) -> None:
        """POST /ghost-hand; on 503 fall back to normal /chat for the same turn."""
        base = str(settings_snapshot.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._show_error("Ustaw adres HTTPS serwera w Ustawieniach."),
                0,
            )
            return
        session_id = getattr(self, "_ghost_session_id", None)
        if not session_id:
            session_id = uuid.uuid4().hex[:16]
            self._ghost_session_id = session_id

        def _worker():
            try:
                headers = {}
                api_key = str(settings_snapshot.get("api_key") or "").strip()
                if api_key:
                    headers["Authorization"] = "Bearer " + api_key
                response = requests.post(
                    base + "/ghost-hand",
                    json={
                        "message": message[:2000],
                        "session_id": session_id,
                        "logs": None,
                    },
                    headers=headers or None,
                    timeout=120,
                    allow_redirects=False,
                )
                if response.status_code == 503:
                    Clock.schedule_once(
                        lambda _dt: self._ghost_hand_fallback_to_chat(
                            message,
                            history_snapshot,
                            memory_snapshot,
                            settings_snapshot,
                        ),
                        0,
                    )
                    return
                if response.status_code >= 400:
                    detail = "błąd HTTP {}".format(response.status_code)
                    try:
                        body = response.json()
                        if isinstance(body, dict) and body.get("detail"):
                            detail = str(body.get("detail"))[:200]
                    except ValueError:
                        detail = (response.text or detail)[:200]
                    Clock.schedule_once(
                        lambda _dt, d=detail: self._show_error("Ghost Hand: " + d),
                        0,
                    )
                    return
                data = response.json() if response.content else {}
                if isinstance(data, dict) and data.get("status") == "ignored":
                    # Not a repair command after all — continue with models.
                    Clock.schedule_once(
                        lambda _dt: self._ghost_hand_fallback_to_chat(
                            message,
                            history_snapshot,
                            memory_snapshot,
                            settings_snapshot,
                        ),
                        0,
                    )
                    return
                answer = normalize_reply(ghost_hand_reply_text(data if isinstance(data, dict) else {}))
                if not is_usable_reply(answer):
                    raise ValueError("Pusta odpowiedź Ghost Hand.")
                report = {
                    "models_used": ["ghost-hand"],
                    "model_answers": [],
                    "synthesis_model": "ghost-hand",
                    "errors": [],
                    "ghost_hand": True,
                    "status": (data or {}).get("status") if isinstance(data, dict) else None,
                    "plan_id": (data or {}).get("plan_id") if isinstance(data, dict) else None,
                }
                Clock.schedule_once(lambda _dt: self._show_reply(answer, report), 0)
            except requests.exceptions.SSLError:
                Clock.schedule_once(
                    lambda _dt: self._show_error("Błąd SSL HTTPS. Sprawdź certyfikat serwera."),
                    0,
                )
            except requests.exceptions.ConnectionError:
                Clock.schedule_once(
                    lambda _dt: self._show_error("Brak połączenia z backendem."),
                    0,
                )
            except requests.exceptions.Timeout:
                Clock.schedule_once(
                    lambda _dt: self._show_error("Timeout Ghost Hand."),
                    0,
                )
            except (requests.RequestException, ValueError) as exc:
                Clock.schedule_once(
                    lambda _dt, e=str(exc)[:180]: self._show_error("Ghost Hand: " + e),
                    0,
                )

        threading.Thread(target=_worker, daemon=True).start()

    def _ghost_hand_fallback_to_chat(
        self, message, history_snapshot, memory_snapshot, settings_snapshot
    ) -> None:
        """Ghost Hand unavailable — continue the same turn with normal models."""
        self.chat_screen.status_text = "Ghost Hand wyłączony · pytam modele…"
        threading.Thread(
            target=self._request_reply,
            args=(
                message[:4000],
                history_snapshot,
                memory_snapshot,
                settings_snapshot,
                [],
            ),
            daemon=True,
        ).start()

    def _request_reply(
        self, message, history_snapshot, memory_snapshot, settings_snapshot, api_attachments=None
    ):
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
        # Local memory and transcript retrieval run on this worker, not the UI thread.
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
            "message": message[:4000],
            "history": history_snapshot,
            "memory": memory_snapshot,
            "conversation_context": conversation_context,
            "assistant_name": settings_snapshot.get("assistant_name", "NEXUS"),
            "personality": settings_snapshot.get("personality", DEFAULT_SETTINGS["personality"]),
            "custom_instructions": settings_snapshot.get("custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": length,
            "attachments": api_attachments or [],
        }
        try:
            response = requests.post(base + "/chat", json=payload, timeout=120)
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
