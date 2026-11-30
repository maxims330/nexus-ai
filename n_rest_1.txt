                    size_hint_x: None
                    width: dp(44)
                    on_release: app.close_settings_drawer()
            Label:
                text: "PROFIL"
                size_hint_y: None
                height: dp(20)
                font_size: "10sp"
                color: app.theme_color("accent_line")
                bold: True
                halign: "left"
                text_size: self.size
            NexusField:
                id: assistant_name
                hint_text: "Nazwa asystenta"
                multiline: False
                size_hint_y: None
                height: dp(48)
            NexusSpinner:
                id: personality
                text: "Przyjazny i konkretny"
                values: ("Przyjazny i konkretny", "Profesjonalny", "Luźny i humorystyczny", "Krótko i rzeczowo", "Dociekliwy i analityczny")
                size_hint_y: None
                height: dp(48)
            Label:
                text: "MOTYW"
                size_hint_y: None
                height: dp(20)
                font_size: "10sp"
                color: app.theme_color("accent_line")
                bold: True
                halign: "left"
                text_size: self.size
            NexusSpinner:
                id: theme_select
                text: "MINT"
                values: ("MINT", "REACTOR", "OBSIDIAN", "EMBER", "BLOODLINE")
                size_hint_y: None
                height: dp(48)
            Label:
                text: "MODEL I ODPOWIEDZI"
                size_hint_y: None
                height: dp(20)
                font_size: "10sp"
                color: app.theme_color("accent_line")
                bold: True
                halign: "left"
                text_size: self.size
            NexusSpinner:
                id: model_select
                text: "Automatyczny"
                values: ("Automatyczny",)
                size_hint_y: None
                height: dp(48)
            NexusButton:
                text: "ODŚWIEŻ LISTĘ MODELI"
                size_hint_y: None
                height: dp(42)
                on_release: app.refresh_available_models()
            NexusSpinner:
                id: response_length
                text: "Standardowa"
                values: ("Krótka", "Standardowa", "Rozwinięta")
                size_hint_y: None
                height: dp(48)
            Label:
                id: models_hint
                text: "Lista modeli pobierana z serwera."
                size_hint_y: None
                height: dp(30)
                font_size: "10sp"
                color: app.theme_color("muted")
                halign: "left"
                text_size: self.size
            Label:
                text: "WŁASNE INSTRUKCJE"
                size_hint_y: None
                height: dp(20)
                font_size: "10sp"
                color: app.theme_color("accent_line")
                bold: True
                halign: "left"
                text_size: self.size
            NexusField:
                id: custom_instructions
                hint_text: "Jak NEXUS ma się zachowywać?"
                multiline: True
                size_hint_y: None
                height: dp(100)
            Label:
                text: "POŁĄCZENIE"
                size_hint_y: None
                height: dp(20)
                font_size: "10sp"
                color: app.theme_color("accent_line")
                bold: True
