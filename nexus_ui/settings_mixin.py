"""Drawer, models, backend probe mixin."""

import requests
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from nexus_ui.storage import DEFAULT_SETTINGS, is_valid_backend_url
from nexus_ui.themes import THEMES, label_to_key, normalize_theme, theme_labels


class SettingsMixin:
    def open_settings_drawer(self) -> None:
        self._fill_drawer_fields()
        self.drawer_open = True
        self.scrim.opacity = 1
        self.drawer.width = min(dp(320), max(dp(260), Window.width * 0.88))
        Animation(x=0, duration=0.2, t="out_cubic").start(self.drawer)

    def close_settings_drawer(self) -> None:
        self.drawer_open = False
        self.scrim.opacity = 0
        Animation(x=-self.drawer.width, duration=0.18, t="in_cubic").start(self.drawer)

    def _fill_drawer_fields(self) -> None:
        ids = self.drawer.ids
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.theme_select.values = theme_labels()
        ids.theme_select.text = THEMES[normalize_theme(self.settings.get("theme"))]["label"]
        ids.model_select.values = tuple(item["label"] for item in self.model_options)
        selected = self.settings.get("preferred_model", "auto")
        ids.model_select.text = next(
            (item["label"] for item in self.model_options if item["id"] == selected),
            self.model_options[0]["label"],
        )
        length_map = {"short": "Krotka", "balanced": "Standardowa", "detailed": "Rozwinieta"}
        ids.response_length.text = length_map.get(
            self.settings.get("response_length", "balanced"), "Standardowa"
        )

    def save_settings_from_drawer(self) -> None:
        ids = self.drawer.ids
        name = ids.assistant_name.text.strip()[:32] or "NEXUS"
        url = ids.api_url.text.strip().rstrip("/")
        if not is_valid_backend_url(url):
            self.popup(
                "Nieprawidlowy adres",
                "Podaj poprawny adres HTTPS bez loginu, hasla i parametrow URL.",
            )
            return
        theme_key = label_to_key(ids.theme_select.text)
        self.settings.update(
            {
                "assistant_name": name,
                "personality": ids.personality.text,
                "custom_instructions": ids.custom_instructions.text.strip()[:2000],
                "api_url": url,
                "preferred_model": self.model_display_to_id.get(ids.model_select.text, "auto"),
                "response_length": {
                    "Krotka": "short",
                    "Standardowa": "balanced",
                    "Rozwinieta": "detailed",
                }.get(ids.response_length.text, "balanced"),
                "theme": theme_key,
            }
        )
        self.apply_theme(theme_key, persist=True)
        self.close_settings_drawer()
        self.chat_screen.status_text = "Ustawienia zapisane"
        self.refresh_available_models()

    def probe_backend(self, silent: bool = False) -> None:
        import threading

        threading.Thread(target=self._probe_backend_worker, args=(silent,), daemon=True).start()

    def _probe_backend_worker(self, silent: bool) -> None:
        base = str(self.settings.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._set_connection_hint("Brak adresu HTTPS w ustawieniach."), 0
            )
            return
        try:
            response = requests.get(base + "/health", timeout=15)
            if response.status_code == 200:
                try:
                    payload = response.json()
                except ValueError:
                    payload = {}
                ready = payload.get("core_ready")
                msg = "Serwer HTTPS odpowiada (HTTP 200)."
                if ready is False:
                    msg = "Serwer dziala, ale CORE nie ma skonfigurowanych modeli."
                elif ready is True:
                    msg = "Serwer HTTPS i NEXUS CORE gotowe."
                Clock.schedule_once(lambda _dt, m=msg: self._set_connection_hint(m), 0)
                if not silent:
                    Clock.schedule_once(
                        lambda _dt, m=msg: setattr(self.chat_screen, "status_text", m), 0
                    )
            else:
                msg = "Serwer zwrocil HTTP {}.".format(response.status_code)
                Clock.schedule_once(lambda _dt, m=msg: self._set_connection_hint(m), 0)
        except requests.exceptions.SSLError:
            Clock.schedule_once(
                lambda _dt: self._set_connection_hint(
                    "Blad certyfikatu SSL. Weryfikacja nie zostala wylaczona."
                ),
                0,
            )
        except requests.exceptions.ConnectionError:
            Clock.schedule_once(
                lambda _dt: self._set_connection_hint(
                    "Brak polaczenia z serwerem. Sprawdz internet i adres HTTPS."
                ),
                0,
            )
        except requests.exceptions.Timeout:
            Clock.schedule_once(
                lambda _dt: self._set_connection_hint("Timeout polaczenia z serwerem HTTPS."),
                0,
            )
        except requests.RequestException as exc:
            Clock.schedule_once(
                lambda _dt, e=str(exc)[:120]: self._set_connection_hint("Blad sieci: " + e),
                0,
            )

    def _set_connection_hint(self, message: str) -> None:
        if "connection_hint" in self.drawer.ids:
            self.drawer.ids.connection_hint.text = message

    def refresh_available_models(self) -> None:
        import threading

        threading.Thread(target=self._load_models, daemon=True).start()

    def _load_models(self) -> None:
        base = str(self.settings.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(lambda _dt: self._set_models_hint("Brak adresu serwera."), 0)
            return
        try:
            response = requests.get(base + "/models", timeout=15)
            if response.status_code == 404:
                Clock.schedule_once(
                    lambda _dt: self._set_models_hint(
                        "Endpoint /models niedostepny. Uzyj trybu automatycznego."
                    ),
                    0,
                )
                return
            response.raise_for_status()
            payload = response.json()
            discovered = payload.get("models", [])
            options = [{"id": "auto", "label": "Automatyczny (zalecany)"}]
            for item in discovered:
                if not isinstance(item, dict):
                    continue
                model_id = str(item.get("id") or "").strip()
                model_name = str(item.get("model") or item.get("name") or model_id).strip()
                provider = str(item.get("provider") or "").strip()
                if model_id:
                    label = "{} · {}".format(model_name, provider) if provider else model_name
                    options.append({"id": model_id, "label": label})
            Clock.schedule_once(lambda _dt: self._apply_model_options(options), 0)
        except requests.RequestException:
            Clock.schedule_once(
                lambda _dt: self._set_models_hint(
                    "Nie pobrano listy modeli. Sprawdz HTTPS i backend."
                ),
                0,
            )

    def _apply_model_options(self, options) -> None:
        self.model_options = options
        self.model_display_to_id = {item["label"]: item["id"] for item in options}
        if "model_select" in self.drawer.ids:
            spinner = self.drawer.ids.model_select
            spinner.values = tuple(item["label"] for item in options)
            selected = self.settings.get("preferred_model", "auto")
            spinner.text = next(
                (item["label"] for item in options if item["id"] == selected),
                options[0]["label"],
            )
        count = max(0, len(options) - 1)
        self._set_models_hint(
            "Dostepne modele: {}".format(count) if count else "Tryb automatyczny (brak listy)."
        )

    def _set_models_hint(self, message: str) -> None:
        if "models_hint" in self.drawer.ids:
            self.drawer.ids.models_hint.text = message
