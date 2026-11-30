"""KV language layout for NEXUS UI 0.5."""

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
    padding: dp(12), dp(10)
    canvas.before:
        Color:
            rgba: (app.c_accent if self.state == "normal" else app.c_accent_press) if self.accent else (app.c_card if self.state == "normal" else app.c_card_press)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
    canvas.after:
        Color:
            rgba: app.c_accent_line if self.accent else app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(12))
            width: dp(0.9)

<NexusField@TextInput>:
    background_normal: ""
    background_active: ""
    background_color: app.c_panel
    foreground_color: app.c_text
    hint_text_color: app.c_hint
    cursor_color: app.c_cursor
    padding: dp(12), dp(12)
    font_size: "14sp"

<NexusSpinner@Spinner>:
    background_normal: ""
    background_color: app.c_card
    color: app.c_text
    font_size: "13sp"
    option_cls: "SpinnerOption"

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
            size: dp(132), dp(132)
            pos_hint: {"center_x": 0.5}
            allow_stretch: True
            keep_ratio: True
        Label:
            text: "N E X U S"
            font_size: "30sp"
            bold: True
            color: app.c_text
            size_hint_y: None
            height: dp(44)
        Label:
            text: "OSOBISTY ASYSTENT AI"
            font_size: "11sp"
            color: app.c_muted
            size_hint_y: None
            height: dp(24)
        Label:
            text: "Uruchamianie..."
            font_size: "10sp"
            color: app.c_hint
            size_hint_y: None
            height: dp(22)
        Widget:

