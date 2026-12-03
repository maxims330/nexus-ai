"""NEXUS AI — polished mobile-first interface."""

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
    padding: dp(14), dp(10)
    canvas.before:
        Color:
            rgba: (app.c_accent if self.state == "normal" else app.c_accent_press) if self.accent else (app.c_card if self.state == "normal" else app.c_card_press)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(16)]
    canvas.after:
        Color:
            rgba: app.c_accent_line if self.accent else app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(16))
            width: dp(1.0)

<NexusField@TextInput>:
    background_normal: ""
    background_active: ""
    background_color: app.c_panel
    foreground_color: app.c_text
    hint_text_color: app.c_hint
    cursor_color: app.c_cursor
    padding: dp(14), dp(12)
    font_size: "14sp"
    selection_color: app.c_accent
    canvas.before:
        Color:
            rgba: app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
    canvas.after:
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(14))
            width: dp(0.9)

<NexusSpinner@Spinner>:
    background_normal: ""
    background_color: app.c_card
    color: app.c_text
    font_size: "13sp"
    option_cls: "SpinnerOption"
    size_hint_y: None
    height: dp(48)

<SpinnerOption>:
    background_normal: ""
    background_down: ""
    background_color: app.c_panel
    color: app.c_text
    height: dp(46)

<NexusPopup@Popup>:
    background: ""
    background_color: app.c_panel
    title_color: app.c_text
    separator_color: app.c_divider
    title_size: "16sp"

<NexusSectionLabel@Label>:
    size_hint_y: None
    height: dp(24)
    color: app.c_accent_line
    bold: True
    font_size: "11sp"
    halign: "left"
    valign: "middle"
    text_size: self.size

<NexusCaption@Label>:
    size_hint_y: None
    height: dp(32)
    color: app.c_muted
    font_size: "11sp"
    halign: "left"
    valign: "middle"
    text_size: self.width, None

<NexusSettingsCard@BoxLayout>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(14)
    spacing: dp(8)
    canvas.before:
        Color:
            rgba: app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]
    canvas.after:
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(18))
            width: dp(0.8)

<SplashScreen>:
    name: "splash"
    BoxLayout:
        orientation: "vertical"
        padding: dp(28)
        spacing: dp(12)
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
            size: dp(112), dp(112)
            pos_hint: {"center_x": 0.5}
            allow_stretch: True
            keep_ratio: True
        Label:
            text: "NEXUS"
            font_size: "30sp"
            bold: True
            color: app.c_text
            size_hint_y: None
            height: dp(42)
        Label:
            text: "TWÓJ ASYSTENT AI"
            font_size: "11sp"
            bold: True
            color: app.c_accent_line
            size_hint_y: None
            height: dp(22)
        Label:
            id: startup_error
            text: "Uruchamiam..."
            font_size: "11sp"
            color: app.c_muted
            size_hint_y: None
            height: dp(22)
        Widget:

