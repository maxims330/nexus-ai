    def theme_color(self, key):
        theme = THEMES.get(self.theme_name, THEMES["mint"])
        return theme.get(key, THEMES["mint"].get(key, (1, 1, 1, 1)))

    def build(self):
        # Avoid gray default Kivy window before first frame.
        Window.clearcolor = THEMES["mint"]["bg"]
        Window.softinput_mode = "below_target"

        global APP_DIR, SETTINGS_FILE, HISTORY_FILE, MEMORY_FILE
        APP_DIR = Path(self.user_data_dir)
        icon_path = Path(__file__).resolve().parent / "assets" / "nexus_icon.png"
        if icon_path.is_file():
            self.icon = str(icon_path)
        APP_DIR.mkdir(parents=True, exist_ok=True)
        SETTINGS_FILE = APP_DIR / "settings.json"
        HISTORY_FILE = APP_DIR / "history.json"
        MEMORY_FILE = APP_DIR / "memory.json"

        self.settings = load_json(SETTINGS_FILE, DEFAULT_SETTINGS)
        saved_api_url = str(self.settings.get("api_url") or "").strip()
        if not is_valid_backend_url(saved_api_url):
            self.settings["api_url"] = DEFAULT_SETTINGS["api_url"]
            SETTINGS_FILE.write_text(
                json.dumps(self.settings, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        else:
            self.settings["api_url"] = saved_api_url.rstrip("/")

        theme = str(self.settings.get("theme") or "mint").lower()
        if theme not in THEMES:
            theme = "mint"
        self.theme_name = theme
        self.settings["theme"] = theme
        Window.clearcolor = self.theme_color("bg")

        self.history = load_json(HISTORY_FILE, [])
        self.memory = load_json(MEMORY_FILE, [])
        self.memory = [item[:500] for item in self.memory if isinstance(item, str) and item.strip()][:50]
        self.history = [
            m for m in self.history
            if isinstance(m, dict)
            and m.get("role") in ("user", "assistant")
            and isinstance(m.get("content"), str)
        ]
        self.last_model_report = {
            "models_used": [],
            "model_answers": [],
            "synthesis_model": None,
            "errors": [],
        }
        self.model_options = [{"id": "auto", "label": "Automatyczny (zalecany)"}]
        self.model_display_to_id = {self.model_options[0]["label"]: "auto"}
        self.request_in_progress = False

        Builder.load_string(KV)

        self.root_layout = FloatLayout()
        self.sm = ScreenManager(size_hint=(1, 1), pos_hint={"x": 0, "y": 0})
        self.splash_screen = SplashScreen()
        self.chat_screen = ChatScreen()
        self.sm.add_widget(self.splash_screen)
        self.sm.add_widget(self.chat_screen)
        self.sm.current = "splash"
        self.root_layout.add_widget(self.sm)

        self.scrim = Widget(size_hint=(1, 1), opacity=0)
        self.scrim.bind(on_touch_down=self._on_scrim_touch)
        self.root_layout.add_widget(self.scrim)

        self.drawer = SettingsDrawer(
            size_hint=(None, 1),
            width=dp(300),
            x=-dp(300),
            y=0,
        )
        self.root_layout.add_widget(self.drawer)

        Clock.schedule_once(lambda _dt: self.render_history(), 0)
        Clock.schedule_once(self._finish_splash, 1.6)
        Clock.schedule_once(lambda _dt: self.refresh_available_models(), 0.8)
        return self.root_layout

    def _finish_splash(self, _dt=0):
        if self.sm and self.sm.current == "splash":
            self.sm.current = "chat"

