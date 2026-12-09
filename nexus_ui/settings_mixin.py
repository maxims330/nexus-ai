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
        # Kept for older callbacks: settings are a full screen reached from the drawer.
        if hasattr(self, "go_settings"):
            self.go_settings()
            return
        self.open_drawer()

    # ---- left navigation drawer --------------------------------------
    def _drawer_width(self) -> float:
        return max(dp(240), Window.width * 0.8)

    def _on_window_width(self, *_args) -> None:
        width = self._drawer_width()
        self.drawer.width = width
        if not self.drawer_open:
            self.drawer.x = -width

    def open_drawer(self) -> None:
        if self.drawer_open:
            return
        self.refresh_drawer_list()
        self.drawer_open = True
        self.drawer.width = self._drawer_width()
        self._refresh_drawer_glass()
        Animation.cancel_all(self.drawer)
        Animation.cancel_all(self.scrim)
        Animation(opacity=1, duration=0.2).start(self.scrim)
        Animation(x=0, duration=0.22, t="out_cubic").start(self.drawer)

    def _refresh_drawer_glass(self) -> None:
        """Snapshot + blur the screen behind the drawer once (static glass)."""
        drawer = self.drawer
        try:
            from nexus_ui.glass import make_glass_texture
            from nexus_ui.gradients import diagonal_sheen

            glass = make_glass_texture(self.sm)
            drawer.glass_texture = glass.texture if glass is not None else None
            drawer._glass_keep = glass
            if glass is not None and drawer.glass_sheen is None:
                drawer.glass_sheen = diagonal_sheen((1, 1, 1), 0.11)
        except Exception:
            drawer.glass_texture = None

    def close_settings_drawer(self) -> None:
        if not self.drawer_open:
            return
        self.drawer_open = False
        Animation.cancel_all(self.drawer)
        Animation.cancel_all(self.scrim)
        Animation(opacity=0, duration=0.18).start(self.scrim)
        Animation(x=-self.drawer.width, duration=0.18, t="in_cubic").start(self.drawer)

    close_drawer = close_settings_drawer

    def _close_drawer_now(self) -> None:
        """Close without animation (used right before the screen changes)."""
        if not getattr(self, "drawer_open", False):
            return
        self.drawer_open = False
        Animation.cancel_all(self.drawer)
        Animation.cancel_all(self.scrim)
        self.scrim.opacity = 0
        self.drawer.x = -self.drawer.width
        if "drawer_search" in self.drawer.ids:
            self.drawer.search_open = False
            self.drawer.ids.drawer_search.text = ""

    def toggle_drawer_search(self) -> None:
        self.drawer.search_open = not self.drawer.search_open
        field = self.drawer.ids.drawer_search
        if self.drawer.search_open:
            Clock.schedule_once(lambda _dt: setattr(field, "focus", True), 0.05)
        else:
            field.text = ""
            field.focus = False
            self.refresh_drawer_list()

    def drawer_new_chat(self) -> None:
        self.new_conversation()
        self.close_settings_drawer()

    def drawer_open_settings(self) -> None:
        self._close_drawer_now()
        self.go_settings()

    def drawer_open_conversation(self, conversation_id: str) -> None:
        if self.request_in_progress:
            self.popup("Poczekaj", "Trwa generowanie odpowiedzi.")
            return
        self.open_conversation(conversation_id)
        self.close_settings_drawer()

    def refresh_drawer_list(self) -> None:
        """Rebuild the plain-text conversation list in the drawer (filtered by search)."""
        drawer = getattr(self, "drawer", None)
        if drawer is None or "drawer_list" not in drawer.ids:
            return
        from kivy.factory import Factory

        box = drawer.ids.drawer_list
        box.clear_widgets()
        query = ""
        if "drawer_search" in drawer.ids:
            query = drawer.ids.drawer_search.text.strip()
        rows = self.conversations.search(query) if query else self.conversations.list_visible()
        active_id = self.conversations.active().get("id")
        if not rows:
            box.add_widget(
                Factory.DrawerHint(text="Brak wyników." if query else "Brak rozmów. Zacznij nowy czat.")
            )
            return
        for item in rows:
            row = Factory.ConvRow(
                title=str(item.get("title") or "Rozmowa"),
                conv_id=str(item["id"]),
                active=(item["id"] == active_id),
                pinned=bool(item.get("pinned")),
            )
            row.on_long_press = self.open_conversation_menu
            row.bind(on_release=self._on_conv_row_release)
            box.add_widget(row)

    def _on_conv_row_release(self, row) -> None:
        if row._long_fired:
            row._long_fired = False
            return
        self.drawer_open_conversation(row.conv_id)

    def open_conversation_menu(self, row) -> None:
        """Long press on a drawer row: rename / pin / delete."""
        from kivy.factory import Factory
        from kivy.uix.boxlayout import BoxLayout

        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(8))
        popup = Factory.NexusPopup(
            title=row.title[:40], content=content, size_hint=(0.88, None), height=dp(300)
        )
        cid = row.conv_id

        def pin(*_):
            popup.dismiss()
            self.conversations.toggle_pin(cid)
            self.refresh_drawer_list()

        def rename(*_):
            popup.dismiss()
            self._rename_conversation_dialog(cid, row.title)

        def delete(*_):
            popup.dismiss()
            self._confirm_delete_conversation(cid, row.title)

        for label, handler in (
            ("Zmień nazwę", rename),
            ("Odepnij" if row.pinned else "Przypnij", pin),
            ("Usuń", delete),
            ("Anuluj", lambda *_: popup.dismiss()),
        ):
            button = Factory.NexusButton(text=label, size_hint_y=None, height=dp(44))
            button.bind(on_release=handler)
            content.add_widget(button)
        popup.open()

    def _rename_conversation_dialog(self, cid: str, current: str) -> None:
        from kivy.factory import Factory
        from kivy.uix.boxlayout import BoxLayout

        content = BoxLayout(orientation="vertical", padding=dp(12), spacing=dp(10))
        field = Factory.NexusField(text=current, multiline=False, size_hint_y=None, height=dp(46))
        content.add_widget(field)
        popup = Factory.NexusPopup(
            title="Zmień nazwę", content=content, size_hint=(0.9, None), height=dp(230)
        )

        def save(*_):
            title = field.text.strip()[:80]
            if title:
                self.conversations.rename(cid, title)
                self.persist()
                self._sync_chat_header()
                self.refresh_drawer_list()
            popup.dismiss()

        buttons = BoxLayout(size_hint_y=None, height=dp(44), spacing=dp(8))
        cancel = Factory.NexusButton(text="Anuluj")
        cancel.bind(on_release=lambda *_: popup.dismiss())
        ok = Factory.NexusButton(text="Zapisz", accent=True)
        ok.bind(on_release=save)
        buttons.add_widget(cancel)
        buttons.add_widget(ok)
        content.add_widget(buttons)
        popup.open()
        Clock.schedule_once(lambda _dt: setattr(field, "focus", True), 0.2)

    def _confirm_delete_conversation(self, cid: str, title: str) -> None:
        if self.request_in_progress:
            self.popup("Poczekaj", "Trwa generowanie odpowiedzi.")
            return
        self._confirm_destructive(
            "Usunąć rozmowę?",
            "Rozmowa „%s” zostanie usunięta bezpowrotnie." % title[:40],
            "Usuń",
            lambda: self._delete_conversation_from_drawer(cid),
        )

    def _delete_conversation_from_drawer(self, cid: str) -> None:
        self._delete_and_refresh(cid)
        self.refresh_drawer_list()
        self.refresh_history_list()

    def open_model_sheet(self) -> None:
        """Model pill in the top bar: reuse the settings model picker."""
        self._fill_settings_screen()
        spinner = self.settings_screen.ids.model_select
        self.open_choice_picker(spinner)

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
                if isinstance(payload, dict):
                    self._capabilities = {
                        "ghost_hand": payload.get("ghost_hand"),
                        "ghost_hand_git": payload.get("ghost_hand_git"),
                        "ghost_hand_publish": payload.get("ghost_hand_publish"),
                        "models_ready": payload.get("models_ready", payload.get("models_configured")),
                        "version": payload.get("version"),
                    }
                from nexus_ui.ghost_hand_client import format_ghost_hand_status

                ready = payload.get("core_ready")
                if ready is None:
                    ready = payload.get("models_ready", payload.get("models_configured"))
                msg = "Serwer HTTPS odpowiada (HTTP 200)."
                if ready is False:
                    msg = "Serwer działa, ale CORE nie ma skonfigurowanych modeli."
                elif ready is True:
                    msg = "Serwer HTTPS i NEXUS CORE gotowe."
                msg = msg + " · " + format_ghost_hand_status(getattr(self, "_capabilities", {}))
                Clock.schedule_once(lambda _dt, m=msg: self._set_connection_hint(m), 0)
                if not silent and hasattr(self, "chat_screen"):
                    Clock.schedule_once(
                        lambda _dt, m=msg: setattr(self.chat_screen, "status_text", m), 0
                    )
            else:
                msg = "Serwer zwrócił HTTP {}.".format(response.status_code)
                Clock.schedule_once(lambda _dt, m=msg: self._set_connection_hint(m), 0)
        except requests.exceptions.SSLError:
            Clock.schedule_once(
                lambda _dt: self._set_connection_hint(
                    "Błąd certyfikatu SSL. Weryfikacja nie została wyłączona."
                ),
                0,
            )
        except requests.exceptions.ConnectionError:
            Clock.schedule_once(
                lambda _dt: self._set_connection_hint(
                    "Brak połączenia z serwerem. Sprawdź internet i adres HTTPS."
                ),
                0,
            )
        except requests.exceptions.Timeout:
            Clock.schedule_once(
                lambda _dt: self._set_connection_hint("Przekroczono czas połączenia z serwerem HTTPS."),
                0,
            )
        except requests.RequestException as exc:
            Clock.schedule_once(
                lambda _dt, e=str(exc)[:120]: self._set_connection_hint("Błąd sieci: " + e),
                0,
            )

    def _set_connection_hint(self, message: str) -> None:
        if hasattr(self, "settings_screen"):
            self.settings_screen.conn_status = message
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
            response = requests.get(base + "/models", timeout=15)
            if response.status_code == 404:
                Clock.schedule_once(
                    lambda _dt: self._set_models_hint(
                        "Endpoint /models niedostępny. Użyj trybu automatycznego."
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
                    "Nie pobrano listy modeli. Sprawdź HTTPS i serwer."
                ),
                0,
            )

    def _apply_model_options(self, options) -> None:
        from nexus_ui.settings_actions import model_spinner_state

        self.model_options = options
        self.model_display_to_id = {item["label"]: item["id"] for item in options}
        for screen in (getattr(self, "settings_screen", None), getattr(self, "drawer", None)):
            if screen is None:
                continue
            if "model_select" in getattr(screen, "ids", {}):
                spinner = screen.ids.model_select
                values, text, mapping = model_spinner_state(
                    options, self.model_display_to_id, self.settings.get("preferred_model", "auto")
                )
                self.model_display_to_id = mapping
                # Refreshing the list must not rewrite the saved preference.
                previous = self._settings_loading
                self._settings_loading = True
                try:
                    spinner.values = values
                    spinner.text = text
                finally:
                    self._settings_loading = previous
        count = max(0, len(options) - 1)
        self._set_models_hint(
            "Dostępne modele: {}".format(count) if count else "Tryb automatyczny (brak listy)."
        )

    def _set_models_hint(self, message: str) -> None:
        if hasattr(self, "chat_screen"):
            self.chat_screen.status_text = message
