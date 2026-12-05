"""NEXUS AI 1.0.9 - indigo visual system and reusable UI widgets."""

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import StringProperty, BooleanProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.textinput import TextInput
from kivy.uix.button import Button
from kivy.graphics import RoundedRectangle
from kivy.uix.widget import Widget
from kivy.graphics import Color, Ellipse, Line
import re


class ChatInput(TextInput):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(text=self._schedule_height, width=self._schedule_height)
        Clock.schedule_once(self._update_height, 0)

    def _schedule_height(self, *_args):
        Clock.schedule_once(self._update_height, 0)

    def _update_height(self, _dt=0):
        available = max(self.width - dp(24), dp(40))
        cpl = max(8, int(available / max(self.font_size * 0.55, 1)))
        lines = 0
        for line in (self.text or "").splitlines() or [""]:
            lines += max(1, (len(line) + cpl - 1) // cpl)
        line_h = max(self.line_height, self.font_size * 1.2)
        self.height = min(dp(128), max(dp(44), lines * line_h + dp(16)))
        if self.parent is not None:
            self.parent.height = max(dp(60), self.height + dp(16))


class ChatEntry(BoxLayout):
    role = StringProperty("assistant")
    content = StringProperty("")
    markup_content = StringProperty("")

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.history_index = -1
        self._hold_event = None
        self._hold_touch_uid = None
        self._refresh_markup()

    def on_content(self, *_args):
        self._refresh_markup()

    def _refresh_markup(self):
        try:
            from kivy.utils import escape_markup
            safe = escape_markup(str(self.content or ""))
        except Exception:
            safe = str(self.content or "").replace("[", "&bl;").replace("]", "&br;")
        pattern = re.compile(r"https?://[^\s<>]+")

        def linkify(match):
            raw = match.group(0)
            url = raw.rstrip(".,;:!?)]}")
            suffix = raw[len(url):]
            return ("[ref=" + url + "][color=#B9A5FF]" + url
                    + "[/color][/ref]" + suffix)

        self.markup_content = pattern.sub(linkify, safe)

    def open_link(self, url: str):
        value = str(url or "").strip()
        if not value.startswith(("https://", "http://")):
            return
        try:
            from jnius import autoclass
            activity = autoclass("org.kivy.android.PythonActivity").mActivity
            Intent = autoclass("android.content.Intent")
            Uri = autoclass("android.net.Uri")
            intent = Intent(Intent.ACTION_VIEW, Uri.parse(value))
            intent.setPackage("com.android.chrome")
            try:
                activity.startActivity(intent)
            except Exception:
                activity.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(value)))
        except Exception:
            import webbrowser
            webbrowser.open(value)

    def on_touch_down(self, touch):
        if self.role == "assistant" and self.collide_point(*touch.pos):
            self._hold_touch_uid = touch.uid
            self._hold_event = Clock.schedule_once(
                lambda _dt, uid=touch.uid: self._open_context_menu(uid), 0.55)
        return super().on_touch_down(touch)

    def on_touch_up(self, touch):
        if self._hold_touch_uid == touch.uid:
            if self._hold_event is not None:
                self._hold_event.cancel()
            self._hold_event = None
            self._hold_touch_uid = None
        return super().on_touch_up(touch)

    def _open_context_menu(self, touch_uid):
        if self._hold_touch_uid != touch_uid or self.history_index < 0:
            return
        self._hold_event = None
        app = App.get_running_app()
        if app is not None and hasattr(app, "open_assistant_message_menu"):
            app.open_assistant_message_menu(self.history_index)


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("")
    model_label = StringProperty("auto")
    chat_title = StringProperty("Nowa rozmowa")


class HistoryScreen(Screen):
    pass


class SettingsScreen(Screen):
    pass


class SettingsDrawer(BoxLayout):
    """Legacy side drawer kept for compatibility during transition."""

    pass


