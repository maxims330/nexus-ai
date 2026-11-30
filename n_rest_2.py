                halign: "left"
                text_size: self.size
            NexusField:
                id: api_url
                hint_text: "Adres HTTPS serwera"
                multiline: False
                size_hint_y: None
                height: dp(48)
            Label:
                text: "Klucze API pozostają na serwerze. Połączenie HTTPS."
                size_hint_y: None
                height: dp(28)
                font_size: "10sp"
                color: app.theme_color("muted")
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "ZAPISZ"
                accent: True
                size_hint_y: None
                height: dp(46)
                on_release: app.save_settings_from_drawer()
            NexusButton:
                text: "PAMIĘĆ NEXUSA"
                size_hint_y: None
                height: dp(44)
                on_release: app.open_memory_manager()
            NexusButton:
                text: "WYCZYŚĆ HISTORIĘ"
                size_hint_y: None
                height: dp(44)
                on_release: app.confirm_clear_history()
            Widget:
                size_hint_y: None
                height: dp(24)

<DrawerScrim@Widget>:
    canvas.before:
        Color:
            rgba: (0, 0, 0, 0.45)
        Rectangle:
            pos: self.pos
            size: self.size
"""


class ChatInput(TextInput):
    """Growing chat input; leave Android IME focus to Kivy."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(text=self._schedule_height_update, width=self._schedule_height_update)
        Clock.schedule_once(self._update_height, 0)

    def _schedule_height_update(self, *_args):
        Clock.schedule_once(self._update_height, 0)

    def _update_height(self, _dt=0):
        available_width = max(self.width - dp(24), dp(40))
        chars_per_line = max(8, int(available_width / max(self.font_size * 0.55, 1)))
        lines = 0
        for line in (self.text or "").splitlines():
            lines += max(1, (len(line) + chars_per_line - 1) // chars_per_line)
        line_height = max(self.line_height, self.font_size * 1.2)
        self.height = min(dp(132), max(dp(44), lines * line_height + dp(18)))
        if self.parent is not None:
            self.parent.height = max(dp(58), self.height + dp(12))


class ChatEntry(BoxLayout):
    role = StringProperty("assistant")
    content = StringProperty("")


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("")


class SettingsDrawer(BoxLayout):
    pass


def load_json(path, default):
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
        return data if isinstance(data, type(default)) else default.copy()
    except (OSError, ValueError):
        return default.copy()


def is_valid_backend_url(value):
    try:
        parsed = urlsplit((value or "").strip())
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


class NexusApp(App):
    title = "NEXUS AI"
    theme_name = StringProperty("mint")
    drawer_open = BooleanProperty(False)