<ChatEntry>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    spacing: dp(4)
    padding: dp(8), dp(6)
    canvas.before:
        Color:
            rgba: app.c_assistant_bar if self.role == "assistant" else app.c_user_bar
        Rectangle:
            pos: self.x, self.y + dp(4)
            size: dp(2), self.height - dp(8)
    Label:
        text: "NEXUS" if root.role == "assistant" else "TY"
        size_hint_y: None
        height: dp(14)
        font_size: "9sp"
        bold: True
        color: app.c_accent_line if root.role == "assistant" else app.c_muted
        halign: "left"
        text_size: self.size
    Label:
        text: root.content
        size_hint_y: None
        height: self.texture_size[1] + dp(4)
        text_size: self.width, None
        halign: "left"
        valign: "top"
        font_size: "14sp"
        color: app.c_text

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: dp(12), dp(8)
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
                text: "ROZMOWY"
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
                width: dp(42)
                on_release: app.new_conversation()
            NexusButton:
                text: "HUB"
                size_hint_x: None
                width: dp(52)
                on_release: app.go_hub()
            NexusButton:
                text: "SET"
                size_hint_x: None
                width: dp(52)
                on_release: app.go_settings()
        ScrollView:
            id: scroll
            do_scroll_x: False
            bar_width: dp(2)
            BoxLayout:
                id: messages
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(12)
                padding: dp(2), dp(10)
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
            height: dp(58)
            spacing: dp(6)
            padding: dp(6), dp(6)
            canvas.before:
                Color:
                    rgba: app.c_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(14)]
            NexusButton:
                text: "+"
                size_hint_x: None
                width: dp(40)
                on_release: app.open_plus_menu()
            ChatInput:
                id: message_input
                hint_text: "Napisz wiadomosc..."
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
                padding: dp(10), dp(10)
            NexusButton:
                text: "..."
                size_hint_x: None
                width: dp(40)
                on_release: app.open_message_menu()
            NexusButton:
                id: send_btn
                text: "WYSLIJ"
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
                text: "ROZMOWY"
                font_size: "18sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "NOWA"
                size_hint_x: None
                width: dp(80)
                accent: True
                on_release: app.new_conversation()
            NexusButton:
                text: "WROC"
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
                text: "USTAWIENIA"
                font_size: "18sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "WROC"
                size_hint_x: None
                width: dp(72)
                on_release: app.go_chat()
        ScrollView:
            do_scroll_x: False
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                Label:
                    text: "PROFIL I MOTYW"
                    size_hint_y: None
                    height: dp(20)
                    color: app.c_accent_line
                    bold: True
                NexusField:
                    id: assistant_name
                    hint_text: "Nazwa asystenta"
                    multiline: False
                    size_hint_y: None
                    height: dp(46)
                NexusSpinner:
                    id: theme_select
                    text: "MINT"
                    values: ("MINT", "REACTOR", "OBSIDIAN", "EMBER", "PHANTOM")
                    size_hint_y: None
                    height: dp(46)
                Label:
                    text: "MODEL I MYSLENIE"
                    size_hint_y: None
                    height: dp(20)
                    color: app.c_accent_line
                    bold: True
                NexusSpinner:
                    id: model_select
                    text: "Automatyczny (zalecany)"
                    values: ("Automatyczny (zalecany)",)
                    size_hint_y: None
                    height: dp(46)
                NexusButton:
                    text: "ODSWIEZ MODELE Z BACKENDU"
                    size_hint_y: None
                    height: dp(42)
                    on_release: app.refresh_available_models()
                NexusSpinner:
                    id: response_length
                    text: "Standardowa"
                    values: ("Krotka", "Standardowa", "Rozwinieta")
                    size_hint_y: None
                    height: dp(46)
                NexusSpinner:
                    id: thinking_mode
                    text: "Standardowy"
                    values: ("Szybki", "Standardowy", "Intensywny")
                    size_hint_y: None
                    height: dp(46)
                NexusSpinner:
                    id: multi_brain
                    text: "Wylaczone"
                    values: ("Wylaczone", "Wlaczone")
                    size_hint_y: None
                    height: dp(46)
                Label:
                    text: "INSTRUKCJE I HTTPS"
                    size_hint_y: None
                    height: dp(20)
                    color: app.c_accent_line
                    bold: True
                NexusField:
                    id: custom_instructions
                    hint_text: "Instrukcje wlasne"
                    multiline: True
                    size_hint_y: None
                    height: dp(90)
                NexusField:
                    id: api_url
                    hint_text: "https://..."
                    multiline: False
                    size_hint_y: None
                    height: dp(46)
                NexusButton:
                    text: "SPRAWDZ POLACZENIE"
                    size_hint_y: None
                    height: dp(42)
                    on_release: app.probe_backend()
                NexusButton:
                    text: "ZAPISZ"
                    accent: True
                    size_hint_y: None
                    height: dp(48)
                    on_release: app.save_settings_screen()
                NexusButton:
                    text: "PAMIEC"
                    size_hint_y: None
                    height: dp(42)
                    on_release: app.open_memory_manager()
                NexusButton:
                    text: "WYCZYSC AKTYWNA ROZMOWE"
                    size_hint_y: None
                    height: dp(42)
                    on_release: app.confirm_clear_history()
                Widget:
                    size_hint_y: None
                    height: dp(24)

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
                text: "NEXUS HUB"
                font_size: "18sp"
                bold: True
                color: app.c_text
                halign: "left"
                text_size: self.size
            NexusButton:
                text: "WROC"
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
        Label:
            text: "Integracje zewnetrzne (GitHub, obraz, glos, Code Lab) wymagaja kluczy API / OAuth i osobnych endpointow. Hub pokazuje realny stan lokalny i ostatni raport modeli."
            color: app.c_hint
            font_size: "11sp"
            halign: "left"
            text_size: self.width, None
            size_hint_y: None
            height: self.texture_size[1] + dp(8)
        NexusButton:
            text: "ODSWIEZ STATUS"
            size_hint_y: None
            height: dp(44)
            on_release: app.refresh_hub_status()
        NexusButton:
            text: "USTAWIENIA"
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
        text: "Uzyj ekranu USTAWIENIA (SET)"
        color: app.c_muted
"""
