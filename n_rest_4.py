    def _on_scrim_touch(self, _widget, touch):
        if self.drawer_open and self.scrim.collide_point(*touch.pos):
            # Only close when tapping the dimmed area (not the drawer itself).
            if not self.drawer.collide_point(*touch.pos):
                self.close_settings_drawer()
                return True
        return False

    def open_settings_drawer(self):
        self._fill_drawer_fields()
        self.drawer_open = True
        self.scrim.opacity = 1
        self.drawer.width = min(dp(320), max(dp(260), Window.width * 0.88))
        Animation(x=0, duration=0.22, t="out_cubic").start(self.drawer)

    def close_settings_drawer(self):
        self.drawer_open = False
        self.scrim.opacity = 0
        Animation(x=-self.drawer.width, duration=0.2, t="in_cubic").start(self.drawer)

    def open_settings(self):
        """Compatibility alias used by older bindings."""
        self.open_settings_drawer()

    def _fill_drawer_fields(self):
        ids = self.drawer.ids
        ids.assistant_name.text = self.settings.get("assistant_name", "NEXUS")
        ids.personality.text = self.settings.get("personality", DEFAULT_SETTINGS["personality"])
        ids.custom_instructions.text = self.settings.get("custom_instructions", "")
        ids.api_url.text = self.settings.get("api_url", DEFAULT_SETTINGS["api_url"])
        ids.model_select.values = tuple(item["label"] for item in self.model_options)
        selected_model = self.settings.get("preferred_model", "auto")
        ids.model_select.text = next(
            (item["label"] for item in self.model_options if item["id"] == selected_model),
            self.model_options[0]["label"],
        )
        length_labels = {"short": "Krótka", "balanced": "Standardowa", "detailed": "Rozwinięta"}
        ids.response_length.text = length_labels.get(
            self.settings.get("response_length", "balanced"), "Standardowa"
        )
        theme = self.settings.get("theme", "mint")
        ids.theme_select.text = THEMES.get(theme, THEMES["mint"])["label"]

    def cycle_theme(self):
        order = list(THEMES.keys())
        try:
            idx = order.index(self.theme_name)
        except ValueError:
            idx = 0
        self.apply_theme(order[(idx + 1) % len(order)])

    def apply_theme(self, theme_key):
        key = str(theme_key or "mint").lower()
        if key not in THEMES:
            key = "mint"
        self.theme_name = key
        self.settings["theme"] = key
        Window.clearcolor = self.theme_color("bg")
        self.persist()
        # Force redraw of themed widgets by re-opening status text.
        if hasattr(self, "chat_screen") and self.chat_screen:
            current = self.chat_screen.status_text
            self.chat_screen.status_text = current + " "
            self.chat_screen.status_text = current.rstrip()

    def persist(self):
        SETTINGS_FILE.write_text(
            json.dumps(self.settings, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        HISTORY_FILE.write_text(
            json.dumps(self.history[-100:], ensure_ascii=False, indent=2), encoding="utf-8"
        )
        MEMORY_FILE.write_text(
            json.dumps(self.memory, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    def render_history(self):
        container = self.chat_screen.ids.messages
        container.clear_widgets()
        if not self.history:
