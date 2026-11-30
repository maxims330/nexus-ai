            self.add_bubble("Cześć! Jestem NEXUS. Napisz, w czym mogę pomóc.", "assistant")
        else:
            for item in self.history[-100:]:
                self.add_bubble(item["content"], item["role"])
        Clock.schedule_once(lambda _dt: setattr(self.chat_screen.ids.scroll, "scroll_y", 0), 0.1)

    def add_bubble(self, text, role):
        entry = ChatEntry(content=str(text), role=role, size_hint_x=1)
        self.chat_screen.ids.messages.add_widget(entry)

    def refresh_available_models(self):
        threading.Thread(target=self._load_available_models, daemon=True).start()

    def _load_available_models(self):
        base = str(self.settings.get("api_url", "")).rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._set_models_hint("Brak adresu serwera. Ustaw go w sekcji połączenia."),
                0,
            )
            return
        try:
            response = requests.get(base + "/models", timeout=15)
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
                    label = "{}  ·  {}".format(model_name, provider) if provider else model_name
                    options.append({"id": model_id, "label": label})
            Clock.schedule_once(lambda _dt: self._apply_model_options(options), 0)
        except (requests.RequestException, ValueError, TypeError):
            Clock.schedule_once(
                lambda _dt: self._set_models_hint(
                    "Nie udało się pobrać listy. Sprawdź połączenie lub aktualizację backendu."
                ),
                0,
            )

    def _apply_model_options(self, options):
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
            self._set_models_hint(
                "Dostępne modele: {}".format(max(0, len(options) - 1))
                if len(options) > 1
                else "Serwer udostępnia jeden model. Tryb automatyczny wybiera go sam."
            )

    def _set_models_hint(self, message):
        if "models_hint" in self.drawer.ids:
            self.drawer.ids.models_hint.text = message

    def save_settings_from_drawer(self):
        ids = self.drawer.ids
        name = ids.assistant_name.text.strip()[:32] or "NEXUS"
        url = ids.api_url.text.strip().rstrip("/")
        if not is_valid_backend_url(url):
            self.popup(
                "Nieprawidłowy adres",
                "Wpisz poprawny adres HTTPS serwera. Adres nie może zawierać loginu, hasła ani parametrów URL.",
            )
            return
