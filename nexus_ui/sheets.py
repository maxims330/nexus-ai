"""Compact v6 glass sheets (dialogs) whose height follows their content.

Every dialog used to be a fixed-ratio Popup (e.g. 40-75% of the screen) with
pill buttons squeezed at the bottom. ``open_sheet`` builds a card that is just
as tall as its content: optional message, optional body widgets and a stack of
full-width 48dp actions (primary violet gradient first, then glass outlines).
"""
from __future__ import annotations

from kivy.core.window import Window
from kivy.factory import Factory
from kivy.metrics import dp
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.label import Label

SHEET_MAX_WIDTH = 420  # dp
SHEET_SIDE_MARGIN = 20  # dp each side
ACTION_HEIGHT = 48  # dp, Material minimum touch target
# Popup chrome from Kivy's style.kv: GridLayout padding 12dp (x2) + 4dp separator.
_POPUP_CHROME = 12 * 2 + 4


def sheet_width() -> float:
    return min(Window.width - dp(SHEET_SIDE_MARGIN * 2), dp(SHEET_MAX_WIDTH))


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
        padding=(dp(8), dp(2), dp(8), dp(8)),
        spacing=dp(10),
    )
    content.bind(minimum_height=content.setter("height"))
    return content


def open_sheet(app, title, *, message=None, body=(), actions=(), title_color=None,
               auto_dismiss=True, open_now=True):
    """Build (and open) a compact sheet.

    ``actions``: iterable of ``(text, callback, kind)`` where kind is
    "primary", "secondary" or "danger". The sheet is dismissed before the
    callback runs. ``callback`` may be None (just close).
    Returns the Popup; ``popup.sheet_buttons`` lists the action buttons.
    """
    content = sheet_content()
    if message:
        content.add_widget(
            wrapped_label(message, color=app.c_muted, font_size="14sp", halign="center")
        )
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
    if actions:
        stack = BoxLayout(orientation="vertical", size_hint_y=None, spacing=dp(8))
        stack.bind(minimum_height=stack.setter("height"))
        if message or body:
            content.add_widget(BoxLayout(size_hint_y=None, height=dp(2)))
        for text, callback, kind in actions:
            button = Factory.SheetButton(text=text)
            button.kind = kind or "secondary"  # KV-declared property: set after init

            def _run(_btn, cb=callback):
                popup.dismiss()
                if cb is not None:
                    cb()

            button.bind(on_release=_run)
            stack.add_widget(button)
            buttons.append(button)
        content.add_widget(stack)
    popup.sheet_buttons = buttons
    fit_popup_to_content(popup, content)
    if open_now:
        popup.open()
    return popup
