"""Instant settings: theme tiles + autosave helpers for NEXUS UI."""

from __future__ import annotations

from urllib.parse import urlsplit

from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

from nexus_ui import __version__
from nexus_ui.storage import DEFAULT_SETTINGS, is_valid_backend_url
from nexus_ui.themes import THEME_ORDER, THEMES, normalize_theme

MEMORY_LIMIT = 50
PERSIST_DEBOUNCE_SECONDS = 0.5


def model_spinner_state(options, display_to_id, selected):
    """Return (values, text, display_to_id) for the model spinner.

    A saved model that is not in the fetched list is kept as an explicit
    "(niedostępny)" entry instead of being silently replaced by "auto", so a
    later unrelated autosave cannot overwrite the user's choice.
    """
    values = [item["label"] for item in options]
    mapping = dict(display_to_id)
    for item in options:
        mapping.setdefault(item["label"], item["id"])
    text = next((item["label"] for item in options if item["id"] == selected), None)
    if text is None:
        text = "{} (niedostępny)".format(selected)
        values.append(text)
        mapping[text] = selected
    return tuple(values), text, mapping


class SettingsActionsMixin:
    """Mixin methods mixed into NexusApp for instant theme/settings."""

    _settings_loading = False
    _persist_event = None
    _persist_pending = False

    # ---- theme tiles -------------------------------------------------
    def rebuild_theme_tiles(self) -> None:
        if not hasattr(self, "settings_screen"):
            return
        ids = self.settings_screen.ids
        if "theme_tiles" not in ids:
            return
        box = ids.theme_tiles
        box.clear_widgets()
        current = normalize_theme(self.settings.get("theme"))
        for key in THEME_ORDER:
            palette = THEMES[key]
            tile = Factory.ThemeSwatch(
                key=key,
                label=palette["label"],
                selected=(key == current),
                c_bg=list(palette["bg"]),
                c_accent=list(palette["accent"]),
                c_line=list(palette["accent_line"]),
            )
            from nexus_ui.gradients import shade, vertical_gradient

            tile.swatch_gradient = vertical_gradient(
                palette.get("grad_top", shade(palette["accent"], 1.15)),
                palette.get("grad_bottom", shade(palette["accent"], 0.6)),
            )
            tile.bind(on_release=lambda _t, k=key: self.select_theme_instant(k))
            box.add_widget(tile)
        self.settings_screen.theme_label = THEMES[current]["label"]

    def select_theme_instant(self, key: str) -> None:
        self.apply_theme(key, persist=True)
        self.rebuild_theme_tiles()
        if hasattr(self, "chat_screen"):
            self.chat_screen.status_text = "Motyw: " + THEMES[normalize_theme(key)]["label"]

    # ---- autosave ----------------------------------------------------
    def autosave_from_spinners(self, *_args) -> None:
        if not hasattr(self, "settings_screen") or self._settings_loading:
            return
        ids = self.settings_screen.ids
        if "model_select" not in ids:
            return
        self.settings["preferred_model"] = self.model_display_to_id.get(
            ids.model_select.text, self.settings.get("preferred_model", "auto")
        )
        self.settings["response_length"] = {
            "Krótka odpowiedź": "short",
            "Zwykła długość": "balanced",
            "Szczegółowa odpowiedź": "detailed",
        }.get(ids.response_length.text, "balanced")
        if "thinking_mode" in ids:
            self.settings["thinking_mode"] = {
                "Tryb szybki": "fast",
                "Tryb zwykły": "standard",
                "Tryb intensywny": "deep",
            }.get(ids.thinking_mode.text, "standard")
        if "multi_brain" in ids:
            self.settings["multi_brain"] = ids.multi_brain.text == "Włączone"
        self.persist()
        self._sync_chat_header()

    def autosave_profile_fields(self, *_args) -> None:
        if not hasattr(self, "settings_screen") or self._settings_loading:
            return
        ids = self.settings_screen.ids
        if "assistant_name" not in ids:
            return
        name = ids.assistant_name.text.strip()[:32] or "NEXUS"
        self.settings["assistant_name"] = name
        self._sync_chat_header()
        if "custom_instructions" in ids:
            self.settings["custom_instructions"] = ids.custom_instructions.text.strip()[:2000]
        # Typing fires this on every keystroke: write to disk once typing pauses.
        self._persist_pending = True
        if self._persist_event is not None:
            self._persist_event.cancel()
        self._persist_event = Clock.schedule_once(
            lambda _dt: self.flush_settings_save(), PERSIST_DEBOUNCE_SECONDS
        )

    def flush_settings_save(self) -> None:
        if self._persist_event is not None:
            self._persist_event.cancel()
            self._persist_event = None
        if self._persist_pending:
            self._persist_pending = False
            self.persist()

    # ---- connection --------------------------------------------------
    def on_api_url_changed(self, text: str) -> None:
        screen = getattr(self, "settings_screen", None)
        if screen is None:
            return
        url = str(text or "").strip().rstrip("/")
        saved = str(self.settings.get("api_url", "")).rstrip("/")
        screen.url_dirty = bool(url) and url != saved or (not url and bool(saved))
        if not url:
            screen.url_hint = "Podaj adres serwera zaczynający się od https://"
        elif not is_valid_backend_url(url):
            screen.url_hint = "Adres musi być poprawnym adresem HTTPS (bez loginu i parametrów)."
        elif url != saved:
            screen.url_hint = "Niezapisane zmiany. Naciśnij „Zapisz i sprawdź”."
        else:
            screen.url_hint = ""

    def reset_api_url(self) -> None:
        self.settings_screen.ids.api_url.text = DEFAULT_SETTINGS["api_url"]

    def save_connection_settings(self) -> None:
        """HTTPS URL still requires explicit confirm + probe."""
        ids = self.settings_screen.ids
        url = ids.api_url.text.strip().rstrip("/")

        if not is_valid_backend_url(url):
            self.popup("Adres", "Podaj poprawny adres HTTPS bez loginu i parametrów.")
            return
        self.settings["api_url"] = url
        self.persist()
        self.on_api_url_changed(url)
        self.settings_screen.conn_status = "Sprawdzanie połączenia…"
        self._refresh_settings_info()
        self.probe_backend(silent=False)
        self.chat_screen.status_text = "Zapisano adres HTTPS"
        self.refresh_available_models()

    # ---- info lines --------------------------------------------------
    def _refresh_settings_info(self) -> None:
        screen = getattr(self, "settings_screen", None)
        if screen is None:
            return
        screen.app_version = str(__version__)
        try:
            screen.server_host = urlsplit(str(self.settings.get("api_url", ""))).hostname or "—"
        except ValueError:
            screen.server_host = "—"
        store = getattr(self, "memory_store", None)
        count = store.count() if store is not None else len(self.memory)
        screen.memory_summary = "{} zapisanych".format(count) if count else "Brak"
        screen.theme_label = THEMES[normalize_theme(self.settings.get("theme"))]["label"]
        if "api_url" in screen.ids:
            self.on_api_url_changed(screen.ids.api_url.text)

    # ---- navigation / confirmations ----------------------------------
    def settings_back(self) -> None:
        """Leave settings; never lose typed text or an unsaved server address silently."""
        self.flush_settings_save()
        screen = self.settings_screen
        if screen.url_dirty:
            url = screen.ids.api_url.text.strip().rstrip("/")
            valid = is_valid_backend_url(url)
            content = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(14))
            msg = Label(
                text=(
                    "Adres serwera został zmieniony, ale nie zapisany."
                    if valid
                    else "Wpisany adres serwera jest niepoprawny i nie zostanie zapisany."
                ),
                color=self.c_text,
                font_size="14sp",
                halign="center",
                valign="middle",
            )
            msg.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None)))
            content.add_widget(msg)
            popup = Factory.NexusPopup(
                title="Niezapisane zmiany",
                content=content,
                size_hint=(0.92, None),
                height=dp(340 if valid else 270),
            )

            def discard(*_):
                screen.ids.api_url.text = str(self.settings.get("api_url", ""))
                popup.dismiss()
                self.go_chat()

            def save(*_):
                popup.dismiss()
                self.save_connection_settings()
                self.go_chat()

            if valid:
                save_btn = Factory.SettingsButton(text="Zapisz i wróć")
                save_btn.primary = True  # KV-declared property: set after init
                save_btn.bind(on_release=save)
                content.add_widget(save_btn)
            discard_btn = Factory.SettingsButton(text="Odrzuć zmiany i wróć")
            discard_btn.bind(on_release=discard)
            content.add_widget(discard_btn)
            stay_btn = Factory.SettingsButton(text="Zostań w ustawieniach")
            stay_btn.bind(on_release=popup.dismiss)
            content.add_widget(stay_btn)
            popup.open()
            return
        self.go_chat()

    def _confirm_destructive(self, title, message, confirm_text, on_confirm) -> None:
        content = BoxLayout(orientation="vertical", padding=dp(16), spacing=dp(16))
        label = Label(
            text=message, color=self.c_text, font_size="14sp", halign="center", valign="middle"
        )
        label.bind(size=lambda w, s: setattr(w, "text_size", (s[0], None)))
        content.add_widget(label)
        actions = BoxLayout(size_hint_y=None, height=dp(46), spacing=dp(10))
        popup = Factory.NexusPopup(
            title=title,
            content=content,
            size_hint=(0.9, None),
            height=dp(230),
            auto_dismiss=True,
        )
        popup.title_color = (0.95, 0.27, 0.32, 1)
        popup.separator_color = (0.95, 0.27, 0.32, 0.8)
        cancel = Factory.SettingsButton(text="Anuluj")
        confirm = Factory.DangerButton(text=confirm_text)
        cancel.bind(on_release=popup.dismiss)
        confirm.bind(on_release=lambda *_: (popup.dismiss(), on_confirm()))
        actions.add_widget(cancel)
        actions.add_widget(confirm)
        content.add_widget(actions)
        popup.open()

    def confirm_clear_memory(self) -> None:
        store = getattr(self, "memory_store", None)
        count = store.count() if store is not None else len(self.memory)
        if not count:
            self.popup("Pamięć", "Pamięć jest już pusta.")
            return
        self._confirm_destructive(
            "Wyczyścić pamięć?",
            "Zostanie usuniętych {} zapisanych informacji. Tej operacji nie można cofnąć.".format(count),
            "Usuń pamięć",
            self._clear_memory,
        )

    def _clear_memory(self) -> None:
        store = getattr(self, "memory_store", None)
        if store is not None:
            store.clear_all()
        self.memory = []
        self.persist()
        self._refresh_settings_info()
        self.chat_screen.status_text = "Pamięć wyczyszczona"

    # ---- picker bottom sheet -----------------------------------------
    def open_choice_picker(self, spinner) -> None:
        """Bottom-sheet style list for a RowSpinner (model / length / mode)."""
        from kivy.uix.scrollview import ScrollView

        values = [str(v) for v in spinner.values]
        content = BoxLayout(orientation="vertical", spacing=dp(6))
        scroll = ScrollView(do_scroll_x=False, bar_width=dp(2))
        options = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(2))
        options.bind(minimum_height=options.setter("height"))
        scroll.add_widget(options)
        content.add_widget(scroll)
        rows = len(values)
        popup = Factory.NexusPopup(
            title=spinner.picker_title or "Wybierz",
            content=content,
            size_hint=(1, None),
            height=min(dp(84 + 54 * max(rows, 1)), dp(520)),
            pos_hint={"x": 0, "y": 0},
        )

        def choose(value):
            popup.dismiss()
            spinner.text = value

        for index, value in enumerate(values):
            option = Factory.PickerOption(
                value=value,
                caption=spinner._caption(value) if hasattr(spinner, "_caption") else value,
                selected=(value == spinner.text),
            )
            option.bind(on_release=lambda _o, v=value: choose(v))
            options.add_widget(option)
        popup.open()
