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
from kivy.factory import Factory

import time

from nexus_ui import __version__
from nexus_ui.attachments import pick_files
from nexus_ui.chat_stream import (
    StreamCancelled,
    StreamError,
    build_chat_payload,
    consume_chat_stream,
)
from nexus_ui.client_commands import try_client_command
from nexus_ui.local_brain import try_local_answer
from nexus_ui.notes_store import NotesStore
from nexus_ui.file_payload import build_chat_attachments
from nexus_ui.reply_quality import is_usable_reply, normalize_reply
from nexus_ui.memory import (
    MEMORY_LIMIT,
    explicit_remember_fact,
    extract_memory_candidates,
    looks_sensitive,
    memory_query,
    recall_prior_context,
    remember_facts,
)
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
        from nexus_ui.sheets import open_menu

        def on_picked(items):
            # Only keep items that have a path/uri from the system picker.
            from nexus_ui.file_payload import MAX_ATTACHMENTS

            added = []
            skipped = 0
            for item in items:
                path = str(item.get("path") or item.get("uri") or "").strip()
                name = str(item.get("name") or "").strip()
                if not path or not name:
                    continue
                if len(self.pending_attachments) >= MAX_ATTACHMENTS:
                    skipped += 1
                    continue
                self.pending_attachments.append(item)
                added.append(name)
            self._refresh_attachment_bar()
            if added and skipped:
                self.chat_screen.status_text = (
                    "Dodano {} (max {}). Resztę pominięto.".format(
                        ", ".join(added[:3]), MAX_ATTACHMENTS
                    )
                )
            elif added:
                self.chat_screen.status_text = "Dodano: " + ", ".join(added[:3])
            elif skipped:
                self.popup(
                    "Załączniki",
                    "Maksymalnie {} pliki naraz. Usuń któryś z paska, żeby dodać kolejny.".format(
                        MAX_ATTACHMENTS
                    ),
                )
            else:
                self.chat_screen.status_text = "Nie dodano pliku — brak dostępu do danych."

        def pick_image(*_):
            if pick_files(on_picked, images_only=True) == "failed":
                self.popup("Pliki", "Nie można otworzyć wyboru zdjęć na tym urządzeniu.")

        def pick_any(*_):
            if pick_files(on_picked, images_only=False) == "failed":
                self.popup("Pliki", "Nie można otworzyć wyboru plików na tym urządzeniu.")

        open_menu(
            self,
            (
                ("image", "Zdjęcie z urządzenia", pick_image, False),
                ("note", "Dokument lub plik", pick_any, False),
            ),
        )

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
                text=("Foto: " if item.get("kind") == "image" else "Plik: ")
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

    # ---------- Sending: local commands -> Local Instant Brain -> stream ----------

    def _notes(self):
        store = getattr(self, "notes_store", None)
        if store is None:
            store = NotesStore(Path(self.user_data_dir) / "notes_todos.json")
            self.notes_store = store
        return store

    def _local_turn(self, message: str, answer: str, status: str) -> None:
        """Answer on the phone (0 quota): notes, to-do, alarm/timer, clock, math, pins."""
        field = self.chat_screen.ids.message_input
        field.text = ""
        self.history.append({"role": "user", "content": message[:4000]})
        self.add_bubble(message, "user")
        self.history.append({"role": "assistant", "content": answer})
        self.add_bubble(answer, "assistant")
        self.persist()
        self.chat_screen.status_text = status
        print("NEXUS_LOCAL_REPLY_COMPLETE", flush=True)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.05)

    def _try_local(self, message: str) -> bool:
        lower = message.lower().strip()
        remembered = explicit_remember_fact(message)
        if remembered or lower.startswith("pinezka ") or lower.startswith("zapamiętaj: "):
            fact = remembered
            already = fact and any(str(item).casefold() == fact.casefold() for item in self.memory)
            if fact and looks_sensitive(fact):
                answer = "Tego nie zapisuję: wygląda na hasło, token albo inny sekret."
            elif fact and (already or len(self.memory) < MEMORY_LIMIT):
                remember_facts(self.memory, [fact])
                answer = "Zapamiętane (zostaje na telefonie):\n- " + fact
            elif fact:
                answer = (
                    "Pamięć jest pełna ({} pozycji). Usuń coś w Ustawieniach > Pamięć.".format(
                        MEMORY_LIMIT
                    )
                )
            else:
                answer = "Użycie: pinezka <fakt>"
            self._local_turn(message, answer, "Zapisano w pamięci")
            return True
        try:
            client = try_client_command(message, self._notes())
        except Exception as exc:  # never crash the UI on a local command
            client = {"answer": "Nie udało się wykonać polecenia lokalnie: {}".format(type(exc).__name__)}
        if client is not None and str(client.get("answer") or "").strip():
            self._local_turn(message, str(client["answer"]).strip(), "Lokalnie na telefonie")
            return True
        try:
            local = try_local_answer(
                message,
                assistant_name=self.settings.get("assistant_name", "NEXUS"),
                app_version=__version__,
            )
        except Exception:
            local = None
        if local is not None and str(local.get("answer") or "").strip():
            self._local_turn(message, str(local["answer"]).strip(), "Local Instant Brain")
            return True
        return False

    def send_or_stop(self) -> None:
        """Composer button: arrow sends, square stops the running answer."""
        if self.request_in_progress:
            self.cancel_generation()
        else:
            self.send_message()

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
        if len(message) > 4000:
            self.popup("Za długa wiadomość", "Limit to 4000 znaków.")
            return
        print("NEXUS_MESSAGE_DISPATCHED", flush=True)
        if not api_attachments and self._try_local(message):
            return
        if not message:
            message = "Przeanalizuj załączony plik." if api_attachments else ""
        if not message:
            return

        self._set_generating(True)
        field.text = ""
        # Compose one string for UI + API so clean_history can drop the duplicate
        # and the model at least sees attachment filenames (backend has no file field).
        display = self._compose_outgoing(message) if not api_attachments else message
        if api_attachments:
            display = message + "\n[" + ", ".join(a["name"] for a in api_attachments) + "]"
        outgoing = display[:4000]
        self.pending_attachments = []
        self._refresh_attachment_bar()

        self.history.append({"role": "user", "content": outgoing})
        self.add_bubble(outgoing[:2000] + ("…" if len(outgoing) > 2000 else ""), "user")
        remember_facts(self.memory, extract_memory_candidates(outgoing))
        self.persist()
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory)
        conversations = getattr(self, "conversations", None)
        recall_snapshot = recall_prior_context(
            getattr(conversations, "items", None) or [],
            active_id=getattr(conversations, "active_id", None),
            history=list(self.history),
            query=memory_query(outgoing, self.history),
        )
        self._cancel_event = threading.Event()
        self._stream_response = None
        self._stream_entry = None
        self._stream_text = ""
        self._request_token = getattr(self, "_request_token", 0) + 1
        threading.Thread(
            target=self._request_reply,
            args=(
                outgoing,
                history_snapshot,
                memory_snapshot,
                settings_snapshot,
                api_attachments,
                self._cancel_event,
                self._request_token,
                recall_snapshot,
            ),
            daemon=True,
        ).start()

    # ---------- Generating state / Stop ----------

    def _set_generating(self, active: bool) -> None:
        self.request_in_progress = bool(active)
        screen = self.chat_screen
        if hasattr(screen, "generating"):
            screen.generating = bool(active)
        send_btn = screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = False

    def _unlock_send(self) -> None:
        self._set_generating(False)

    def cancel_generation(self) -> None:
        if not self.request_in_progress:
            return
        event = getattr(self, "_cancel_event", None)
        if event is not None:
            event.set()
        response = getattr(self, "_stream_response", None)
        if response is not None:
            try:
                response.close()
            except Exception:
                pass
        partial = (getattr(self, "_stream_text", "") or "").strip()
        entry = getattr(self, "_stream_entry", None)
        if partial:
            # Keep what already arrived, marked as stopped — not a full answer.
            self.history.append({"role": "assistant", "content": partial})
            if entry is not None:
                entry.content = partial
                entry.streaming = False
                entry.history_index = len(self.history) - 1
            self.persist()
        elif entry is not None:
            try:
                self.chat_screen.ids.messages.remove_widget(entry)
            except Exception:
                pass
        self._stream_entry = None
        self._stream_text = ""
        self._set_generating(False)
        self.chat_screen.status_text = "Zatrzymano"

    # ---------- Streaming entry ----------

    def _is_current(self, token) -> bool:
        return token == getattr(self, "_request_token", None) and self.request_in_progress

    def _begin_stream_entry(self, token=None) -> None:
        if token is not None and not self._is_current(token):
            return
        if getattr(self, "_stream_entry", None) is not None:
            return
        self._stream_text = ""
        entry = self.add_bubble("", "assistant")
        if entry is not None:
            entry.streaming = True
        self._stream_entry = entry
        self.chat_screen.ids.scroll.scroll_y = 0

    def _append_stream_delta(self, chunk: str, token=None) -> None:
        if not chunk or (token is not None and not self._is_current(token)):
            return
        if getattr(self, "_stream_entry", None) is None:
            self._begin_stream_entry()
        self._stream_text = (getattr(self, "_stream_text", "") or "") + chunk
        entry = self._stream_entry
        if entry is not None:
            entry.content = self._stream_text
        self.chat_screen.ids.scroll.scroll_y = 0

    def _set_status_if_current(self, text: str, token) -> None:
        if self._is_current(token):
            self.chat_screen.status_text = text

    def _request_reply(
        self,
        message,
        history_snapshot,
        memory_snapshot,
        settings_snapshot,
        api_attachments=None,
        cancel_event=None,
        token=None,
        conversation_context="",
    ):
        cancel_event = cancel_event or threading.Event()
        base = str(settings_snapshot.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._show_error("Ustaw adres HTTPS serwera w Ustawieniach.", token), 0
            )
            return
        payload = build_chat_payload(
            message[:4000],
            history_snapshot,
            memory_snapshot,
            settings_snapshot,
            api_attachments,
            conversation_context,
        )
        try:
            data = self._request_stream(base, payload, cancel_event, token)
            if cancel_event.is_set():
                return
            if data is None:
                # /chat/stream unavailable -> classic /chat.
                Clock.schedule_once(
                    lambda _dt: self._set_status_if_current("Odpowiedź (bez streamu)...", token), 0
                )
                data = self._request_blocking(base, payload, memory_snapshot)
            if cancel_event.is_set():
                return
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
            Clock.schedule_once(lambda _dt: self._show_reply(answer, report, token), 0)
        except StreamCancelled:
            return
        except requests.exceptions.SSLError:
            self._fail("Błąd SSL HTTPS. Sprawdź certyfikat serwera.", cancel_event, token)
        except requests.exceptions.ConnectionError:
            self._fail("Brak połączenia z backendem.", cancel_event, token)
        except requests.exceptions.Timeout:
            self._fail("Serwer nie odpowiedział na czas. Spróbuj ponownie.", cancel_event, token)
        except (requests.RequestException, ValueError, StreamError) as exc:
            self._fail("Błąd: " + str(exc)[:180], cancel_event, token)
        except Exception as exc:  # closing the socket on Stop may raise odd errors
            self._fail("Błąd: " + type(exc).__name__, cancel_event, token)

    def _fail(self, message, cancel_event, token) -> None:
        if cancel_event is not None and cancel_event.is_set():
            return
        Clock.schedule_once(lambda _dt, m=message: self._show_error(m, token), 0)

    def _request_blocking(self, base, payload, memory_snapshot=None):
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
        if not isinstance(data, dict):
            raise ValueError("Nieprawidłowa odpowiedź serwera.")
        return data

    def _request_stream(self, base, payload, cancel_event, token):
        """SSE /chat/stream. Returns the final payload, or None to fall back to /chat."""
        try:
            response = requests.post(
                base + "/chat/stream",
                json=payload,
                headers={"Accept": "text/event-stream"},
                timeout=120,
                stream=True,
                allow_redirects=False,
            )
        except (requests.exceptions.SSLError, requests.exceptions.ConnectionError):
            raise
        except requests.RequestException:
            return None
        if response.status_code in (404, 405):
            response.close()
            return None
        if response.status_code >= 400:
            detail = ""
            try:
                detail = str(response.json().get("detail") or "")[:200]
            except ValueError:
                detail = (response.text or "")[:200]
            finally:
                response.close()
            raise requests.HTTPError(
                "HTTP {} {}".format(response.status_code, detail).strip(), response=response
            )
        self._stream_response = response
        if cancel_event.is_set():
            response.close()
            raise StreamCancelled()

        def on_status(text, obj):
            if obj.get("phase") == "winner":
                models = obj.get("models_used") or []
                if isinstance(models, list) and models:
                    text = "Model: " + ", ".join(str(m) for m in models[:3])
            if text:
                Clock.schedule_once(lambda _dt, t=text: self._set_status_if_current(t, token), 0)

        def on_delta(chunk):
            Clock.schedule_once(lambda _dt, c=chunk: self._append_stream_delta(c, token), 0)

        try:
            # Small chunks so deltas paint as they arrive.
            lines = response.iter_lines(decode_unicode=True, chunk_size=1)
            return consume_chat_stream(
                lines, on_status=on_status, on_delta=on_delta, cancel_event=cancel_event
            )
        except StreamError:
            raise
        except StreamCancelled:
            raise
        except Exception:
            if cancel_event.is_set():
                raise StreamCancelled()
            raise
        finally:
            self._stream_response = None
            try:
                response.close()
            except Exception:
                pass

    def _show_reply(self, answer, report=None, token=None) -> None:
        if token is not None and not self._is_current(token):
            return  # Stop won the race: do not add a second answer.
        self.last_model_report = report or self.last_model_report
        self.history.append({"role": "assistant", "content": answer})
        self.persist()
        entry = getattr(self, "_stream_entry", None)
        if entry is not None:
            entry.content = answer
            entry.streaming = False
            entry.history_index = len(self.history) - 1
        else:
            self.add_bubble(answer, "assistant")
        self._stream_entry = None
        self._stream_text = ""
        used = ", ".join(str(x) for x in (self.last_model_report.get("models_used") or [])[:3])
        self.chat_screen.status_text = ("Model: " + used) if used else "Gotowy"
        self._set_generating(False)
        print("NEXUS_REMOTE_REPLY_COMPLETE chars={} test_token={}".format(
            len(answer), "NEXUS_EMULATOR_REPLY_OK" in answer
        ), flush=True)
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.08)

    def _show_error(self, message: str, token=None) -> None:
        if token is not None and not self._is_current(token):
            return
        entry = getattr(self, "_stream_entry", None)
        partial = (getattr(self, "_stream_text", "") or "").strip()
        if entry is not None and not partial:
            try:
                self.chat_screen.ids.messages.remove_widget(entry)
            except Exception:
                pass
        elif entry is not None:
            entry.streaming = False
        self._stream_entry = None
        self._stream_text = ""
        lower = str(message).lower()
        if "429" in lower or "limit" in lower:
            message = message + " Napisz „limity” albo poczekaj ~60 s."
        self.chat_screen.status_text = message
        self._set_generating(False)

    def share_text(self, text: str) -> None:
        from kivy.core.clipboard import Clipboard

        from nexus_ui.android_intents import share_text

        body = str(text or "").strip()
        if not body:
            return
        result = share_text(body, title="NEXUS")
        if result.platform == "desktop":
            Clipboard.copy(body)
            self.chat_screen.status_text = "Skopiowano (udostępnianie działa na telefonie)"
        else:
            self.chat_screen.status_text = result.message
