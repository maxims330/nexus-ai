__version__ = "0.3.1"

# NEXUS 0.3.1: mint-first cyberpunk UI, left settings drawer, send guard, themes.

import json
import os
import threading
from pathlib import Path
from urllib.parse import urlsplit

import requests
from kivy.app import App
from kivy.animation import Animation
from kivy.core.window import Window
from kivy.clock import Clock
from kivy.lang import Builder
from kivy.metrics import dp
from kivy.properties import StringProperty, BooleanProperty, NumericProperty
from kivy.uix.boxlayout import BoxLayout
from kivy.uix.floatlayout import FloatLayout
from kivy.uix.label import Label
from kivy.uix.image import Image
from kivy.uix.textinput import TextInput
from kivy.uix.popup import Popup
from kivy.uix.screenmanager import ScreenManager, Screen
from kivy.uix.widget import Widget

# Paths set in NexusApp.build() when Kivy knows the private data dir on Android.
APP_DIR = None
SETTINGS_FILE = None
HISTORY_FILE = None
MEMORY_FILE = None

# Five full themes. Mint is default. Red only as optional accent in bloodline/ember.
THEMES = {
    "mint": {
        "label": "MINT",
        "bg": (0.04, 0.055, 0.065, 1),
        "panel": (0.045, 0.065, 0.078, 1),
        "card": (0.075, 0.105, 0.125, 1),
        "card_press": (0.11, 0.16, 0.18, 1),
        "accent": (0.09, 0.42, 0.39, 1),
        "accent_press": (0.12, 0.53, 0.48, 1),
        "accent_line": (0.36, 0.86, 0.76, 0.82),
        "text": (0.91, 0.96, 0.96, 1),
        "muted": (0.48, 0.72, 0.70, 1),
        "hint": (0.39, 0.49, 0.52, 1),
        "cursor": (0.42, 0.88, 0.78, 1),
        "user_bar": (0.34, 0.48, 0.51, 0.72),
        "assistant_bar": (0.34, 0.83, 0.73, 0.82),
        "divider": (0.20, 0.43, 0.43, 0.7),
        "splash_overlay": (1, 1, 1, 0.82),
        "chat_overlay": (1, 1, 1, 0.60),
    },
    "reactor": {
        "label": "REACTOR",
        "bg": (0.03, 0.05, 0.055, 1),
        "panel": (0.04, 0.07, 0.075, 1),
        "card": (0.06, 0.12, 0.13, 1),
        "card_press": (0.09, 0.18, 0.19, 1),
        "accent": (0.05, 0.48, 0.42, 1),
        "accent_press": (0.08, 0.58, 0.50, 1),
        "accent_line": (0.30, 0.95, 0.82, 0.9),
        "text": (0.93, 0.98, 0.97, 1),
        "muted": (0.40, 0.78, 0.72, 1),
        "hint": (0.35, 0.52, 0.50, 1),
        "cursor": (0.30, 0.95, 0.82, 1),
        "user_bar": (0.28, 0.45, 0.48, 0.75),
        "assistant_bar": (0.25, 0.90, 0.78, 0.88),
        "divider": (0.15, 0.50, 0.45, 0.75),
        "splash_overlay": (1, 1, 1, 0.78),
        "chat_overlay": (1, 1, 1, 0.55),
    },
    "obsidian": {
        "label": "OBSIDIAN",
        "bg": (0.02, 0.02, 0.025, 1),
        "panel": (0.05, 0.05, 0.06, 1),
        "card": (0.09, 0.09, 0.11, 1),
        "card_press": (0.14, 0.14, 0.16, 1),
        "accent": (0.22, 0.24, 0.28, 1),
        "accent_press": (0.30, 0.32, 0.36, 1),
        "accent_line": (0.55, 0.58, 0.62, 0.7),
        "text": (0.92, 0.92, 0.94, 1),
        "muted": (0.55, 0.56, 0.60, 1),
        "hint": (0.45, 0.46, 0.50, 1),
        "cursor": (0.75, 0.78, 0.82, 1),
        "user_bar": (0.40, 0.40, 0.45, 0.7),
        "assistant_bar": (0.55, 0.58, 0.62, 0.8),
        "divider": (0.25, 0.26, 0.30, 0.7),
        "splash_overlay": (1, 1, 1, 0.9),
        "chat_overlay": (1, 1, 1, 0.7),
    },
    "ember": {
        "label": "EMBER",
        "bg": (0.05, 0.03, 0.025, 1),
        "panel": (0.08, 0.05, 0.04, 1),
        "card": (0.14, 0.08, 0.06, 1),
        "card_press": (0.20, 0.12, 0.08, 1),
        "accent": (0.55, 0.28, 0.12, 1),
        "accent_press": (0.65, 0.35, 0.15, 1),
        "accent_line": (0.95, 0.55, 0.28, 0.85),
        "text": (0.96, 0.93, 0.90, 1),
        "muted": (0.78, 0.55, 0.40, 1),
        "hint": (0.55, 0.42, 0.35, 1),
        "cursor": (0.95, 0.60, 0.30, 1),
        "user_bar": (0.50, 0.35, 0.25, 0.72),
        "assistant_bar": (0.90, 0.50, 0.25, 0.82),
        "divider": (0.45, 0.28, 0.18, 0.7),
        "splash_overlay": (1, 1, 1, 0.85),
        "chat_overlay": (1, 1, 1, 0.6),
    },
    "bloodline": {
        "label": "BLOODLINE",
        "bg": (0.04, 0.02, 0.03, 1),
        "panel": (0.07, 0.04, 0.05, 1),
        "card": (0.12, 0.06, 0.08, 1),
        "card_press": (0.18, 0.09, 0.11, 1),
        "accent": (0.45, 0.08, 0.14, 1),
        "accent_press": (0.55, 0.12, 0.18, 1),
        "accent_line": (0.85, 0.22, 0.32, 0.85),
        "text": (0.95, 0.90, 0.92, 1),
        "muted": (0.72, 0.45, 0.50, 1),
        "hint": (0.50, 0.35, 0.40, 1),
        "cursor": (0.90, 0.30, 0.40, 1),
        "user_bar": (0.45, 0.25, 0.30, 0.72),
        "assistant_bar": (0.80, 0.20, 0.30, 0.82),
        "divider": (0.40, 0.15, 0.20, 0.7),
        "splash_overlay": (1, 1, 1, 0.85),
        "chat_overlay": (1, 1, 1, 0.6),
    },
}

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    "api_url": "https://nexus-ai-backend-4z66.onrender.com",
    "preferred_model": "auto",
    "response_length": "balanced",
    "theme": "mint",
}

