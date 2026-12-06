"""Models, backend probe, and settings navigation mixin."""

import requests
from kivy.animation import Animation
from kivy.clock import Clock
from kivy.core.window import Window
from kivy.metrics import dp

from nexus_ui.storage import DEFAULT_SETTINGS, is_valid_backend_url
from nexus_ui.themes import THEMES, label_to_key, normalize_theme, theme_labels


class SettingsMixin:
    def open_settings_drawer(self) -> None:
        # Prefer full-screen settings in 0.5.0; keep drawer API for older callbacks.
        if hasattr(self, "go_settings"):
            self.go_settings()
            return
        self.drawer_open = True
        self.scrim.opacity = 1
        self.drawer.width = min(dp(320), max(dp(260), Window.width * 0.88))
        Animation(x=0, duration=0.2, t="out_cubic").start(self.drawer)

    def close_settings_drawer(self) -> None:
        self.drawer_open = False
        self.scrim.opacity = 0
        Animation(x=-self.drawer.width, duration=0.18, t="in_cubic").start(self.drawer)

    def _fill_drawer_fields(self) -> None:
        return

    def save_settings_from_drawer(self) -> None:
        if hasattr(self, "save_settings_screen"):
            self.save_settings_screen()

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
                auth_configured = payload.get("client_auth_configured")
                msg = "Serwer HTTPS odpowiada (HTTP 200)."
                if auth_configured is False:
                    msg = "Serwer działa, ale NEXUS_CLIENT_TOKEN nie jest skonfigurowany w Render."
                elif ready is False:
                    msg = "Serwer działa, ale CORE nie ma skonfigurowanych modeli."
                elif ready is True:
                    msg = "Serwer HTTPS i NEXUS CORE gotowe. Token klienta wymagany do API."
                Clock.schedule_once(lambda _dt, m=msg: self._set_connection_hint(m), 0)
                if not silent and hasattr(self, "chat_screen"):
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
        if hasattr(self, "chat_screen"):
            self.chat_screen.status_text = message

    def refresh_available_models(self) -> None:
        import threading

        threading.Thread(target=self._load_models, daemon=True).start()

    def _load_models(self) -> None:
        base = str(self.settings.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(lambda _dt: self._set_models_hint("Brak adresu serwera."), 0)
            return
        try:
            token = str(self.settings.get("client_token") or "").strip()
            headers = {"X-NEXUS-Client-Token": token} if token else {}
            response = requests.get(base + "/models", headers=headers, timeout=15)
            if response.status_code == 404:
                Clock.schedule_once(
                    lambda _dt: self._set_models_hint(
                        "Endpoint /models niedostępny. Użyj trybu automatycznego."
                    ),
                    0,
                )
                return
            if response.status_code == 401:
                Clock.schedule_once(
                    lambda _dt: self._set_models_hint("Brak lub nieprawidłowy token klienta. Sprawdź Ustawienia i Render."),
                    0,
                )
                return
            if response.status_code == 503:
                Clock.schedule_once(
                    lambda _dt: self._set_models_hint("Backend nie ma skonfigurowanego NEXUS_CLIENT_TOKEN w Render."),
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
        for screen in (getattr(self, "settings_screen", None), getattr(self, "drawer", None)):
            if screen is None:
                continue
            if "model_select" in getattr(screen, "ids", {}):
                spinner = screen.ids.model_select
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
        if hasattr(self, "chat_screen"):
            self.chat_screen.status_text = message