class NexusLogo(Widget):
    """Resolution-independent NEXUS monogram used across the redesigned app."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(pos=self._redraw, size=self._redraw)
        Clock.schedule_once(self._redraw, 0)

    def _redraw(self, *_args):
        self.canvas.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        if w <= 0 or h <= 0:
            return
        cx, cy = x + w / 2, y + h / 2
        r = min(w, h) * 0.47
        with self.canvas:
            Color(0.055, 0.035, 0.13, 1)
            Ellipse(pos=(cx - r, cy - r), size=(2 * r, 2 * r))
            Color(0.48, 0.36, 0.96, 1)
            Line(circle=(cx, cy, r * 0.88), width=max(1.2, dp(1.5)))
            Color(0.78, 0.70, 1.0, 1)
            Line(points=[cx - r * 0.40, cy - r * 0.48, cx - r * 0.40, cy + r * 0.48,
                         cx + r * 0.40, cy - r * 0.48, cx + r * 0.40, cy + r * 0.48],
                 width=max(2.2, dp(3.2)), cap="round", joint="round")
            Color(0.58, 0.43, 1.0, 1)
            Line(points=[cx - r * 0.40, cy + r * 0.48, cx + r * 0.40, cy - r * 0.48],
                 width=max(2.2, dp(3.2)), cap="round")


class NexusIconButton(Button):
    """Crisp vector icon button. Avoids platform-dependent symbol fonts."""

    icon = StringProperty("plus")
    accent = BooleanProperty(False)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.text = ""
        self.background_normal = ""
        self.background_down = ""
        self.background_color = (0, 0, 0, 0)
        self.bind(pos=self._redraw, size=self._redraw, state=self._redraw,
                  icon=self._redraw, accent=self._redraw)
        Clock.schedule_once(self._redraw, 0)

    def _redraw(self, *_args):
        self.canvas.before.clear()
        self.canvas.after.clear()
        x, y, w, h = self.x, self.y, self.width, self.height
        if w <= 0 or h <= 0:
            return
        pressed = self.state == "down"
        bg = (0.36, 0.25, 0.78, 1) if self.accent and pressed else (
            (0.285, 0.185, 0.69, 1) if self.accent else
            ((0.095, 0.065, 0.175, 1) if pressed else (0.060, 0.040, 0.115, 1)))
        fg = (0.92, 0.88, 1.0, 1)
        cx, cy = x + w / 2, y + h / 2
        s = min(w, h) * 0.25
        with self.canvas.before:
            Color(rgba=bg)
            RoundedRectangle(pos=(x, y), size=(w, h), radius=[dp(14)])
        with self.canvas.after:
            Color(rgba=fg)
            width = max(1.5, dp(1.8))
            if self.icon == "history":
                Line(circle=(cx, cy, s), width=width)
                Line(points=[cx, cy, cx, cy + s * 0.56, cx + s * 0.48, cy + s * 0.56],
                     width=width, cap="round", joint="round")
            elif self.icon == "settings":
                Line(circle=(cx, cy, s * 0.78), width=width)
                Line(circle=(cx, cy, s * 0.25), width=width)
                import math
                for angle in range(0, 360, 45):
                    a = math.radians(angle)
                    Line(points=[cx + math.cos(a) * s * 0.92, cy + math.sin(a) * s * 0.92,
                                 cx + math.cos(a) * s * 1.28, cy + math.sin(a) * s * 1.28],
                         width=width, cap="round")
            elif self.icon == "back":
                Line(points=[cx + s * 0.9, cy, cx - s * 0.9, cy, cx - s * 0.15, cy + s * 0.75],
                     width=width, cap="round", joint="round")
                Line(points=[cx - s * 0.9, cy, cx - s * 0.15, cy - s * 0.75],
                     width=width, cap="round", joint="round")
            elif self.icon == "send":
                Line(points=[cx - s * 1.1, cy, cx + s * 1.05, cy, cx + s * 0.25, cy + s * 0.8],
                     width=width, cap="round", joint="round")
                Line(points=[cx + s * 1.05, cy, cx + s * 0.25, cy - s * 0.8],
                     width=width, cap="round", joint="round")
            elif self.icon == "attach":
                Line(points=[cx + s * 0.55, cy + s * 0.85, cx - s * 0.35, cy - s * 0.10,
                             cx - s * 0.35, cy - s * 0.65, cx + s * 0.05, cy - s * 0.95,
                             cx + s * 0.45, cy - s * 0.55, cx - s * 0.05, cy + s * 0.05],
                     width=width, cap="round", joint="round")
            else:
                Line(points=[cx - s, cy, cx + s, cy], width=width, cap="round")
                Line(points=[cx, cy - s, cx, cy + s], width=width, cap="round")