<ChatEntry>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    spacing: dp(6)
    padding: dp(14), dp(12)
    canvas.before:
        Color:
            rgba: app.c_card if root.role == "assistant" else app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(18)]
        Color:
            rgba: app.c_assistant_bar if root.role == "assistant" else app.c_user_bar
        RoundedRectangle:
            pos: (self.x + dp(1), self.y + dp(9))
            size: (dp(3), max(dp(6), self.height - dp(18)))
            radius: [dp(2)]
    Label:
        text: "NEXUS" if root.role == "assistant" else "TY"
        size_hint_y: None
        height: dp(15)
        font_size: "10sp"
        bold: True
        color: app.c_accent_line if root.role == "assistant" else app.c_muted
        halign: "left"
        text_size: self.size
        padding: dp(8), 0
    Label:
        text: root.content
        size_hint_y: None
        height: self.texture_size[1] + dp(12)
        text_size: self.width - dp(24), None
        halign: "left"
        valign: "top"
        font_size: "15sp"
        color: app.c_text
        padding: dp(8), 0

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        padding: dp(12), dp(10)
        spacing: dp(8)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size

        BoxLayout:
            size_hint_y: None
            height: dp(62)
            spacing: dp(9)
            padding: dp(8), dp(6)
            canvas.before:
                Color:
                    rgba: app.c_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(18)]
            Image:
                source: "assets/nexus_icon.png"
                size_hint: None, None
                size: dp(38), dp(38)
                allow_stretch: True
                keep_ratio: True
            BoxLayout:
                orientation: "vertical"
                spacing: dp(1)
                Label:
                    text: "NEXUS"
                    font_size: "16sp"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: root.chat_title + "  ·  " + root.model_label
                    font_size: "10sp"
                    color: app.c_muted
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusButton:
                text: "◷"
                font_size: "19sp"
                size_hint_x: None
                width: dp(40)
                on_release: app.go_history()
            NexusButton:
                text: "+"
                font_size: "20sp"
                size_hint_x: None
                width: dp(40)
                accent: True
                on_release: app.new_conversation()
            NexusButton:
                text: "⚙"
                font_size: "18sp"
                size_hint_x: None
                width: dp(40)
                on_release: app.go_settings()

        BoxLayout:
            id: welcome_panel
            orientation: "vertical"
            size_hint_y: 1
            padding: dp(10), dp(8)
            spacing: dp(10)
            Widget:
                size_hint_y: 1
            Image:
                source: "assets/nexus_icon.png"
                size_hint: None, None
                size: dp(76), dp(76)
                pos_hint: {"center_x": 0.5}
                allow_stretch: True
                keep_ratio: True
            Label:
                text: "Cześć. Jestem NEXUS."
                size_hint_y: None
                height: dp(36)
                font_size: "22sp"
                bold: True
                color: app.c_text
                halign: "center"
                text_size: self.size
            Label:
                text: "Co dziś ogarniamy?"
                size_hint_y: None
                height: dp(26)
                font_size: "16sp"
                color: app.c_accent_line
                halign: "center"
                text_size: self.size
            Label:
                text: "Pisz normalnie. Pomogę Ci przeanalizować, zaplanować albo po prostu pogadać."
                size_hint_y: None
                height: dp(44)
                font_size: "12sp"
                color: app.c_muted
                halign: "center"
                valign: "middle"
                text_size: self.width - dp(24), None
            GridLayout:
                cols: 1
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(8)
                NexusButton:
                    text: "Pomóż mi coś ogarnąć"
                    size_hint_y: None
                    height: dp(44)
                    on_release: app.set_prompt("Pomóż mi coś ogarnąć. Zacznijmy od konkretów.")
                NexusButton:
                    text: "Wyjaśnij mi trudny temat"
                    size_hint_y: None
                    height: dp(44)
                    on_release: app.set_prompt("Wyjaśnij mi ten temat prosto i konkretnie: ")
                NexusButton:
                    text: "Przeanalizuj problem"
                    size_hint_y: None
                    height: dp(44)
                    on_release: app.set_prompt("Przeanalizuj ten problem i zaproponuj konkretne rozwiązanie: ")
            Widget:
                size_hint_y: 1

        ScrollView:
            id: scroll
            size_hint_y: None
            height: 0
            opacity: 0
            disabled: True
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.c_divider
            scroll_type: ["bars", "content"]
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
            height: dp(22) if root.status_text.strip() else dp(0)
            font_size: "10sp"
            color: app.c_muted
            halign: "left"
            valign: "middle"
            text_size: self.size

        BoxLayout:
            id: attach_bar
            size_hint_y: None
            height: 0
            spacing: dp(6)
            padding: dp(2), 0

        BoxLayout:
            id: composer
            size_hint_y: None
            height: dp(66)
            spacing: dp(8)
            padding: dp(7), dp(7)
            canvas.before:
                Color:
                    rgba: app.c_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(20)]
                Color:
                    rgba: app.c_divider
                Line:
                    rounded_rectangle: (self.x, self.y, self.width, self.height, dp(20))
                    width: dp(0.9)
            NexusButton:
                text: "+"
                font_size: "22sp"
                size_hint_x: None
                width: dp(46)
                on_release: app.open_plus_menu()
            ChatInput:
                id: message_input
                hint_text: "Napisz do NEXUSA..."
                size_hint_y: None
                height: dp(48)
                multiline: True
                do_wrap: True
                background_normal: ""
                background_active: ""
                background_color: (0, 0, 0, 0)
                foreground_color: app.c_text
                hint_text_color: app.c_hint
                cursor_color: app.c_cursor
                selection_color: app.c_accent
                padding: dp(10), dp(12)
            NexusButton:
                id: send_btn
                text: "↑"
                font_size: "22sp"
                accent: True
                size_hint_x: None
                width: dp(48)
                on_release: app.send_message()

        Label:
            text: "NEXUS AI  ·  Twoje miejsce do myślenia"
            size_hint_y: None
            height: dp(14)
            font_size: "9sp"
            color: app.c_hint
            halign: "center"
            text_size: self.size

