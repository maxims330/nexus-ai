"""UI widget classes for NEXUS 0.5.2 — visual overhaul."""

from kivy.animation import Animation
from kivy.app import App
from kivy.clock import Clock
from kivy.factory import Factory
from kivy.metrics import dp, sp
from kivy.properties import (
    AliasProperty,
    BooleanProperty,
    ListProperty,
    ObjectProperty,
    NumericProperty,
    StringProperty,
)
from kivy.uix.behaviors import ButtonBehavior
from kivy.uix.spinner import Spinner
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.screenmanager import Screen
from kivy.uix.textinput import TextInput
from kivy.uix.widget import Widget


class ChatInput(TextInput):
    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(text=self._schedule_height, width=self._schedule_height)
        Clock.schedule_once(self._update_height, 0)

    def _schedule_height(self, *_args):
        Clock.schedule_once(self._update_height, 0)

    def _update_height(self, _dt=0):
        pad = list(self.padding) if self.padding else [0, 0]
        if len(pad) == 2:
            pad = [pad[0], pad[1], pad[0], pad[1]]
        elif len(pad) == 1:
            pad = pad * 4
        pad_h = pad[0] + pad[2]
        pad_v = pad[1] + pad[3]
        available = max(self.width - pad_h, dp(40))
        cpl = max(8, int(available / max(self.font_size * 0.55, 1)))
        lines = 0
        for line in (self.text or "").splitlines() or [""]:
            lines += max(1, (len(line) + cpl - 1) // cpl)
        line_h = max(self.line_height, self.font_size * 1.2)
        self.height = min(dp(140), max(dp(44), lines * line_h + pad_v))
        # The composer pill sizes itself from message_input.height (see kv_layout).


class ChatEntry(BoxLayout):
    role = StringProperty("assistant")
    content = StringProperty("")
    # Kivy markup rendered from Markdown (format_chat_text); raw text stays in content.
    display = StringProperty("")
    # True while an answer is still arriving: shows the pulsing dot, hides actions.
    streaming = BooleanProperty(False)
    pulse = NumericProperty(1.0)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.history_index = -1
        self._hold_event = None
        self._hold_touch_uid = None
        self._pulse_anim = None
        self._render_display()
        if self.streaming:
            self.on_streaming(self, True)

    def on_content(self, *_args):
        self._render_display()

    def on_role(self, *_args):
        self._render_display()

    def _render_display(self):
        from nexus_ui.text_format import format_chat_text, plain_display

        if self.role == "assistant":
            self.display = format_chat_text(self.content)
        else:
            # The user's own text is shown as typed (no Markdown), only escaped.
            self.display = plain_display(self.content)

    def on_streaming(self, _inst, value):
        if self._pulse_anim is not None:
            self._pulse_anim.cancel(self)
            self._pulse_anim = None
        if value:
            anim = Animation(pulse=0.25, duration=0.55) + Animation(pulse=1.0, duration=0.55)
            anim.repeat = True
            self._pulse_anim = anim
            anim.start(self)
        else:
            self.pulse = 1.0

    def on_touch_down(self, touch):
        if self.role == "assistant" and self.collide_point(*touch.pos):
            self._hold_touch_uid = touch.uid
            self._hold_event = Clock.schedule_once(
                lambda _dt, uid=touch.uid: self._open_context_menu(uid), 0.55
            )
        return super().on_touch_down(touch)

    def on_touch_move(self, touch):
        # Scrolling the chat cancels long-press (same idea as conversation rows).
        if self._hold_touch_uid == touch.uid and self._hold_event is not None:
            if abs(touch.dy) > dp(8) or abs(touch.dx) > dp(8):
                self._hold_event.cancel()
                self._hold_event = None
        return super().on_touch_move(touch)

    def on_touch_up(self, touch):
        if self._hold_touch_uid == touch.uid:
            if self._hold_event is not None:
                self._hold_event.cancel()
            self._hold_event = None
            self._hold_touch_uid = None
        return super().on_touch_up(touch)

    def _open_context_menu(self, touch_uid):
        if self._hold_touch_uid != touch_uid:
            return
        self._hold_event = None
        # In-flight stream bubble has no committed history index — don't open
        # actions for a different (previous) reply by accident.
        if self.streaming:
            return
        app = App.get_running_app()
        if app is None:
            return
        if self.history_index >= 0 and hasattr(app, "open_assistant_message_menu"):
            app.open_assistant_message_menu(self.history_index)
            return
        # Fallback if index was lost: still offer actions for the latest reply.
        if hasattr(app, "open_message_menu"):
            app.open_message_menu()


class SplashScreen(Screen):
    pass


class ChatScreen(Screen):
    status_text = StringProperty("")
    model_label = StringProperty("auto")
    chat_title = StringProperty("Nowa rozmowa")
    # Name shown in the model pill of the top bar, hint of the input, empty state.
    model_display = StringProperty("NEXUS")
    # False when only "Automatyczny" exists — pill looks like a label, not a menu.
    model_selectable = BooleanProperty(False)
    input_hint = StringProperty("Zapytaj NEXUS")
    empty = BooleanProperty(True)
    has_text = BooleanProperty(False)
    # An answer is being generated: the send button turns into Stop.
    generating = BooleanProperty(False)
    _status_clear = None

    def on_status_text(self, _inst, value):
        # Status lines are transient hints: fade them after a few seconds
        # (the "generating" line stays until the answer arrives).
        if self._status_clear is not None:
            self._status_clear.cancel()
            self._status_clear = None
        if value and "przygotowuje" not in value and not self.generating:
            self._status_clear = Clock.schedule_once(lambda _dt: setattr(self, "status_text", ""), 5)


class HistoryScreen(Screen):
    pass


class SettingsScreen(Screen):
    """Full-screen settings. Extra properties feed the info lines in the KV layout."""

    app_version = StringProperty("")
    server_host = StringProperty("")
    memory_summary = StringProperty("")
    conn_status = StringProperty("Połączenie nie było jeszcze sprawdzane.")
    url_dirty = BooleanProperty(False)
    url_hint = StringProperty("")
    theme_label = StringProperty("")
    profile_name = StringProperty("NEXUS")
    profile_initial = StringProperty("N")


class SettingsField(TextInput):
    """TextInput with a hard character limit (so the UI never silently truncates)."""

    max_chars = NumericProperty(0)

    def insert_text(self, substring, from_undo=False):
        if self.max_chars > 0:
            room = self.max_chars - len(self.text) + len(self.selection_text or "")
            if room <= 0:
                return super().insert_text("", from_undo=from_undo)
            substring = substring[:room]
        return super().insert_text(substring, from_undo=from_undo)


class SegmentedChoice(BoxLayout):
    """Segmented control with the same ``text``/``values`` contract as a Spinner.

    ``values`` are the canonical strings the Python code maps to settings;
    ``labels`` (optional, same length) are the short captions shown to the user.
    """

    text = StringProperty("")
    values = ListProperty([])
    labels = ListProperty([])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._buttons = []
        self.bind(values=self._rebuild, labels=self._rebuild, text=self._sync)
        Clock.schedule_once(self._rebuild, 0)

    def _rebuild(self, *_args):
        self.clear_widgets()
        self._buttons = []
        for index, value in enumerate(self.values):
            caption = self.labels[index] if index < len(self.labels) else value
            button = Factory.SegmentButton(text=str(caption))
            button.selected = value == self.text  # KV-declared property: set after init
            button.bind(on_release=lambda _b, v=value: setattr(self, "text", v))
            self._buttons.append((value, button))
            self.add_widget(button)

    def _sync(self, *_args):
        for value, button in self._buttons:
            button.selected = value == self.text


class NexusToggle(ButtonBehavior, Widget):
    """On/off switch. ``text`` is "Włączone"/"Wyłączone" so it is a drop-in for a Spinner."""

    ON = "Włączone"
    OFF = "Wyłączone"
    text = StringProperty("Wyłączone")
    knob = NumericProperty(0.0)

    def _get_active(self):
        return self.text == self.ON

    active = AliasProperty(_get_active, None, bind=["text"])

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.knob = 1.0 if self.active else 0.0
        self.bind(text=self._animate)

    def _animate(self, *_args):
        Animation.cancel_all(self, "knob")
        Animation(knob=1.0 if self.active else 0.0, duration=0.12).start(self)

    def on_release(self):
        self.text = self.OFF if self.active else self.ON


class ThemeTile(ButtonBehavior, BoxLayout):
    """One selectable theme preview card (colours come from that theme's palette)."""

    key = StringProperty("")
    label = StringProperty("")
    selected = BooleanProperty(False)
    c_bg = ListProperty([0, 0, 0, 1])
    c_card = ListProperty([0, 0, 0, 1])
    c_accent = ListProperty([1, 0, 0, 1])
    c_line = ListProperty([1, 0, 0, 1])
    c_text = ListProperty([1, 1, 1, 1])


class RowSpinner(Spinner):
    """Spinner that only draws its value (+ chevron); lives on the right of a list row.

    Same ``text``/``values`` contract as the old full-width spinner, so Python
    code and saved settings are unchanged. Touching it opens a bottom-sheet
    style picker (``open_picker``) instead of the small Kivy dropdown.
    """

    labels = ListProperty([])
    picker_title = StringProperty("")
    open_picker = ObjectProperty(None, allownone=True)
    display = StringProperty("")
    display_width = NumericProperty(dp(120))

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.unbind(on_release=self._toggle_dropdown)
        self.bind(on_release=self._open_sheet)
        self.bind(text=self._sync_display, labels=self._sync_display, values=self._sync_display)
        self._sync_display()

    def _caption(self, value):
        values = list(self.values)
        if value in values:
            index = values.index(value)
            if index < len(self.labels):
                return str(self.labels[index])
        return str(value).replace(" (zalecany)", "")

    def _sync_display(self, *_args):
        self.display = self._caption(self.text)
        from kivy.core.text import Label as CoreLabel

        core = CoreLabel(text=self.display, font_size=sp(15))
        core.refresh()
        self.display_width = core.texture.size[0] + dp(26)

    def _open_sheet(self, *_args):
        if self.disabled:
            return
        # One choice is not a choice — skip the empty-feeling sheet.
        if len(self.values) <= 1:
            return
        if self.open_picker is not None:
            self.open_picker(self)


class PickerOption(ButtonBehavior, BoxLayout):
    """One option row inside a picker bottom sheet."""

    value = StringProperty("")
    caption = StringProperty("")
    selected = BooleanProperty(False)


class ThemeSwatch(ButtonBehavior, Widget):
    """Small round colour chip for choosing a theme."""

    swatch_gradient = ObjectProperty(None, allownone=True)

    key = StringProperty("")
    label = StringProperty("")
    selected = BooleanProperty(False)
    c_bg = ListProperty([0, 0, 0, 1])
    c_accent = ListProperty([0.4, 0.2, 0.8, 1])
    c_line = ListProperty([0.6, 0.4, 1, 1])


class SettingsDrawer(BoxLayout):
    """Left navigation drawer: new chat, search, conversation list, settings."""

    profile_name = StringProperty("NEXUS")
    profile_initial = StringProperty("N")
    search_open = BooleanProperty(False)
    # Liquid glass: blurred snapshot of the screen behind (None = solid fallback).
    glass_texture = ObjectProperty(None, allownone=True)
    glass_sheen = ObjectProperty(None, allownone=True)


class NavScrim(Widget):
    """Dimmed overlay behind the open drawer."""


class LineIcon(Widget):
    """Outline icon drawn from nexus_ui.icons primitives; scales with the widget."""

    name = StringProperty("")
    color = ListProperty([1, 1, 1, 1])
    line_width = NumericProperty(1.5)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.bind(
            pos=self._redraw,
            size=self._redraw,
            name=self._redraw,
            color=self._redraw,
            line_width=self._redraw,
        )
        Clock.schedule_once(self._redraw, 0)

    def _redraw(self, *_args):
        from kivy.graphics import Color, Ellipse, Line, RoundedRectangle

        from nexus_ui.icons import ICONS

        self.canvas.clear()
        prims = ICONS.get(self.name)
        if not prims or self.width <= 0 or self.height <= 0:
            return
        side = min(self.width, self.height)
        ox = self.x + (self.width - side) / 2.0
        oy = self.y + (self.height - side) / 2.0
        lw = dp(self.line_width)
        with self.canvas:
            Color(*self.color)
            for prim in prims:
                kind = prim[0]
                if kind == "poly":
                    pts = []
                    raw = prim[1]
                    for i in range(0, len(raw), 2):
                        pts += [ox + raw[i] * side, oy + raw[i + 1] * side]
                    Line(points=pts, width=lw, cap="round", joint="round", close=bool(prim[2]))
                elif kind == "circle":
                    Line(circle=(ox + prim[1] * side, oy + prim[2] * side, prim[3] * side), width=lw)
                elif kind == "ellipse":
                    rx, ry = prim[3] * side, prim[4] * side
                    Line(
                        ellipse=(ox + prim[1] * side - rx, oy + prim[2] * side - ry, rx * 2, ry * 2),
                        width=lw,
                    )
                elif kind == "arc":
                    # Kivy measures circle angles clockwise from 12 o'clock.
                    a0 = 90 - prim[5]
                    a1 = 90 - prim[4]
                    Line(
                        circle=(ox + prim[1] * side, oy + prim[2] * side, prim[3] * side, a0, a1),
                        width=lw,
                        cap="round",
                    )
                elif kind == "rect":
                    rx, ry = ox + prim[1] * side, oy + prim[2] * side
                    rw, rh = prim[3] * side, prim[4] * side
                    RoundedRectangle(pos=(rx, ry), size=(rw, rh), radius=[prim[5] * side])
                elif kind == "dot":
                    r = max(prim[3] * side, lw * 0.6)
                    Ellipse(pos=(ox + prim[1] * side - r, oy + prim[2] * side - r), size=(r * 2, r * 2))


class ConvRow(ButtonBehavior, BoxLayout):
    """Plain-text conversation row in the drawer. Long press -> context menu."""

    title = StringProperty("")
    conv_id = StringProperty("")
    active = BooleanProperty(False)
    pinned = BooleanProperty(False)
    on_long_press = ObjectProperty(None, allownone=True)

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self._hold_event = None
        self._hold_uid = None
        self._long_fired = False

    def on_touch_down(self, touch):
        if self.collide_point(*touch.pos):
            self._long_fired = False
            self._hold_uid = touch.uid
            self._hold_event = Clock.schedule_once(lambda _dt, uid=touch.uid: self._fire_long(uid), 0.5)
        return super().on_touch_down(touch)

    def _fire_long(self, uid):
        self._hold_event = None
        if self._hold_uid != uid:
            return
        self._long_fired = True
        if callable(self.on_long_press):
            self.on_long_press(self)

    def on_touch_up(self, touch):
        if self._hold_uid == touch.uid:
            if self._hold_event is not None:
                self._hold_event.cancel()
                self._hold_event = None
            self._hold_uid = None
        return super().on_touch_up(touch)

    def on_touch_move(self, touch):
        # Dragging (scrolling the list) cancels the long press.
        if self._hold_uid == touch.uid and self._hold_event is not None:
            if abs(touch.dy) > dp(3) or abs(touch.dx) > dp(3):
                self._hold_event.cancel()
                self._hold_event = None
        return super().on_touch_move(touch)
