"""Instant settings: theme tiles + autosave helpers for NEXUS UI."""

from __future__ import annotations

from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.factory import Factory
from kivy.uix.widget import Widget

from nexus_ui.themes import THEME_ORDER, THEMES, normalize_theme


class SettingsActionsMixin:
    """Mixin methods mixed into NexusApp for instant theme/settings."""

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
            selected = key == current
            line = BoxLayout(size_hint_y=None, height=dp(52),
                             spacing=dp(8), padding=(dp(4), 0))
            swatch = Widget(size_hint_x=None, width=dp(36))
            accent = list(palette["accent"])
            bg = list(palette["bg"])

            def _paint(widget, *_a, a=accent, b=bg):
                from kivy.graphics import Color, RoundedRectangle
                widget.canvas.before.clear()
                with widget.canvas.before:
                    Color(rgba=b)
                    RoundedRectangle(pos=widget.pos, size=widget.size, radius=[dp(8)])
                    Color(rgba=a)
                    RoundedRectangle(pos=(widget.x + dp(6), widget.y + dp(6)),
                                     size=(widget.width - dp(12), widget.height - dp(12)),
                                     radius=[dp(6)])

            swatch.bind(pos=_paint, size=_paint)
            btn = Factory.NexusButton(text=palette["label"], accent=selected)
            btn.bind(on_release=lambda _b, k=key: self.select_theme_instant(k))
            line.add_widget(swatch)
            line.add_widget(btn)
            box.add_widget(line)

    def select_theme_instant(self, key: str) -> None:
        self.apply_theme(key, persist=True)
        self.rebuild_theme_tiles()
        if hasattr(self, "chat_screen"):
            self.chat_screen.status_text = (
                "Motyw: " + THEMES[normalize_theme(key)]["label"])

    def autosave_from_spinners(self, *_args) -> None:
        if not hasattr(self, "settings_screen"):
            return
        ids = self.settings_screen.ids
        if "model_select" not in ids:
            return
        self.settings["preferred_model"] = self.model_display_to_id.get(
            ids.model_select.text, "auto")
        self.settings["response_length"] = {
            "Krotka odpowiedz": "short",
            "Zwykla dlugosc": "balanced",
            "Szczegolowa odpowiedz": "detailed",
        }.get(ids.response_length.text, "balanced")
        if "thinking_mode" in ids:
            self.settings["thinking_mode"] = {
                "Tryb szybki": "fast",
                "Tryb zwykly": "standard",
                "Tryb intensywny": "deep",
            }.get(ids.thinking_mode.text, "standard")
        if "multi_brain" in ids:
            self.settings["multi_brain"] = ids.multi_brain.text == "Wlaczone"
        self.persist()
        self._sync_chat_header()

    def autosave_profile_fields(self, *_args) -> None:
        if not hasattr(self, "settings_screen"):
            return
        ids = self.settings_screen.ids
        if "assistant_name" not in ids:
            return
        name = ids.assistant_name.text.strip()[:32] or "NEXUS"
        self.settings["assistant_name"] = name
        if "custom_instructions" in ids:
            self.settings["custom_instructions"] = (
                ids.custom_instructions.text.strip()[:2000])
        self.persist()

    def save_connection_settings(self) -> None:
        """HTTPS URL still requires explicit confirm + probe."""
        ids = self.settings_screen.ids
        url = ids.api_url.text.strip().rstrip("/")
        from nexus_ui.storage import is_valid_backend_url

        if not is_valid_backend_url(url):
            self.popup("Adres", "Podaj poprawny adres HTTPS bez loginu i parametrow.")
            return
        client_token = (ids.client_token.text.strip() if "client_token" in ids
                        else str(self.settings.get("client_token") or ""))
        if len(client_token) < 32:
            self.popup("Token klienta",
                       "Wprowadz token o dlugosci co najmniej 32 znakow. "
                       "Ten sam token musi byc ustawiony w Render jako NEXUS_CLIENT_TOKEN.")
            return
        previous_url = self.settings.get("api_url")
        previous_token = self.settings.get("client_token", "")
        self.settings["api_url"] = url
        self.settings["client_token"] = client_token
        try:
            self.persist()
        except Exception:
            self.settings["api_url"] = previous_url
            self.settings["client_token"] = previous_token
            self.popup("Bezpieczne przechowywanie",
                       "Android Keystore jest niedostepny. Token nie zostal zapisany. "
                       "Nie zapisuje go w zwyklym pliku ustawien.")
            return
        self.probe_backend(silent=False)
        self.chat_screen.status_text = "Zapisano adres HTTPS i token klienta"
        self.refresh_available_models()