<HistoryScreen>:
    name: "history"
    BoxLayout:
        orientation: "vertical"
        padding: dp(14), dp(12)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(60)
            spacing: dp(8)
            BoxLayout:
                orientation: "vertical"
                Label:
                    text: "Twoje rozmowy"
                    font_size: "21sp"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "Wróć do wcześniejszych tematów"
                    font_size: "11sp"
                    color: app.c_muted
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusButton:
                text: "Nowa"
                size_hint_x: None
                width: dp(74)
                accent: True
                on_release: app.new_conversation()
            NexusButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(66)
                on_release: app.go_chat()
        NexusField:
            id: search_field
            hint_text: "Szukaj w rozmowach..."
            multiline: False
            on_text: app.refresh_history_list()
            size_hint_y: None
            height: dp(48)
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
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
        padding: dp(14), dp(12)
        spacing: dp(10)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            size_hint_y: None
            height: dp(60)
            spacing: dp(8)
            BoxLayout:
                orientation: "vertical"
                Label:
                    text: "Ustawienia"
                    font_size: "21sp"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "Dopasuj NEXUSA do siebie"
                    font_size: "11sp"
                    color: app.c_muted
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusButton:
                text: "Wróć"
                size_hint_x: None
                width: dp(72)
                on_release: app.go_chat()
        ScrollView:
            do_scroll_x: False
            bar_width: dp(3)
            bar_color: app.c_divider
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                spacing: dp(12)

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "WYGLĄD"
                    NexusCaption:
                        text: "Wybierz klimat aplikacji. Zmiana działa od razu."
                    GridLayout:
                        id: theme_tiles
                        cols: 1
                        size_hint_y: None
                        height: self.minimum_height
                        spacing: dp(7)
                        row_default_height: dp(52)
                        row_force_default: True

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "TWÓJ ASYSTENT"
                    NexusCaption:
                        text: "Nadaj mu nazwę i własne instrukcje."
                    NexusField:
                        id: assistant_name
                        hint_text: "Nazwa asystenta"
                        multiline: False
                        size_hint_y: None
                        height: dp(48)
                        on_text: app.autosave_profile_fields()
                    NexusField:
                        id: custom_instructions
                        hint_text: "Jak NEXUS ma odpowiadać? Wpisz własne instrukcje..."
                        multiline: True
                        size_hint_y: None
                        height: dp(104)
                        on_text: app.autosave_profile_fields()

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "MODELE I ODPOWIEDZI"
                    NexusCaption:
                        text: "Wybierz model lub zostaw inteligentny dobór."
                    NexusSpinner:
                        id: model_select
                        text: "Automatyczny (zalecany)"
                        values: ("Automatyczny (zalecany)",)
                        on_text: app.autosave_from_spinners()
                    NexusButton:
                        text: "Odśwież dostępne modele"
                        size_hint_y: None
                        height: dp(44)
                        on_release: app.refresh_available_models()
                    NexusSpinner:
                        id: response_length
                        text: "Zwykła długość"
                        values: ("Krótka odpowiedź", "Zwykła długość", "Szczegółowa odpowiedź")
                        on_text: app.autosave_from_spinners()
                    NexusSpinner:
                        id: thinking_mode
                        text: "Tryb zwykły"
                        values: ("Tryb szybki", "Tryb zwykły", "Tryb intensywny")
                        on_text: app.autosave_from_spinners()
                    NexusSpinner:
                        id: multi_brain
                        text: "Wyłączone"
                        values: ("Wyłączone", "Włączone")
                        on_text: app.autosave_from_spinners()

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "POŁĄCZENIE"
                    NexusCaption:
                        text: "Adres backendu musi używać bezpiecznego HTTPS."
                    NexusField:
                        id: api_url
                        hint_text: "https://adres-serwera"
                        multiline: False
                        size_hint_y: None
                        height: dp(48)
                    NexusButton:
                        text: "Zapisz adres i sprawdź połączenie"
                        accent: True
                        size_hint_y: None
                        height: dp(48)
                        on_release: app.save_connection_settings()

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "PAMIĘĆ I HISTORIA"
                    NexusButton:
                        text: "Zarządzaj pamięcią"
                        size_hint_y: None
                        height: dp(44)
                        on_release: app.open_memory_manager()
                    NexusButton:
                        text: "Wyczyść aktywną rozmowę"
                        size_hint_y: None
                        height: dp(44)
                        on_release: app.confirm_clear_history()
                Widget:
                    size_hint_y: None
                    height: dp(22)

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