KV = r"""
#:import dp kivy.metrics.dp

<NexusButton@Button>:
    accent: False
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: app.theme_color("text")
    bold: True
    font_size: "11sp"
    padding: dp(12), dp(10)
    canvas.before:
        Color:
            rgba: (app.theme_color("accent") if self.state == "normal" else app.theme_color("accent_press")) if self.accent else (app.theme_color("card") if self.state == "normal" else app.theme_color("card_press"))
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(11)]
    canvas.after:
        Color:
            rgba: app.theme_color("accent_line") if self.accent else app.theme_color("divider")
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(11))
            width: dp(0.8)

<NexusField@TextInput>:
    background_normal: ""
    background_active: ""
    background_color: app.theme_color("panel")
    foreground_color: app.theme_color("text")
    hint_text_color: app.theme_color("hint")
    cursor_color: app.theme_color("cursor")
    padding: dp(13), dp(13)
    font_size: "14sp"

<NexusSpinner@Spinner>:
    background_normal: ""
    background_color: app.theme_color("card")
    color: app.theme_color("text")
    font_size: "13sp"
    option_cls: "SpinnerOption"

<SplashScreen>:
    name: "splash"
    BoxLayout:
        orientation: "vertical"
        padding: dp(32)
        spacing: dp(12)
        canvas.before:
            Color:
                rgba: app.theme_color("bg")
            Rectangle:
                pos: self.pos
                size: self.size
            Color:
                rgba: app.theme_color("splash_overlay")
            Rectangle:
                source: "assets/nexus_background.png"
                pos: self.pos
                size: self.size
        Widget:
        Image:
            source: "assets/nexus_icon.png"
            size_hint: None, None
            size: dp(128), dp(128)
            pos_hint: {"center_x": 0.5}
            allow_stretch: True
            keep_ratio: True
        Label:
            text: "N E X U S"
            font_size: "28sp"
            bold: True
            color: app.theme_color("text")
            size_hint_y: None
            height: dp(44)
        BoxLayout:
            size_hint_y: None
            height: dp(2)
            padding: dp(48), 0
            canvas:
                Color:
                    rgba: app.theme_color("accent_line")
                Rectangle:
                    pos: self.x + dp(48), self.y
                    size: self.width - dp(96), dp(1)
        Label:
            text: "TWÓJ OSOBISTY ASYSTENT"
            font_size: "10sp"
            color: app.theme_color("muted")
            size_hint_y: None
            height: dp(24)
        Label:
            text: "ładowanie..."
            font_size: "10sp"
            color: app.theme_color("hint")
            size_hint_y: None
            height: dp(20)
        Widget:

<ChatEntry>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    spacing: dp(5)
    padding: dp(8), dp(5)
    canvas.before:
        Color:
            rgba: app.theme_color("assistant_bar") if self.role == "assistant" else app.theme_color("user_bar")
        Rectangle:
            pos: self.x, self.y + dp(4)
            size: dp(2), self.height - dp(8)
    Label:
        id: speaker
        text: "NEXUS" if root.role == "assistant" else "TY"
        size_hint_y: None
        height: dp(14)
        font_size: "9sp"
        bold: True
        color: app.theme_color("accent_line") if root.role == "assistant" else app.theme_color("muted")
        halign: "left"
        text_size: self.size
    Label:
        id: body
        text: root.content
        size_hint_y: None
        height: self.texture_size[1] + dp(3)
        text_size: self.width, None
        halign: "left"
        valign: "top"
        font_size: "14sp"
        color: app.theme_color("text")
        markup: False

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: dp(17), dp(12)
        spacing: dp(9)
        canvas.before:
            Color:
                rgba: app.theme_color("bg")
            Rectangle:
                pos: self.pos
                size: self.size
            Color:
                rgba: app.theme_color("chat_overlay")
            Rectangle:
                source: "assets/nexus_background.png"
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(62)
            spacing: dp(10)
            NexusButton:
                text: "≡"
                size_hint_x: None
                width: dp(44)
                on_release: app.open_settings_drawer()
            Image:
                source: "assets/nexus_icon.png"
                size_hint_x: None
                width: dp(46)
                allow_stretch: True
                keep_ratio: True
            BoxLayout:
                orientation: "vertical"
                spacing: dp(1)
                Label:
                    text: "NEXUS"
                    font_size: "22sp"
                    bold: True
                    color: app.theme_color("text")
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "ASYSTENT"
                    font_size: "9sp"
                    color: app.theme_color("muted")
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusButton:
                text: "MOTYW"
                size_hint_x: None
                width: dp(72)
                on_release: app.cycle_theme()
        BoxLayout:
            size_hint_y: None
            height: dp(1)
            canvas:
                Color:
                    rgba: app.theme_color("divider")
                Rectangle:
                    pos: self.pos
                    size: self.size
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(2)
            scroll_type: ["bars", "content"]
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(13)
                padding: dp(2), dp(12)
        Label:
            id: status
            text: root.status_text
            size_hint_y: None
            height: dp(18) if root.status_text.strip() else dp(2)
            font_size: "10sp"
            color: app.theme_color("muted")
            halign: "left"
            text_size: self.size
        BoxLayout:
            id: composer
            size_hint_y: None
            height: dp(60)
            spacing: dp(8)
            padding: dp(7), dp(7)
            canvas.before:
                Color:
                    rgba: app.theme_color("panel")
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(15)]
            canvas.after:
                Color:
                    rgba: app.theme_color("divider")
                Line:
                    rounded_rectangle: (self.x, self.y, self.width, self.height, dp(15))
                    width: dp(0.8)
            ChatInput:
                id: message_input
                hint_text: "Napisz wiadomość..."
                size_hint_y: None
                height: dp(44)
                multiline: True
                do_wrap: True
                scroll_x: 0
                background_normal: ""
                background_active: ""
                background_color: (0, 0, 0, 0)
                foreground_color: app.theme_color("text")
                hint_text_color: app.theme_color("hint")
                cursor_color: app.theme_color("cursor")
                padding: dp(11), dp(10)
            NexusButton:
                id: send_btn
                text: "WYŚLIJ"
                accent: True
                size_hint_x: None
                width: dp(82)
                disabled: False
                on_release: app.send_message()

<SettingsDrawer>:
    size_hint_x: None
    width: min(dp(320), root.parent.width * 0.88 if root.parent else dp(320))
    canvas.before:
        Color:
            rgba: app.theme_color("bg")
        Rectangle:
            pos: self.pos
            size: self.size
        Color:
            rgba: app.theme_color("chat_overlay")
        Rectangle:
            source: "assets/nexus_background.png"
            pos: self.pos
            size: self.size
    ScrollView:
        do_scroll_x: False
        bar_width: dp(2)
        BoxLayout:
            orientation: "vertical"
            size_hint_y: None
            height: self.minimum_height
            padding: dp(16), dp(18)
            spacing: dp(10)
            BoxLayout:
                size_hint_y: None
                height: dp(48)
                spacing: dp(8)
                Label:
                    text: "USTAWIENIA"
                    font_size: "20sp"
                    bold: True
                    color: app.theme_color("text")
                    halign: "left"
                    text_size: self.size
                NexusButton:
                    text: "✕"
