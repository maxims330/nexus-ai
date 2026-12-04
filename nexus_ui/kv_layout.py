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
            radius: [dp(19)]
    canvas.after:
        Color:
            rgba: app.c_accent_line if self.accent else app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(19))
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
            radius: [dp(17)]
    canvas.after:
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(17))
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
    font_size: "12sp"
    halign: "left"
    valign: "middle"
    text_size: self.size

<NexusCaption@Label>:
    size_hint_y: None
    height: dp(38)
    color: app.c_muted
    font_size: "11sp"
    halign: "left"
    valign: "middle"
    text_size: self.width, None

<NexusSettingsCard@BoxLayout>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(17)
    spacing: dp(11)
    canvas.before:
        Color:
            rgba: app.c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(22)]
    canvas.after:
        Color:
            rgba: app.c_divider
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(22))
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
        NexusLogo:
            size_hint: None, None
            size: dp(124), dp(124)
            pos_hint: {"center_x": 0.5}
        Label:
            text: "NEXUS"
            font_size: "30sp"
            bold: True
            color: app.c_text
            size_hint_y: None
            height: dp(42)
        Label:
            text: "INTELIGENTNY SYSTEM OSOBISTY"
            font_size: "11sp"
            bold: True
            color: app.c_accent_line
            size_hint_y: None
            height: dp(22)
        Label:
            id: startup_error
            text: "ŁĄCZĘ MODUŁY NEXUS CORE"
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
        text: root.markup_content
        markup: True
        on_ref_press: root.open_link(args[1])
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
            height: dp(72)
            spacing: dp(10)
            padding: dp(8), dp(6)
            canvas.before:
                Color:
                    rgba: app.c_panel
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [dp(18)]
            NexusLogo:
                size_hint: None, None
                size: dp(44), dp(44)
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
            NexusIconButton:
                icon: "history"
                size_hint: None, None
                size: dp(42), dp(42)
                on_release: app.go_history()
            NexusIconButton:
                icon: "plus"
                accent: True
                size_hint: None, None
                size: dp(42), dp(42)
                on_release: app.new_conversation()
            NexusIconButton:
                icon: "settings"
                size_hint: None, None
                size: dp(42), dp(42)
                on_release: app.go_settings()

        BoxLayout:
            id: welcome_panel
            orientation: "vertical"
            size_hint_y: 1
            padding: dp(10), dp(8)
            spacing: dp(10)
            Widget:
                size_hint_y: 1
            NexusLogo:
                size_hint: None, None
                size: dp(92), dp(92)
                pos_hint: {"center_x": 0.5}
            Label:
                text: "Witaj w NEXUS"
                size_hint_y: None
                height: dp(36)
                font_size: "22sp"
                bold: True
                color: app.c_text
                halign: "center"
                text_size: self.size
            Label:
                text: "Jedno miejsce. Cały Twój workflow."
                size_hint_y: None
                height: dp(26)
                font_size: "16sp"
                color: app.c_accent_line
                halign: "center"
                text_size: self.size
            Label:
                text: "Rozmawiaj, analizuj, twórz i ogarniaj projekty. Zaczynamy."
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
            height: dp(26) if root.status_text.strip() else dp(0)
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
            height: dp(72)
            spacing: dp(9)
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
            NexusIconButton:
                icon: "attach"
                size_hint: None, None
                size: dp(46), dp(46)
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
            NexusIconButton:
                id: send_btn
                icon: "send"
                accent: True
                size_hint: None, None
                size: dp(48), dp(48)
                on_release: app.send_message()

        Label:
            text: "N E X U S   /   INTELLIGENCE SYSTEM"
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
            height: dp(78)
            spacing: dp(10)
            NexusLogo:
                size_hint: None, None
                size: dp(48), dp(48)
            BoxLayout:
                orientation: "vertical"
                Label:
                    text: "CENTRUM ROZMÓW"
                    font_size: "21sp"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "Wszystkie zapisane konwersacje"
                    font_size: "11sp"
                    color: app.c_muted
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusIconButton:
                icon: "plus"
                accent: True
                size_hint: None, None
                size: dp(44), dp(44)
                on_release: app.new_conversation()
            NexusIconButton:
                icon: "back"
                size_hint: None, None
                size: dp(44), dp(44)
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
            height: dp(78)
            spacing: dp(10)
            NexusLogo:
                size_hint: None, None
                size: dp(48), dp(48)
            BoxLayout:
                orientation: "vertical"
                Label:
                    text: "USTAWIENIA"
                    font_size: "21sp"
                    bold: True
                    color: app.c_text
                    halign: "left"
                    valign: "bottom"
                    text_size: self.size
                Label:
                    text: "Skonfiguruj swoje środowisko NEXUS"
                    font_size: "11sp"
                    color: app.c_muted
                    halign: "left"
                    valign: "top"
                    text_size: self.size
            NexusIconButton:
                icon: "back"
                size_hint: None, None
                size: dp(44), dp(44)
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
                        text: "01  /  WYGLĄD I MOTYW"
                    NexusCaption:
                        text: "Wybierz jedną z pięciu odmian czerni, indygo i fioletu. Zmiana działa od razu."
                    GridLayout:
                        id: theme_tiles
                        cols: 2
                        size_hint_y: None
                        height: self.minimum_height
                        spacing: dp(9)
                        row_default_height: dp(56)
                        row_force_default: True

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "02  /  PROFIL ASYSTENTA"
                    NexusCaption:
                        text: "Twoja nazwa asystenta i instrukcje są zapisywane automatycznie."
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
                        text: "03  /  INTELIGENCJA I MODELE"
                    NexusCaption:
                        text: "Kontroluj dobór modeli, długość odpowiedzi i intensywność rozumowania."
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
                    NexusCaption:
                        text: "Multi-Brain jest tymczasowo wyłączony. Mamy kilka modeli, ale jednego niezależnego dostawcę: OpenRouter. Równoległe zapytania zużywałyby wspólny darmowy limit." 
                    NexusSpinner:
                        id: multi_brain
                        text: "Wyłączone"
                        values: ("Wyłączone",)
                        disabled: True
                        on_text: app.autosave_from_spinners()

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "04  /  POŁĄCZENIE"
                    NexusCaption:
                        text: "Adres połączenia z backendem NEXUS CORE. Wymagany jest bezpieczny HTTPS."
                    NexusField:
                        id: api_url
                        hint_text: "https://adres-serwera"
                        multiline: False
                        size_hint_y: None
                        height: dp(48)
                    NexusCaption:
                        text: "Prywatny token klienta. Ten sam token ustaw jako NEXUS_CLIENT_TOKEN w Render. Nie udostępniaj go."
                    NexusField:
                        id: client_token
                        hint_text: "Wklej prywatny token klienta (min. 32 znaki)"
                        multiline: False
                        password: True
                        size_hint_y: None
                        height: dp(48)
                    NexusButton:
                        text: "Zapisz adres i zabezpieczenie"
                        accent: True
                        size_hint_y: None
                        height: dp(48)
                        on_release: app.save_connection_settings()

                NexusSettingsCard:
                    NexusSectionLabel:
                        text: "05  /  PAMIĘĆ I DANE"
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
