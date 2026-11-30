        theme_label = ids.theme_select.text.strip().upper()
        theme_key = next((k for k, v in THEMES.items() if v["label"] == theme_label), "mint")
        self.settings.update(
            {
                "assistant_name": name,
                "personality": ids.personality.text,
                "custom_instructions": ids.custom_instructions.text.strip()[:2000],
                "api_url": url,
                "preferred_model": self.model_display_to_id.get(ids.model_select.text, "auto"),
                "response_length": {
                    "Krótka": "short",
                    "Standardowa": "balanced",
                    "Rozwinięta": "detailed",
                }.get(ids.response_length.text, "balanced"),
                "theme": theme_key,
            }
        )
        self.apply_theme(theme_key)
        self.persist()
        self.close_settings_drawer()
        self.chat_screen.status_text = "Ustawienia zapisane"

    def open_chat(self):
        self.close_settings_drawer()
        self.sm.current = "chat"

    def send_message(self):
        if self.request_in_progress:
            return
        field = self.chat_screen.ids.message_input
        message = field.text.strip()
        if not message:
            return
        if len(message) > 4000:
            self.popup("Wiadomość za długa", "Maksymalna długość wiadomości to 4000 znaków.")
            return

        self.request_in_progress = True
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = True
            send_btn.text = "..."

        field.text = ""
        self.history.append({"role": "user", "content": message})
        self.add_bubble(message, "user")
        self.persist()
        self.chat_screen.status_text = "NEXUS przygotowuje odpowiedź..."
        history_snapshot = list(self.history[-20:])
        settings_snapshot = dict(self.settings)
        memory_snapshot = list(self.memory[:50])
        threading.Thread(
            target=self._request_reply,
            args=(message, history_snapshot, memory_snapshot, settings_snapshot),
            daemon=True,
        ).start()

    def _unlock_send(self):
        self.request_in_progress = False
        send_btn = self.chat_screen.ids.get("send_btn")
        if send_btn is not None:
            send_btn.disabled = False
            send_btn.text = "WYŚLIJ"

    def _request_reply(self, message, history_snapshot, memory_snapshot, settings_snapshot):
        base = settings_snapshot.get("api_url", "").rstrip("/")
        if not base:
            Clock.schedule_once(
                lambda _dt: self._show_error(
                    "Najpierw skonfiguruj adres HTTPS serwera NEXUS w ustawieniach."
                ),
                0,
            )
            return
        payload = {
            "message": message,
            "history": history_snapshot,
            "memory": memory_snapshot,
            "assistant_name": settings_snapshot.get("assistant_name", "NEXUS"),
            "personality": settings_snapshot.get(
                "personality", DEFAULT_SETTINGS["personality"]
            ),
            "custom_instructions": settings_snapshot.get("custom_instructions", ""),
            "preferred_model": settings_snapshot.get("preferred_model", "auto"),
            "response_length": settings_snapshot.get("response_length", "balanced"),
        }
        try:
