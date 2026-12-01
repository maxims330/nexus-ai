"""KV language layout for NEXUS UI 0.5.2 — full visual overhaul."""

KV = r"""
#:import dp kivy.metrics.dp

<NexusButton@Button>:
    accent: False
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: app.c_text
    bold: True
    font_size: "12sp"
    padding: dp(14), dp(10)
    canvas.before:
        Color:
            rgba: (app.c_accent if self.state == "normal" else app.c_accent_press) if self.accent else (app.c_card if self.state == "normal" else app.c_card_press)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
    canvas.after:
        Color:
            rgba: app.c_accent_line if self.accent else app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(14))
            width: dp(1.0)

<NexusIconButton@Button>:
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: app.c_text
    bold: True
    font_size: "14sp"
    size_hint: None, None
    size: dp(40), dp(40)
    canvas.before:
        Color:
            rgba: app.c_card if self.state == "normal" else app.c_card_press
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
    canvas.after:
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(12))
            width: dp(0.8)

<NexusField@TextInput>:
    background_normal: ""
    background_active: ""
    background_color: (0, 0, 0, 0)
    foreground_color: app.c_text
    hint_text_color: app.c_hint
    cursor_color: app.c_cursor
    padding: dp(14), dp(12)
    font_size: "14sp"
    canvas.before:
        Color:
            rgba: app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(12))
            width: dp(0.8)

<NexusPopup@Popup>:
    background_color: app.c_panel
    title_color: app.c_text
    separator_color: app.c_accent_line
    title_size: "15sp"

<NexusSpinner@Spinner>:
    background_normal: ""
    background_color: (0, 0, 0, 0)
    color: app.c_text
    font_size: "13sp"
    option_cls: "SpinnerOption"
    canvas.before:
        Color:
            rgba: app.c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(12))
            width: dp(0.8)

<SpinnerOption>:
    background_normal: ""
    background_color: app.c_panel
    color: app.c_text
    font_size: "13sp"
    height: dp(44)

<SectionHeader@Label>:
    size_hint_y: None
    height: dp(28)
    font_size: "11sp"
    bold: True
    color: app.c_accent_line
    halign: "left"
    valign: "middle"
    text_size: self.size
    padding: dp(4), 0

<CardBox@BoxLayout>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(14), dp(12)
    spacing: dp(8)
    canvas.before:
        Color:
            rgba: app.c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(16)]
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(16))
            width: dp(0.9)

<SplashScreen>:
    name: "splash"
    BoxLayout:
        orientation: "vertical"
        padding: dp(32)
        spacing: dp(8)
        canvas.before:
            Color:
                rgba: (1, 1, 1, 1)
            Rectangle:
                pos: self.pos
                size: self.size
                source: "assets/nexus_background.png"
        Widget:
        Image:
            source: "assets/nexus_icon.png"
            size_hint: None, None
            size: dp(120), dp(120)
            pos_hint: {"center_x": 0.5}
            allow_stretch: True
            keep_ratio: True
        Label:
            text: "NEXUS"
            font_size: "32sp"
            bold: True
            color: app.c_accent_line
            size_hint_y: None
            height: dp(42)
        Label:
            text: "OSOBISTY ASYSTENT AI"
            font_size: "11sp"
            color: app.c_muted
            size_hint_y: None
            height: dp(22)
        Label:
            text: "Uruchamianie..."
            font_size: "10sp"
            color: app.c_hint
            size_hint_y: None
            height: dp(20)
        Widget:
            size_hint_y: 0.35

<ChatEntry>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    spacing: dp(2)
    padding: dp(4), dp(2)
    BoxLayout:
        orientation: "vertical"
        size_hint_y: None
        height: self.minimum_height
        size_hint_x: 0.92 if root.role == "assistant" else 0.88
        pos_hint: {"x": 0} if root.role == "assistant" else {"right": 1}
        padding: dp(12), dp(10)
        spacing: dp(4)
        canvas.before:
            Color:
                rgba: app.c_card if root.role == "assistant" else app.c_accent
            RoundedRectangle:
                pos: self.pos
                size: self.size
                radius: [dp(16), dp(16), dp(16), dp(4)] if root.role == "assistant" else [dp(16), dp(16), dp(4), dp(16)]
            Color:
                rgba: app.c_assistant_bar if root.role == "assistant" else app.c_accent_line
            RoundedRectangle:
                pos: (self.x, self.y + dp(6)) if root.role == "assistant" else (self.right - dp(3), self.y + dp(6))
                size: (dp(3), self.height - dp(12)) if root.role == "assistant" else (dp(3), self.height - dp(12))
                radius: [dp(2)]
        Label:
            text: "NEXUS" if root.role == "assistant" else "TY"
            size_hint_y: None
            height: dp(14)
            font_size: "9sp"
            bold: True
            color: app.c_accent_line if root.role == "assistant" else (0.92, 0.98, 0.96, 0.95)
            halign: "left"
            text_size: self.size
        Label:
            text: root.content
            size_hint_y: None
            height: self.texture_size[1] + dp(2)
            text_size: self.width, None
            halign: "left"
            valign: "top"
            font_size: "14sp"
            color: app.c_text if root.role == "assistant" else (0.95, 0.99, 0.97, 1)

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: 0
        spacing: 0
        canvas.before:
            Color:
                rgba: (1, 1, 1, 1)
            Rectangle:
                pos: self.pos
                size: self.size
                source: "assets/nexus_background.png"
        BoxLayout:
            size_hint_y: None
            height: dp(56)
            padding: dp(10), dp(8)
            spacing: dp(6)
            canvas.before:
                Color:
                    rgba: app.c_panel
                Rectangle:
                    pos: self.pos
                    size: self.size
                Color:
                    rgba: app.c_divider
                Line:
                    points: [self.x, self.y, self.right, self.y]
                    width: dp(1)
            NexusIconButton:
                text: "≡"
                on_release: app.go_history()
            BoxLayout:
                orientation: "vertical"
                padding: dp(2), 0
                Label:
                    text: root.chat_title
                    font_size: "15sp"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "model · " + root.model_label
                    font_size: "10sp"
                    color: app.c_muted
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusIconButton:
                text: "+"
                on_release: app.new_conversation()
            NexusIconButton:
                text: "◈"
                on_release: app.go_hub()
            NexusIconButton:
                text: "⚙"
                on_release: app.go_settings()
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.c_accent_line
            bar_inactive_color: app.c_divider
            scroll_type: ["bars", "content"]
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(10)
                padding: dp(12), dp(14)
        Label:
            id: status
            text: root.status_text
            size_hint_y: None
            height: dp(18) if root.status_text.strip() else dp(0)
            font_size: "10sp"
            color: app.c_muted
            halign: "left"
            padding: dp(14), 0
            text_size: self.size
        BoxLayout:
            id: attach_bar
            size_hint_y: None
            height: 0
            padding: dp(12), 0
            spacing: dp(4)
        BoxLayout:
            id: composer
            size_hint_y: None
            height: dp(64)
            padding: dp(10), dp(8)
            spacing: dp(8)
            canvas.before:
                Color:
                    rgba: app.c_panel
                Rectangle:
                    pos: self.pos
                    size: self.size
                Color:
                    rgba: app.c_divider
                Line:
                    points: [self.x, self.top, self.right, self.top]
                    width: dp(1)
            NexusIconButton:
                text: "+"
                on_release: app.open_plus_menu()
            ChatInput:
                id: message_input
                hint_text: "Napisz wiadomość..."
                size_hint_y: None
                height: dp(44)
                multiline: True
                do_wrap: True
                background_normal: ""
                background_active: ""
                background_color: (0, 0, 0, 0)
                foreground_color: app.c_text
                hint_text_color: app.c_hint
                cursor_color: app.c_cursor
                padding: dp(12), dp(10)
                canvas.before:
                    Color:
                        rgba: app.c_bg
                    RoundedRectangle:
                        pos: self.pos
                        size: self.size
                        radius: [dp(14)]
                    Color:
                        rgba: app.c_divider
                    Line:
                        rounded_rectangle: (self.x, self.y, self.width, self.height, dp(14))
                        width: dp(0.8)
            NexusIconButton:
                text: "⋯"
                on_release: app.open_message_menu()
            NexusButton:
                id: send_btn
                text: "WYŚLIJ"
                accent: True
                size_hint_x: None
                width: dp(86)
                on_release: app.send_message()

<HistoryScreen>:
    name: "history"
    BoxLayout:
        orientation: "vertical"
        padding: dp(14), dp(12)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: (1, 1, 1, 1)
            Rectangle:
                pos: self.pos
                size: self.size
                source: "assets/nexus_background.png"
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            spacing: dp(8)
            Label:
                text: "ROZMOWY"
                font_size: "20sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "NOWA"
                size_hint_x: None
                width: dp(84)
                accent: True
                on_release: app.new_conversation()
            NexusButton:
                text: "WSTECZ"
                size_hint_x: None
                width: dp(80)
                on_release: app.go_chat()
        NexusField:
            id: search_field
            hint_text: "Szukaj w rozmowach..."
            multiline: False
            size_hint_y: None
            height: dp(46)
            on_text: app.refresh_history_list()
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.c_accent_line
            BoxLayout:
                id: conversation_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(10)
                padding: 0, dp(4)

<SettingsScreen>:
    name: "settings"
    BoxLayout:
        orientation: "vertical"
        padding: dp(14), dp(10)
        spacing: dp(8)
        canvas.before:
            Color:
                rgba: (1, 1, 1, 1)
            Rectangle:
                pos: self.pos
                size: self.size
                source: "assets/nexus_background.png"
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "USTAWIENIA"
                font_size: "20sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "WSTECZ"
                size_hint_x: None
                width: dp(80)
                on_release: app.go_chat()
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.c_accent_line
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(12)
                padding: 0, dp(4)
                SectionHeader:
                    text: "WYGLĄD I MOTYW"
                CardBox:
                    NexusField:
                        id: assistant_name
                        hint_text: "Nazwa asystenta"
                        multiline: False
                        size_hint_y: None
                        height: dp(46)
                    NexusSpinner:
                        id: theme_select
                        text: "NEXUS RED"
                        values: ("NEXUS RED", "REACTOR", "OBSIDIAN", "EMBER", "PHANTOM")
                        size_hint_y: None
                        height: dp(46)
                SectionHeader:
                    text: "MODEL AI"
                CardBox:
                    NexusSpinner:
                        id: model_select
                        text: "Automatyczny (zalecany)"
                        values: ("Automatyczny (zalecany)",)
                        size_hint_y: None
                        height: dp(46)
                    NexusButton:
                        text: "ODŚWIEŻ MODELE"
                        size_hint_y: None
                        height: dp(42)
                        on_release: app.refresh_available_models()
                SectionHeader:
                    text: "STYL ODPOWIEDZI"
                CardBox:
                    NexusSpinner:
                        id: response_length
                        text: "Zwykła długość"
                        values: ("Krótka odpowiedź", "Zwykła długość", "Szczegółowa odpowiedź")
                        size_hint_y: None
                        height: dp(46)
                    NexusSpinner:
                        id: thinking_mode
                        text: "Tryb zwykły"
                        values: ("Tryb szybki", "Tryb zwykły", "Tryb intensywny")
                        size_hint_y: None
                        height: dp(46)
                    NexusSpinner:
                        id: multi_brain
                        text: "Wyłączone"
                        values: ("Wyłączone", "Włączone")
                        size_hint_y: None
                        height: dp(46)
                SectionHeader:
                    text: "PERSONALIZACJA"
                CardBox:
                    NexusField:
                        id: custom_instructions
                        hint_text: "Instrukcje własne (opcjonalne)"
                        multiline: True
                        size_hint_y: None
                        height: dp(96)
                SectionHeader:
                    text: "PAMIĘĆ"
                CardBox:
                    NexusButton:
                        text: "ZARZĄDZAJ PAMIĘCIĄ"
                        size_hint_y: None
                        height: dp(44)
                        on_release: app.open_memory_manager()
                    NexusButton:
                        text: "WYCZYŚĆ AKTYWNĄ ROZMOWĘ"
                        size_hint_y: None
                        height: dp(44)
                        on_release: app.confirm_clear_history()
                SectionHeader:
                    text: "POŁĄCZENIE I API"
                CardBox:
                    NexusField:
                        id: api_url
                        hint_text: "https://..."
                        multiline: False
                        size_hint_y: None
                        height: dp(46)
                    NexusButton:
                        text: "SPRAWDŹ POŁĄCZENIE"
                        size_hint_y: None
                        height: dp(42)
                        on_release: app.probe_backend()
                SectionHeader:
                    text: "INFORMACJE O APLIKACJI"
                CardBox:
                    Label:
                        text: "NEXUS AI 0.5.2  ·  lokalny interfejs mobilny"
                        size_hint_y: None
                        height: dp(28)
                        font_size: "12sp"
                        color: app.c_muted
                        halign: "left"
                        text_size: self.size
                NexusButton:
                    text: "ZAPISZ USTAWIENIA"
                    accent: True
                    size_hint_y: None
                    height: dp(52)
                    on_release: app.save_settings_screen()
                Widget:
                    size_hint_y: None
                    height: dp(20)

<HubScreen>:
    name: "hub"
    BoxLayout:
        orientation: "vertical"
        padding: dp(14), dp(12)
        spacing: dp(12)
        canvas.before:
            Color:
                rgba: (1, 1, 1, 1)
            Rectangle:
                pos: self.pos
                size: self.size
                source: "assets/nexus_background.png"
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "NEXUS HUB"
                font_size: "20sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "WSTECZ"
                size_hint_x: None
                width: dp(80)
                on_release: app.go_chat()
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(12)
                CardBox:
                    Label:
                        text: "STATUS SYSTEMU"
                        size_hint_y: None
                        height: dp(22)
                        font_size: "12sp"
                        bold: True
                        color: app.c_accent_line
                        halign: "left"
                        text_size: self.size
                    Label:
                        id: hub_body
                        text: root.status_text
                        color: app.c_text
                        font_size: "13sp"
                        halign: "left"
                        valign: "top"
                        text_size: self.width, None
                        size_hint_y: None
                        height: self.texture_size[1] + dp(8)
                CardBox:
                    Label:
                        text: "UWAGA"
                        size_hint_y: None
                        height: dp(20)
                        font_size: "11sp"
                        bold: True
                        color: app.c_muted
                        halign: "left"
                        text_size: self.size
                    Label:
                        text: "Integracje zewnętrzne (GitHub, obraz, głos, Code Lab) wymagają kluczy API / OAuth i osobnych endpointów. Hub pokazuje realny stan lokalny oraz ostatni raport modeli."
                        color: app.c_hint
                        font_size: "12sp"
                        halign: "left"
                        text_size: self.width, None
                        size_hint_y: None
                        height: self.texture_size[1] + dp(6)
                NexusButton:
                    text: "ODŚWIEŻ STATUS"
                    size_hint_y: None
                    height: dp(48)
                    on_release: app.refresh_hub_status()
                NexusButton:
                    text: "USTAWIENIA"
                    size_hint_y: None
                    height: dp(48)
                    on_release: app.go_settings()
                Widget:
                    size_hint_y: None
                    height: dp(16)

<SettingsDrawer>:
    orientation: "vertical"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: "Użyj ekranu USTAWIENIA"
        color: app.c_muted
"""
