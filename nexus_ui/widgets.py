"""UI widget classes for NEXUS 0.5.2 — visual overhaul."""

from kivy.app import App
from kivy.clock import Clock
from kivy.metrics import dp
from kivy.properties import StringProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget
from kivy.graphics import Color, Ellipse, Line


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

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.history_index = -1
        self._hold_event = None
        self._hold_touch_uid = None

    def on_touch_down(self, touch):
        if self.role == "assistant" and self.collide_point(*touch.pos):
            self._hold_touch_uid = touch.uid
            self._hold_event = Clock.schedule_once(
                lambda _dt, uid=touch.uid: self._open_context_menu(uid), 0.55
            )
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
            Ellipse(pos=(cx-r, cy-r), size=(2*r, 2*r))
            Color(0.48, 0.36, 0.96, 1)
            Line(circle=(cx, cy, r*0.88), width=max(1.2, dp(1.5)))
            Color(0.78, 0.70, 1.0, 1)
            Line(points=[cx-r*0.40, cy-r*0.48, cx-r*0.40, cy+r*0.48,
                         cx+r*0.40, cy-r*0.48, cx+r*0.40, cy+r*0.48],
                 width=max(2.2, dp(3.2)), cap="round", joint="round")
            Color(0.58, 0.43, 1.0, 1)
            Line(points=[cx-r*0.40, cy+r*0.48, cx+r*0.40, cy-r*0.48],
                 width=max(2.2, dp(3.2)), cap="round")
