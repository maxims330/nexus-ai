"""Quiet dialogs and action menus whose height follows their content.

Two shapes, both on a flat #15111D panel with a 1px white/6% edge:

* ``open_menu`` - ChatGPT-style action menu: full-width rows of a line icon and
  a left-aligned label, hairline separators, subtle pressed highlight, no
  buttons, borders or gradients. Destructive rows use soft red text.
* ``open_sheet`` - info / confirm dialog: plain left title, muted message,
  optional body, and text-style actions right-aligned at the bottom (muted
  "Zamknij"/"Anuluj", primary as a small flat #7B2CF5 pill or lavender text).
"""
from __future__ import annotations

from kivy.core.window import Window
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label
from kivy.uix.widget import Widget

SHEET_MAX_WIDTH = 400  # dp
SHEET_SIDE_MARGIN = 20  # dp each side
MENU_MAX_WIDTH = 320  # dp
ACTION_HEIGHT = 48  # dp, Material minimum touch target
# Popup chrome from Kivy's style.kv: GridLayout padding 12dp (x2) + 4dp separator.
_POPUP_CHROME = 12 * 2 + 4


def sheet_width() -> float:
    return min(Window.width - dp(SHEET_SIDE_MARGIN * 2), dp(SHEET_MAX_WIDTH))


def menu_width() -> float:
    return min(Window.width - dp(SHEET_SIDE_MARGIN * 2), dp(MENU_MAX_WIDTH))


def wrapped_label(text, *, color, font_size="14sp", halign="left", bold=False, markup=False):
    """A Label whose height follows its wrapped text."""
    label = Label(
        text=text,
        color=color,
        font_size=font_size,
        halign=halign,
        valign="top",
        bold=bold,
        markup=markup,
        size_hint_y=None,
    )
    label.bind(width=lambda w, width: setattr(w, "text_size", (width, None)))
    label.bind(texture_size=lambda w, ts: setattr(w, "height", ts[1]))
    return label


def _title_label(popup):
    grid = popup.children[0] if popup.children else None
    if grid is None:
        return None
    labels = [w for w in grid.children if isinstance(w, Label)]
    return labels[-1] if labels else None


def fit_popup_to_content(popup, content, max_ratio=0.86) -> None:
    """Keep ``popup.height`` equal to content + title + chrome (capped)."""

    def _fit(*_args):
        title = _title_label(popup)
        title_h = title.height if title is not None else dp(40)
        wanted = content.height + title_h + dp(_POPUP_CHROME)
        popup.height = min(wanted, Window.height * max_ratio)

    content.bind(height=_fit)
    title = _title_label(popup)
    if title is not None:
        title.bind(height=_fit)
    popup.bind(on_open=_fit)
    _fit()


def sheet_content() -> BoxLayout:
    content = BoxLayout(
        orientation="vertical",
        size_hint_y=None,
        padding=(dp(8), dp(0), dp(4), dp(0)),
        spacing=dp(10),
    )
    content.bind(minimum_height=content.setter("height"))
    return content


def action_bar(buttons) -> BoxLayout:
    """Right-aligned row of text-style actions (secondary first, primary last)."""
    bar = BoxLayout(size_hint_y=None, height=dp(ACTION_HEIGHT), spacing=dp(4))
    bar.add_widget(Widget())
    for button in buttons:
        bar.add_widget(button)
    return bar


def sheet_button(text, kind="secondary"):
    button = Factory.SheetButton(text=text)
    button.kind = kind  # KV-declared property: set after init
    return button


def open_sheet(app, title, *, message=None, body=(), actions=(), title_color=None,
               auto_dismiss=True, open_now=True):
    """Build (and open) a quiet dialog.

    ``actions``: iterable of ``(text, callback, kind)``; kind is "primary"
    (flat pill), "link" (lavender text), "secondary" (muted) or "danger"
    (soft red text). Give them in reading order (e.g. Anuluj, then Zapisz):
    up to two sit in one right-aligned row; more stack right-aligned.
    The dialog is dismissed before the callback runs (callback may be None).
    """
    content = sheet_content()
    if message:
        content.add_widget(wrapped_label(message, color=app.c_muted, font_size="14sp"))
    for widget in body:
        content.add_widget(widget)

    popup = Factory.NexusPopup(
        title=title,
        content=content,
        size_hint=(None, None),
        width=sheet_width(),
        height=dp(160),
        auto_dismiss=auto_dismiss,
    )
    if title_color is not None:
        popup.title_color = title_color

    buttons = []
    for text, callback, kind in actions:
        button = sheet_button(text, kind or "secondary")

        def _run(_btn, cb=callback):
            popup.dismiss()
            if cb is not None:
                cb()

        button.bind(on_release=_run)
        buttons.append(button)
    if buttons:
        if len(buttons) <= 2:
            content.add_widget(action_bar(buttons))
        else:
            stack = BoxLayout(orientation="vertical", size_hint_y=None, spacing=0)
            stack.bind(minimum_height=stack.setter("height"))
            for button in buttons:
                stack.add_widget(action_bar([button]))
            content.add_widget(stack)
    popup.sheet_buttons = buttons
    fit_popup_to_content(popup, content)
    if open_now:
        popup.open()
    return popup


def open_menu(app, rows, *, open_now=True):
    """ChatGPT-style action menu.

    ``rows``: iterable of ``(icon, label, callback, danger)``; icon is a
    nexus_ui.icons name. The menu closes before the callback runs.
    """
    box = BoxLayout(orientation="vertical", size_hint_y=None, padding=(0, dp(6)))
    box.bind(minimum_height=box.setter("height"))
    menu = Factory.NexusMenu(width=menu_width(), height=dp(120))
    rows = list(rows)
    menu.menu_rows = []
    for index, (icon, label, callback, danger) in enumerate(rows):
        if index:
            box.add_widget(Factory.Hairline())
        row = Factory.MenuRow()
        row.icon = icon
        row.text = label
        row.danger = bool(danger)

        def _run(_row, cb=callback):
            menu.dismiss()
            if cb is not None:
                cb()

        row.bind(on_release=_run)
        box.add_widget(row)
        menu.menu_rows.append(row)
    menu.add_widget(box)

    def _fit(*_a):
        menu.height = box.height

    box.bind(height=_fit)
    _fit()
    if open_now:
        menu.open()
    return menu
