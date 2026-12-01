"""KV language layout for NEXUS UI — restored full layout with theme tiles."""

KV = r"""
#:import dp kivy.metrics.dp

<NexusButton@Button>:
    accent: False
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: app.c_text
    bold: True
    font_size: "13sp"
    padding: dp(12), dp(10)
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
            width: dp(1.1)

<NexusField@TextInput>:
    background_normal: ""
    background_active: ""
    background_color: app.c_panel
    foreground_color: app.c_text
    hint_text_color: app.c_hint
    cursor_color: app.c_cursor
    padding: dp(12), dp(12)
    font_size: "14sp"
    canvas.after:
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(10))
            width: dp(0.8)

<NexusSpinner@Spinner>:
    background_normal: ""
    background_color: app.c_card
    color: app.c_text
    font_size: "13sp"
    option_cls: "SpinnerOption"

<SpinnerOption>:
    background_normal: ""
    background_down: ""
    background_color: app.c_panel
    color: app.c_text
    height: dp(44)

<NexusPopup@Popup>:
    background: ""
    background_color: app.c_bg
    title_color: app.c_text
    separator_color: app.c_divider
    title_size: "16sp"

<SplashScreen>:
    name: "splash"
    BoxLayout:
        orientation: "vertical"
        padding: dp(28)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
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
            text: "NEXUS AI"
            font_size: "28sp"
            bold: True
            color: app.c_text
            size_hint_y: None
            height: dp(40)
        Label:
            text: "Asystent AI"
            font_size: "12sp"
            color: app.c_muted
            size_hint_y: None
            height: dp(22)
        Label:
            id: startup_error
            text: "Uruchamianie..."
            font_size: "10sp"
            color: app.c_hint
            size_hint_y: None
            height: dp(20)
        Widget:

<ChatEntry>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    spacing: dp(2)
    padding: dp(10), dp(8)
    canvas.before:
        Color:
            rgba: app.c_card if self.role == "assistant" else app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
        Color:
            rgba: app.c_assistant_bar if self.role == "assistant" else app.c_user_bar
        Rectangle:
            pos: self.x, self.y + dp(6)
            size: dp(3), self.height - dp(12)
    Label:
        text: "NEXUS" if root.role == "assistant" else "TY"
        size_hint_y: None
        height: dp(16)
        font_size: "10sp"
        bold: True
        color: app.c_accent_line if root.role == "assistant" else app.c_muted
        halign: "left"
        text_size: self.size
        padding: dp(8), 0
    Label:
        text: root.content
        size_hint_y: None
        height: self.texture_size[1] + dp(8)
        text_size: self.width - dp(16), None
        halign: "left"
        valign: "top"
        font_size: "14sp"
        color: app.c_text
        padding: dp(8), 0

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: dp(10), dp(8)
        spacing: dp(6)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(52)
            spacing: dp(6)
            NexusButton:
                text: "Rozmowy"
                size_hint_x: None
                width: dp(88)
                on_release: app.go_history()
            BoxLayout:
                orientation: "vertical"
                Label:
                    text: root.chat_title
                    font_size: "15sp"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "model: " + root.model_label
                    font_size: "10sp"
                    color: app.c_muted
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusButton:
                text: "+"
                size_hint_x: None
                width: dp(40)
                on_release: app.new_conversation()
            NexusButton:
                text: "Hub"
                size_hint_x: None
                width: dp(52)
                on_release: app.go_hub()
            NexusButton:
                text: "Ustawienia"
                size_hint_x: None
                width: dp(92)
                on_release: app.go_settings()
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.c_divider
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(10)
                padding: dp(2), dp(8)
        Label:
            id: status
            text: root.status_text
            size_hint_y: None
            height: dp(18) if root.status_text.strip() else dp(2)
            font_size: "10sp"
            color: app.c_muted
            halign: "left"
            text_size: self.size
        BoxLayout:
            id: attach_bar
            size_hint_y: None
            height: 0
            spacing: dp(4)
        BoxLayout:
            id: composer
            size_hint_y: None
            height: dp(60)
            spacing: dp(6)
            padding: dp(6), dp(6)
            canvas.before:
                Color:
                    rgba: app.c_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(16)]
                Color:
                    rgba: app.c_divider
                Line:
                    rounded_rectangle: (self.x, self.y, self.width, self.height, dp(16))
                    width: dp(0.9)
            NexusButton:
                text: "+"
                size_hint_x: None
                width: dp(42)
                on_release: app.open_plus_menu()
            ChatInput:
                id: message_input
                hint_text: "Napisz wiadomość..."
                size_hint_y: None
                height: dp(46)
                multiline: True
                do_wrap: True
                background_normal: ""
                background_active: ""
                background_color: (0, 0, 0, 0)
                foreground_color: app.c_text
                hint_text_color: app.c_hint
                cursor_color: app.c_cursor
                padding: dp(10), dp(12)
            NexusButton:
                text: "···"
                size_hint_x: None
                width: dp(42)
                on_release: app.open_message_menu()
            NexusButton:
                id: send_btn
                text: "Wyślij"
                accent: True
                size_hint_x: None
                width: dp(78)
                on_release: app.send_message()

<HistoryScreen>:
    name: "history"
    BoxLayout:
        orientation: "vertical"
        padding: dp(14)
        spacing: dp(8)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "Rozmowy"
                font_size: "18sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "Nowa"
                size_hint_x: None
                width: dp(72)
                accent: True
                on_release: app.new_conversation()
            NexusButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(72)
                on_release: app.go_chat()
        NexusField:
            id: search_field
            hint_text: "Szukaj w rozmowach..."
            multiline: False
            size_hint_y: None
            height: dp(44)
            on_text: app.refresh_history_list()
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                id: conversation_list
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)

<SettingsScreen>:
    name: "settings"
    BoxLayout:
        orientation: "vertical"
        padding: dp(14)
        spacing: dp(8)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "Ustawienia"
                font_size: "18sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(72)
                on_release: app.go_chat()
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(10)
                Label:
                    text: "WYGLĄD — MOTYW (natychmiast)"
                    size_hint_y: None
                    height: dp(22)
                    color: app.c_accent_line
                    bold: True
                    font_size: "11sp"
                GridLayout:
                    id: theme_tiles
                    cols: 1
                    size_hint_y: None
                    height: self.minimum_height
                    spacing: dp(6)
                    row_default_height: dp(52)
                    row_force_default: True
                Label:
                    text: "PROFIL"
                    size_hint_y: None
                    height: dp(20)
                    color: app.c_accent_line
                    bold: True
                    font_size: "11sp"
                NexusField:
                    id: assistant_name
                    hint_text: "Nazwa asystenta"
                    multiline: False
                    size_hint_y: None
                    height: dp(46)
                    on_text: app.autosave_profile_fields()
                Label:
                    text: "MODEL I ODPOWIEDZI"
                    size_hint_y: None
                    height: dp(20)
                    color: app.c_accent_line
                    bold: True
                    font_size: "11sp"
                NexusSpinner:
                    id: model_select
                    text: "Automatyczny (zalecany)"
                    values: ("Automatyczny (zalecany)",)
                    size_hint_y: None
                    height: dp(46)
                    on_text: app.autosave_from_spinners()
                NexusButton:
                    text: "Odśwież modele"
                    size_hint_y: None
                    height: dp(42)
                    on_release: app.refresh_available_models()
                NexusSpinner:
                    id: response_length
                    text: "Zwykła długość"
                    values: ("Krótka odpowiedź", "Zwykła długość", "Szczegółowa odpowiedź")
                    size_hint_y: None
                    height: dp(46)
                    on_text: app.autosave_from_spinners()
                NexusSpinner:
                    id: thinking_mode
                    text: "Tryb zwykły"
                    values: ("Tryb szybki", "Tryb zwykły", "Tryb intensywny")
                    size_hint_y: None
                    height: dp(46)
                    on_text: app.autosave_from_spinners()
                NexusSpinner:
                    id: multi_brain
                    text: "Wyłączone"
                    values: ("Wyłączone", "Włączone")
                    size_hint_y: None
                    height: dp(46)
                    on_text: app.autosave_from_spinners()
                Label:
                    text: "INSTRUKCJE I POŁĄCZENIE"
                    size_hint_y: None
                    height: dp(20)
                    color: app.c_accent_line
                    bold: True
                    font_size: "11sp"
                NexusField:
                    id: custom_instructions
                    hint_text: "Instrukcje własne"
                    multiline: True
                    size_hint_y: None
                    height: dp(90)
                    on_text: app.autosave_profile_fields()
                NexusField:
                    id: api_url
                    hint_text: "https://..."
                    multiline: False
                    size_hint_y: None
                    height: dp(46)
                NexusButton:
                    text: "Zapisz adres HTTPS i sprawdź"
                    accent: True
                    size_hint_y: None
                    height: dp(46)
                    on_release: app.save_connection_settings()
                NexusButton:
                    text: "Pamięć"
                    size_hint_y: None
                    height: dp(42)
                    on_release: app.open_memory_manager()
                NexusButton:
                    text: "Wyczyść aktywną rozmowę"
                    size_hint_y: None
                    height: dp(42)
                    on_release: app.confirm_clear_history()
                Widget:
                    size_hint_y: None
                    height: dp(28)

<HubScreen>:
    name: "hub"
    BoxLayout:
        orientation: "vertical"
        padding: dp(14)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(48)
            Label:
                text: "NEXUS Hub"
                font_size: "18sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(72)
                on_release: app.go_chat()
        Label:
            id: hub_body
            text: root.status_text
            color: app.c_muted
            font_size: "13sp"
            halign: "left"
            valign: "top"
            text_size: self.width, None
            size_hint_y: None
            height: self.texture_size[1] + dp(12)
        NexusButton:
            text: "Odśwież status"
            size_hint_y: None
            height: dp(44)
            on_release: app.refresh_hub_status()
        NexusButton:
            text: "Ustawienia"
            size_hint_y: None
            height: dp(44)
            on_release: app.go_settings()
        Widget:

<SettingsDrawer>:
    orientation: "vertical"
    canvas.before:
        Color:
            rgba: app.c_bg
        Rectangle:
            pos: self.pos
            size: self.size
    Label:
        text: "Użyj ekranu Ustawienia"
        color: app.c_muted
"""
