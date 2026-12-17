"""KV language layout for NEXUS UI — restored full layout with theme tiles."""

KV = r"""
#:import dp kivy.metrics.dp
#:import Window kivy.core.window.Window
#:import sparkle_vertices nexus_ui.icons.sparkle_vertices
#:import sparkle_indices nexus_ui.icons.sparkle_indices
#:set NX_DANGER [0.90, 0.45, 0.45, 1]
#:set NX_PANEL [0.0824, 0.0667, 0.1137, 1]
#:set NX_PRESS [0.1333, 0.102, 0.1882, 1]
#:set NX_EDGE [1, 1, 1, 0.06]
#:set NX_HAIR [1, 1, 1, 0.06]
#:set NX_SOFT_RED [0.95, 0.47, 0.47, 1]
#:set NX_LAVENDER [0.718, 0.58, 1.0, 1]
#:set NX_SOLID [0.4824, 0.1725, 0.9608, 1]
#:set NX_SOLID_PRESS [0.4, 0.13, 0.82, 1]

<NexusButton@Button>:
    accent: False
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: (1, 1, 1, 1) if self.accent else app.c_text
    bold: self.accent
    font_size: "13sp"
    padding: dp(12), dp(10)
    canvas.before:
        Color:
            rgba: (1, 1, 1, 1) if self.accent else ((app.c_card if self.state == "normal" else app.c_card_press))
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
            texture: (app.accent_gradient if self.state == "normal" else app.accent_gradient_press) if self.accent else None
        Color:
            rgba: app.sheen_color if self.accent else (0, 0, 0, 0)
        Line:
            points: self.x + dp(14), self.top - dp(1.2), self.right - dp(14), self.top - dp(1.2)
            width: dp(1)

<NexusField@TextInput>:
    background_normal: ""
    background_active: ""
    background_color: (0, 0, 0, 0)
    foreground_color: app.c_text
    hint_text_color: app.c_hint
    cursor_color: app.c_cursor
    padding: dp(12), dp(12)
    font_size: "14sp"
    canvas.before:
        Color:
            rgba: app.c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]
        Color:
            rgba: (1, 1, 1, 1)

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
    # Quiet dialog: flat #15111D panel, 1px white/6% edge, radius 16, soft shadow.
    background: ""
    background_color: (0, 0, 0, 0)
    overlay_color: (0, 0, 0, 0.55)
    title_color: app.c_text
    separator_color: (0, 0, 0, 0)
    separator_height: 0
    title_size: "17sp"
    title_align: "left"
    canvas.before:
        Color:
            rgba: 0, 0, 0, 0.10
        RoundedRectangle:
            pos: self.x - dp(6), self.y - dp(10)
            size: self.width + dp(12), self.height + dp(12)
            radius: [dp(22)]
        Color:
            rgba: 0, 0, 0, 0.16
        RoundedRectangle:
            pos: self.x - dp(2), self.y - dp(5)
            size: self.width + dp(4), self.height + dp(5)
            radius: [dp(18)]
        Color:
            rgba: NX_PANEL
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(16)]
        Color:
            rgba: NX_EDGE
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(16))
            width: dp(1)

<NexusMenu@ModalView>:
    # ChatGPT-style action menu: panel of icon rows, no title, no buttons.
    background: ""
    background_color: (0, 0, 0, 0)
    overlay_color: (0, 0, 0, 0.45)
    size_hint: None, None
    canvas.before:
        Color:
            rgba: 0, 0, 0, 0.10
        RoundedRectangle:
            pos: self.x - dp(6), self.y - dp(10)
            size: self.width + dp(12), self.height + dp(12)
            radius: [dp(22)]
        Color:
            rgba: 0, 0, 0, 0.16
        RoundedRectangle:
            pos: self.x - dp(2), self.y - dp(5)
            size: self.width + dp(4), self.height + dp(5)
            radius: [dp(18)]
        Color:
            rgba: NX_PANEL
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(16)]
        Color:
            rgba: NX_EDGE
        Line:
            rounded_rectangle: (self.x, self.y, self.width, self.height, dp(16))
            width: dp(1)

<MenuRow@ButtonBehavior+BoxLayout>:
    icon: ""
    text: ""
    danger: False
    size_hint_y: None
    height: dp(50)
    padding: dp(18), 0, dp(16), 0
    spacing: dp(14)
    canvas.before:
        Color:
            rgba: NX_PRESS if self.state == "down" else (0, 0, 0, 0)
        Rectangle:
            pos: self.pos
            size: self.size
    LineIcon:
        name: root.icon
        size_hint: None, None
        size: dp(20), dp(20)
        pos_hint: {"center_y": 0.5}
        color: NX_SOFT_RED if root.danger else app.c_text[:3] + [0.82]
        line_width: 1.4
    Label:
        text: root.text
        color: NX_SOFT_RED if root.danger else app.c_text
        font_size: "15sp"
        halign: "left"
        valign: "middle"
        text_size: self.size
        shorten: True
        shorten_from: "right"

<Hairline@Widget>:
    size_hint_y: None
    height: dp(1)
    canvas:
        Color:
            rgba: NX_HAIR
        Rectangle:
            pos: self.x, self.y
            size: self.width, dp(1)

<SheetButton@Button>:
    # Text-style dialog action. kind: "primary" (small flat #7B2CF5 pill),
    # "link" (lavender text), "secondary" (muted text), "danger" (soft red text).
    kind: "secondary"
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: (1, 1, 1, 1) if self.kind == "primary" else (NX_LAVENDER if self.kind == "link" else (NX_SOFT_RED if self.kind == "danger" else app.c_muted))
    bold: False
    font_size: "15sp"
    size_hint: None, None
    height: dp(48)
    width: self.texture_size[0] + dp(36)
    canvas.before:
        Color:
            rgba: (NX_SOLID_PRESS if self.state == "down" else NX_SOLID) if self.kind == "primary" else (NX_PRESS if self.state == "down" else (0, 0, 0, 0))
        RoundedRectangle:
            pos: self.x, self.y + dp(5)
            size: self.width, self.height - dp(10)
            radius: [dp(19)]

<SheetIconButton@Button>:
    # Quiet 48dp icon action used inside list rows (edit / delete).
    icon: ""
    danger: False
    size_hint: None, None
    size: dp(44), dp(48)
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    canvas.before:
        Color:
            rgba: NX_PRESS if self.state == "down" else (0, 0, 0, 0)
        Ellipse:
            pos: self.center_x - dp(18), self.center_y - dp(18)
            size: dp(36), dp(36)
    LineIcon:
        name: root.icon
        size: dp(18), dp(18)
        center: root.center
        color: (NX_SOFT_RED[0], NX_SOFT_RED[1], NX_SOFT_RED[2], 0.85) if root.danger else app.c_muted
        line_width: 1.4

<SheetRow@BoxLayout>:
    size_hint_y: None
    padding: dp(4), dp(4), 0, dp(4)
    spacing: dp(2)

<SheetEmptyIcon@LineIcon>:
    size_hint: None, None
    size: dp(28), dp(28)
    name: "memory"
    color: app.c_muted[:3] + [0.7]
    line_width: 1.3

<SplashScreen>:
    name: "splash"
    BoxLayout:
        orientation: "vertical"
        padding: dp(24), (dp(16) + app.safe_top), dp(24), (dp(16) + app.safe_bottom)
        spacing: dp(8)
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
            size: dp(96), dp(96)
            pos_hint: {"center_x": 0.5}
            allow_stretch: True
            keep_ratio: True
        Label:
            text: "NEXUS AI"
            font_size: "24sp"
            bold: True
            color: app.c_text
            size_hint_y: None
            height: dp(34)
        Label:
            text: "Asystent AI"
            font_size: "12sp"
            color: app.c_muted
            size_hint_y: None
            height: dp(20)
        Label:
            id: startup_error
            text: "Uruchamianie..."
            font_size: "10sp"
            color: app.c_hint
            size_hint_y: None
            height: dp(18)
        Widget:

<ChatEntry>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    spacing: dp(2)
    padding: dp(4), dp(6), dp(4), dp(6)
    Label:
        text: "NEXUS" if root.role == "assistant" else "Ty"
        size_hint_y: None
        height: dp(14)
        font_size: "10sp"
        bold: True
        color: app.c_accent_line if root.role == "assistant" else app.c_muted
        halign: "left"
        text_size: self.size
    Label:
        text: root.display
        markup: True
        size_hint_y: None
        height: self.texture_size[1] if root.display else 0
        text_size: self.width, None
        halign: "left"
        valign: "top"
        font_size: "14sp"
        line_height: 1.12
        color: app.c_text
    Widget:
        # Pulsing violet dot while the answer streams (ChatGPT-like, no bubble).
        size_hint_y: None
        height: dp(14) if root.streaming else 0
        opacity: 1 if root.streaming else 0
        canvas:
            Color:
                rgba: (app.c_accent_line[0], app.c_accent_line[1], app.c_accent_line[2], root.pulse if root.streaming else 0)
            Ellipse:
                pos: self.x + dp(2), self.center_y - dp(4)
                size: dp(8), dp(8)
    BoxLayout:
        size_hint_y: None
        height: dp(26) if (root.role == "assistant" and not root.streaming) else 0
        opacity: 1 if (root.role == "assistant" and not root.streaming) else 0
        disabled: root.role != "assistant" or root.streaming
        spacing: dp(2)
        IconButton:
            icon: "copy"
            filled: False
            icon_color: app.c_hint
            icon_px: dp(15)
            size: dp(26), dp(26)
            pos_hint: {"center_y": 0.5}
            on_release: app.copy_text(root.content)
        IconButton:
            icon: "share"
            filled: False
            icon_color: app.c_hint
            icon_px: dp(15)
            size: dp(26), dp(26)
            pos_hint: {"center_y": 0.5}
            on_release: app.share_text(root.content)
        Widget:

# ---------- Shared icon widgets ----------

<IconButton@Button>:
    icon: ""
    filled: True
    icon_color: app.c_text
    icon_px: dp(22)
    size_hint: None, None
    size: dp(44), dp(44)
    pos_hint: {"center_y": 0.5}
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    canvas.before:
        Color:
            rgba: (app.c_card_press if self.state == "down" else app.c_card) if self.filled else (app.c_card_press if self.state == "down" else (0, 0, 0, 0))
        Ellipse:
            pos: self.pos
            size: self.size
    LineIcon:
        name: root.icon
        color: root.icon_color
        size: root.icon_px, root.icon_px
        center: root.center
        line_width: 1.6

<SparkleBadge@Widget>:
    size_hint: None, None
    size: dp(14), dp(14)
    canvas:
        Color:
            rgba: (1, 1, 1, 1)
        Mesh:
            mode: "triangle_fan"
            texture: app.icon_gradient
            vertices: sparkle_vertices(self.x, self.y, self.width, self.height)
            indices: sparkle_indices()

<ModelPill@ButtonBehavior+BoxLayout>:
    label: ""
    selectable: False
    size_hint: None, None
    height: dp(34)
    width: self.minimum_width
    pos_hint: {"center_y": 0.5}
    padding: dp(10), 0, (dp(8) if self.selectable else dp(10)), 0
    spacing: dp(6)
    canvas.before:
        Color:
            rgba: (app.c_card_press if self.state == "down" else app.c_card) if self.selectable else app.c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(17)]
    SparkleBadge:
        pos_hint: {"center_y": 0.5}
    Label:
        text: root.label
        font_size: "13sp"
        color: app.c_text
        size_hint_x: None
        width: self.texture_size[0]
    LineIcon:
        name: "chevron_down"
        color: app.c_muted
        size_hint: None, None
        size: (dp(12) if root.selectable else 0), (dp(12) if root.selectable else 0)
        opacity: 1 if root.selectable else 0
        pos_hint: {"center_y": 0.5}
        line_width: 1.6

<SendButton@Button>:
    size_hint: None, None
    size: dp(36), dp(36)
    pos_hint: {"center_y": 0.5}
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: (0, 0, 0, 0)
    canvas.before:
        Color:
            rgba: (1, 1, 1, 1)
        Ellipse:
            pos: self.pos
            size: self.size
            texture: app.accent_gradient if self.state == "normal" else app.accent_gradient_press
        Color:
            rgba: app.sheen_color
        Line:
            circle: self.center_x, self.center_y, dp(19.4), -50, 50
            width: dp(1)
    stop_mode: False
    LineIcon:
        name: "stop" if root.stop_mode else "arrow_up"
        color: (1, 1, 1, 1)
        size: (dp(14), dp(14)) if root.stop_mode else (dp(20), dp(20))
        center: root.center
        line_width: 2

# ---------- Chat ----------

<ChatScreen>:
    name: "chat"
    BoxLayout:
        orientation: "vertical"
        # safe_top / safe_bottom keep the chrome clear of clock, battery, gesture nav.
        padding: dp(12), (dp(4) + app.safe_top), dp(12), (dp(6) + app.safe_bottom)
        spacing: dp(4)
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            id: top_bar
            size_hint_y: None
            height: dp(40)
            IconButton:
                id: menu_btn
                icon: "menu"
                size: dp(40), dp(40)
                icon_px: dp(20)
                on_release: app.open_drawer()
            Widget:
            ModelPill:
                id: model_pill
                label: root.model_display
                selectable: root.model_selectable
                on_release: app.open_model_sheet()
            Widget:
            IconButton:
                id: new_chat_btn
                icon: "new_chat"
                size: dp(40), dp(40)
                icon_px: dp(20)
                on_release: app.new_conversation()
        FloatLayout:
            ScrollView:
                id: scroll
                size_hint: 1, 1
                pos_hint: {"x": 0, "y": 0}
                do_scroll_x: False
                bar_width: dp(3)
                bar_color: app.c_divider
                BoxLayout:
                    id: messages
                    orientation: "vertical"
                    size_hint_y: None
                    height: self.minimum_height
                    spacing: dp(6)
                    padding: dp(2), dp(4)
            BoxLayout:
                id: empty_state
                orientation: "vertical"
                size_hint: 1, None
                height: dp(64)
                pos_hint: {"center_x": 0.5, "center_y": 0.52}
                opacity: 1 if root.empty else 0
                spacing: dp(4)
                Label:
                    text: "Witaj ponownie"
                    font_size: "22sp"
                    bold: True
                    color: app.c_text
                Label:
                    text: "W czym mogę pomóc?"
                    font_size: "14sp"
                    color: app.c_muted
        Label:
            id: status
            text: root.status_text
            size_hint_y: None
            height: dp(16) if root.status_text != "" else 0
            opacity: 1 if root.status_text != "" else 0
            font_size: "10sp"
            color: app.c_muted
            halign: "center"
            valign: "middle"
            shorten: True
            shorten_from: "right"
            text_size: self.size
        BoxLayout:
            id: attach_bar
            size_hint_y: None
            height: 0
            spacing: dp(4)
        BoxLayout:
            id: composer
            size_hint_y: None
            height: max(dp(48), message_input.height + dp(8))
            spacing: dp(2)
            padding: dp(6), dp(4), dp(6), dp(4)
            canvas.before:
                Color:
                    rgba: app.c_card
                RoundedRectangle:
                    pos: self.pos
                    size: self.size
                    radius: [min(self.height / 2.0, dp(24))]
            IconButton:
                id: plus_btn
                icon: "plus"
                filled: False
                size: dp(36), dp(36)
                icon_px: dp(18)
                pos_hint: {}
                on_release: app.open_plus_menu()
            ChatInput:
                id: message_input
                hint_text: root.input_hint
                size_hint_y: None
                height: dp(36)
                multiline: True
                do_wrap: True
                font_size: "15sp"
                background_normal: ""
                background_active: ""
                background_color: (0, 0, 0, 0)
                foreground_color: app.c_text
                hint_text_color: app.c_hint
                cursor_color: app.c_cursor
                padding: dp(4), dp(8), dp(6), dp(8)
                on_text: root.has_text = len(self.text.strip()) > 0
            IconButton:
                id: more_btn
                icon: "dots"
                filled: False
                icon_color: app.c_muted
                size: (dp(32) if not root.empty else 0), dp(36)
                icon_px: dp(18)
                opacity: 0 if root.empty else 1
                disabled: root.empty
                pos_hint: {}
                on_release: app.open_message_menu()
            SendButton:
                id: send_btn
                text: "Zatrzymaj" if root.generating else "Wyślij"
                stop_mode: root.generating
                width: dp(36) if (root.has_text or root.generating or self.disabled) else 0
                opacity: (0.5 if self.disabled else 1) if self.width > dp(1) else 0
                pos_hint: {}
                on_release: app.send_or_stop()

<HistoryScreen>:
    name: "history"
    BoxLayout:
        orientation: "vertical"
        padding: dp(12), (dp(8) + app.safe_top), dp(12), (dp(8) + app.safe_bottom)
        spacing: dp(6)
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

# ---------- Settings: reusable building blocks (flat black / dark purple) ----------

<NxLabel@Label>:
    size_hint_y: None
    height: self.texture_size[1]
    text_size: self.width, None
    halign: "left"
    valign: "middle"
    color: app.c_text
    font_size: "15sp"

<RowIcon@LineIcon>:
    size_hint: None, None
    size: dp(22), dp(22)
    pos_hint: {"center_y": 0.5}
    color: app.c_text[:3] + [0.88]
    line_width: 1.4

<SettingsCard@BoxLayout>:
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(16), dp(4)
    spacing: 0
    canvas.before:
        Color:
            rgba: app.c_card
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(16)]

<SectionHeader@BoxLayout>:
    title: ""
    subtitle: ""
    orientation: "vertical"
    size_hint_y: None
    height: self.minimum_height
    padding: dp(16), dp(18), dp(16), dp(8)
    NxLabel:
        text: root.title
        color: app.c_muted
        font_size: "13sp"

<ActionRow@Button>:
    icon: ""
    padding: dp(34), 0, 0, 0
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: app.c_accent_line
    font_size: "15sp"
    size_hint_y: None
    height: dp(56)
    text_size: self.width, self.height
    halign: "left"
    valign: "middle"
    RowIcon:
        name: root.icon
        color: app.c_accent_line
        pos: root.x, root.center_y - dp(11)
        pos_hint: {}

<MemoryRow@ButtonBehavior+BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(56)
    spacing: dp(12)

<RowDivider@Widget>:
    size_hint_y: None
    height: dp(1)
    canvas:
        Color:
            rgba: app.c_text[:3] + [0.07]
        Rectangle:
            pos: self.x + dp(34), self.y
            size: self.width - dp(34), dp(1)

<SettingsRow@BoxLayout>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(56)
    spacing: dp(12)

<RowTitle@NxLabel>:
    font_size: "15sp"
    size_hint_y: 1
    valign: "middle"
    shorten: True
    shorten_from: "right"

<Chevron@Widget>:
    size_hint: None, None
    size: dp(14), dp(20)
    pos_hint: {"center_y": 0.5}
    canvas:
        Color:
            rgba: app.c_hint
        Line:
            points: self.x + dp(4), self.center_y + dp(5), self.x + dp(9), self.center_y, self.x + dp(4), self.center_y - dp(5)
            width: dp(1.3)
            cap: "round"
            joint: "round"

<SettingsButton@Button>:
    primary: False
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: (1, 1, 1, 1) if self.primary else app.c_accent_line
    bold: False
    font_size: "15sp"
    size_hint_y: None
    height: dp(48)
    text_size: self.width - dp(20), self.height
    halign: "center"
    valign: "middle"
    shorten: True
    shorten_from: "right"
    canvas.before:
        Color:
            # Flat solid accent for the primary action: no gradient, no sheen.
            rgba: (app.c_accent if self.state == "normal" else app.c_accent_press) if self.primary else ((0, 0, 0, 0) if self.state == "normal" else app.c_card_press)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(14)]

<DangerButton@Button>:
    icon: "trash"
    padding: dp(34), 0, 0, 0
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: NX_DANGER
    font_size: "15sp"
    size_hint_y: None
    height: dp(56)
    text_size: self.width, self.height
    halign: "left"
    valign: "middle"
    shorten: True
    shorten_from: "right"
    canvas.before:
        Color:
            rgba: app.c_card_press if self.state == "down" else (0, 0, 0, 0)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(10)]
    RowIcon:
        name: root.icon
        color: NX_DANGER
        pos: root.x, root.center_y - dp(11)
        pos_hint: {}

<SettingsField>:
    background_normal: ""
    background_active: ""
    background_color: (0, 0, 0, 0)
    foreground_color: app.c_text
    hint_text_color: app.c_hint
    cursor_color: app.c_cursor
    selection_color: app.c_accent[:3] + [0.45]
    padding: dp(14), dp(13)
    font_size: "15sp"
    canvas.before:
        Color:
            rgba: app.c_panel
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
        Color:
            rgba: (1, 1, 1, 1)

<RowSpinner>:
    size_hint_x: None
    width: min(self.display_width, (self.parent.width - dp(12)) * 0.62 if self.parent else self.display_width)
    background_normal: ""
    background_down: ""
    background_color: (0, 0, 0, 0)
    color: (0, 0, 0, 0)
    size_hint_y: None
    height: dp(56)
    canvas.after:
        Color:
            rgba: app.c_hint if not self.disabled else app.c_divider
        Line:
            points: self.right - dp(9), self.center_y + dp(5), self.right - dp(4), self.center_y, self.right - dp(9), self.center_y - dp(5)
            width: dp(1.3)
            cap: "round"
            joint: "round"
    Label:
        text: root.display
        color: app.c_muted if not root.disabled else app.c_hint
        font_size: "15sp"
        size: root.width - dp(18), root.height
        pos: root.x, root.y
        text_size: self.size
        halign: "right"
        shorten: True
        shorten_from: "right"
        valign: "middle"

<NexusToggle>:
    size_hint: None, None
    size: dp(50), dp(30)
    canvas.before:
        Color:
            rgba: app.c_accent[:3] + [0.22] if self.active else (0, 0, 0, 0)
        RoundedRectangle:
            pos: self.x - dp(3), self.y - dp(3)
            size: self.width + dp(6), self.height + dp(6)
            radius: [dp(18)]
        Color:
            rgba: (1, 1, 1, 1) if self.active else app.c_card_press
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(15)]
            texture: app.accent_gradient if self.active else None
        Color:
            rgba: app.sheen_color if self.active else (0, 0, 0, 0)
        Line:
            points: self.x + dp(14), self.top - dp(1.2), self.right - dp(14), self.top - dp(1.2)
            width: dp(1)
        Color:
            rgba: (1, 1, 1, 1) if self.active else app.c_muted
        Ellipse:
            pos: self.x + dp(3) + self.knob * (self.width - dp(30)), self.y + dp(3)
            size: dp(24), dp(24)

<ThemeSwatch>:
    size_hint: None, None
    size: dp(40), dp(40)
    canvas:
        Color:
            rgba: root.c_line[:3] + [0.08] if root.selected else (0, 0, 0, 0)
        Ellipse:
            pos: self.center_x - dp(20), self.center_y - dp(20)
            size: dp(40), dp(40)
        Color:
            rgba: root.c_line[:3] + [0.14] if root.selected else (0, 0, 0, 0)
        Ellipse:
            pos: self.center_x - dp(18.5), self.center_y - dp(18.5)
            size: dp(37), dp(37)
        Color:
            rgba: (1, 1, 1, 1)
        Ellipse:
            pos: self.center_x - dp(13), self.center_y - dp(13)
            size: dp(26), dp(26)
            texture: root.swatch_gradient
        Color:
            rgba: root.c_line if root.selected else (0, 0, 0, 0)
        Line:
            circle: self.center_x, self.center_y, dp(16.5)
            width: dp(1.8)

<PickerOption>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(52)
    padding: dp(8), 0, dp(8), 0
    spacing: dp(8)
    canvas.before:
        Color:
            rgba: (1, 1, 1, 0.42) if root.selected else ((1, 1, 1, 0.06) if self.state == "down" else (0, 0, 0, 0))
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
            texture: app.accent_gradient if root.selected else None
        Color:
            rgba: app.sheen_color if root.selected else (0, 0, 0, 0)
        Line:
            points: self.x + dp(14), self.top - dp(1), self.right - dp(14), self.top - dp(1)
            width: dp(1)
    Label:
        text: root.caption
        color: app.c_text
        font_size: "15sp"
        text_size: self.width, None
        halign: "left"
        valign: "middle"
    Widget:
        size_hint_x: None
        width: dp(22)
        canvas:
            Color:
                rgba: app.c_accent_line if root.selected else (0, 0, 0, 0)
            Line:
                points: self.center_x - dp(7), self.center_y, self.center_x - dp(2), self.center_y - dp(5), self.center_x + dp(7), self.center_y + dp(5)
                width: dp(1.6)
                cap: "round"
                joint: "round"

# ---------- Settings screen ----------

<SettingsScreen>:
    name: "settings"
    BoxLayout:
        orientation: "vertical"
        canvas.before:
            Color:
                rgba: app.c_bg
            Rectangle:
                pos: self.pos
                size: self.size
        BoxLayout:
            id: settings_header
            size_hint_y: None
            height: dp(48) + app.safe_top
            padding: dp(12), (dp(6) + app.safe_top), dp(12), dp(4)
            canvas.before:
                Color:
                    rgba: app.c_bg
                Rectangle:
                    pos: self.pos
                    size: self.size
            IconButton:
                id: settings_back
                icon: "back"
                on_release: app.settings_back()
            Label:
                text: "Ustawienia"
                font_size: "18sp"
                bold: True
                color: app.c_text
                halign: "center"
                valign: "middle"
                text_size: self.size
            Widget:
                size_hint: None, None
                size: dp(44), dp(44)
        ScrollView:
            id: settings_scroll
            do_scroll_x: False
            bar_width: dp(2)
            bar_color: app.c_divider
            bar_inactive_color: (0, 0, 0, 0)
            scroll_type: ["bars", "content"]
            BoxLayout:
                orientation: "vertical"
                size_hint_y: None
                height: self.minimum_height
                padding: dp(16), dp(0), dp(16), dp(32)
                spacing: 0

                SettingsCard:
                    padding: dp(16), dp(10)
                    BoxLayout:
                        size_hint_y: None
                        height: dp(56)
                        spacing: dp(14)
                        Label:
                            id: profile_avatar
                            text: root.profile_initial
                            bold: True
                            font_size: "18sp"
                            color: (1, 1, 1, 1)
                            size_hint: None, None
                            size: dp(44), dp(44)
                            pos_hint: {"center_y": 0.5}
                            canvas.before:
                                Color:
                                    rgba: (1, 1, 1, 1)
                                Ellipse:
                                    pos: self.pos
                                    size: self.size
                                    texture: app.accent_gradient
                                Color:
                                    rgba: app.sheen_color
                                Line:
                                    circle: self.center_x, self.center_y, dp(21.4), -55, 55
                                    width: dp(1)
                        BoxLayout:
                            orientation: "vertical"
                            pos_hint: {"center_y": 0.5}
                            Label:
                                text: root.profile_name
                                font_size: "17sp"
                                bold: True
                                color: app.c_text
                                halign: "left"
                                valign: "bottom"
                                text_size: self.size
                                shorten: True
                                shorten_from: "right"
                            Label:
                                text: "Twój asystent"
                                font_size: "13sp"
                                color: app.c_muted
                                halign: "left"
                                valign: "top"
                                text_size: self.size

                SectionHeader:
                    title: "Wygląd"
                SettingsCard:
                    SettingsRow:
                        RowIcon:
                            name: "contrast"
                        RowTitle:
                            text: "Motyw"
                        NxLabel:
                            text: root.theme_label
                            color: app.c_muted
                            halign: "right"
                            size_hint_y: 1
                    BoxLayout:
                        size_hint_y: None
                        height: dp(52)
                        padding: 0, dp(4), 0, dp(14)
                        BoxLayout:
                            id: theme_tiles
                            orientation: "horizontal"
                            spacing: dp(12)

                SectionHeader:
                    title: "Model i odpowiedzi"
                SettingsCard:
                    SettingsRow:
                        RowIcon:
                            name: "sparkle"
                        RowTitle:
                            text: "Model"
                        RowSpinner:
                            id: model_select
                            text: "Automatyczny"
                            values: ("Automatyczny",)
                            picker_title: "Model"
                            open_picker: app.open_choice_picker
                            on_text: app.autosave_from_spinners()
                    RowDivider:
                    SettingsRow:
                        RowIcon:
                            name: "bolt"
                        RowTitle:
                            text: "Tryb odpowiedzi"
                        RowSpinner:
                            id: thinking_mode
                            text: "Tryb zwykły"
                            values: ["Tryb szybki", "Tryb zwykły", "Tryb intensywny"]
                            labels: ["Szybki", "Zwykły", "Dłuższy"]
                            picker_title: "Tryb odpowiedzi"
                            open_picker: app.open_choice_picker
                            on_text: app.autosave_from_spinners()
                    RowDivider:
                    SettingsRow:
                        RowIcon:
                            name: "lines"
                        RowTitle:
                            text: "Długość"
                        RowSpinner:
                            id: response_length
                            text: "Zwykła długość"
                            values: ["Krótka odpowiedź", "Zwykła długość", "Szczegółowa odpowiedź"]
                            labels: ["Krótka", "Zwykła", "Szczegółowa"]
                            picker_title: "Długość odpowiedzi"
                            disabled: thinking_mode.text != "Tryb zwykły"
                            open_picker: app.open_choice_picker
                            on_text: app.autosave_from_spinners()
                    RowDivider:
                    SettingsRow:
                        RowIcon:
                            name: "layers"
                        RowTitle:
                            text: "Dokładniejsza odpowiedź"
                        AnchorLayout:
                            size_hint_x: None
                            width: dp(50)
                            anchor_x: "right"
                            anchor_y: "center"
                            NexusToggle:
                                id: multi_brain
                                text: "Wyłączone"
                                on_text: app.autosave_from_spinners()

                SectionHeader:
                    title: "Profil i instrukcje"
                SettingsCard:
                    padding: dp(16), dp(14)
                    spacing: dp(8)
                    BoxLayout:
                        size_hint_y: None
                        height: dp(26)
                        spacing: dp(12)
                        RowIcon:
                            name: "user"
                        NxLabel:
                            text: "Nazwa asystenta"
                            font_size: "15sp"
                            size_hint_y: 1
                    SettingsField:
                        id: assistant_name
                        hint_text: "np. NEXUS"
                        multiline: False
                        max_chars: 32
                        size_hint_y: None
                        height: dp(48)
                        on_text: app.autosave_profile_fields()
                    Widget:
                        size_hint_y: None
                        height: dp(8)
                    BoxLayout:
                        size_hint_y: None
                        height: dp(26)
                        spacing: dp(12)
                        RowIcon:
                            name: "note"
                        NxLabel:
                            text: "Instrukcje własne"
                            font_size: "15sp"
                            size_hint_y: 1
                    SettingsField:
                        id: custom_instructions
                        hint_text: "np. Odpowiadaj zwięźle i po polsku."
                        multiline: True
                        max_chars: 2000
                        size_hint_y: None
                        height: dp(104)
                        on_text: app.autosave_profile_fields()
                    NxLabel:
                        text: "%d / 2000" % len(custom_instructions.text)
                        halign: "right"
                        color: app.c_hint
                        font_size: "11sp"

                SectionHeader:
                    title: "Pamięć i dane"
                SettingsCard:
                    MemoryRow:
                        on_release: app.open_memory_manager()
                        RowIcon:
                            name: "memory"
                        RowTitle:
                            text: "Pamięć"
                        NxLabel:
                            text: root.memory_summary
                            color: app.c_muted
                            halign: "right"
                            size_hint_y: 1
                            shorten: True
                            shorten_from: "right"
                        Chevron:
                    RowDivider:
                    DangerButton:
                        text: "Wyczyść całą pamięć"
                        on_release: app.confirm_clear_memory()
                    RowDivider:
                    DangerButton:
                        icon: "eraser"
                        text: "Wyczyść aktywną rozmowę"
                        on_release: app.confirm_clear_history()

                SectionHeader:
                    title: "Połączenie"
                SettingsCard:
                    padding: dp(16), dp(14)
                    spacing: dp(10)
                    NxLabel:
                        text: "Adres serwera"
                        font_size: "15sp"
                    SettingsField:
                        id: api_url
                        hint_text: "https://..."
                        multiline: False
                        input_type: "url"
                        font_size: "13sp"
                        padding: dp(12), dp(14)
                        size_hint_y: None
                        height: dp(48)
                        on_text: app.on_api_url_changed(self.text)
                    NxLabel:
                        text: root.url_hint
                        color: NX_DANGER if ("HTTPS" in root.url_hint and "Niezapisane" not in root.url_hint) else app.c_accent_line
                        font_size: "12sp"
                        height: self.texture_size[1] if self.text else 0
                    SettingsButton:
                        text: "Zapisz i sprawdź"
                        primary: True
                        on_release: app.save_connection_settings()
                    SettingsButton:
                        text: "Przywróć adres domyślny"
                        height: dp(40)
                        on_release: app.reset_api_url()
                    NxLabel:
                        text: root.conn_status
                        color: app.c_muted
                        font_size: "12sp"

                SectionHeader:
                    title: "O aplikacji"
                SettingsCard:
                    SettingsRow:
                        RowIcon:
                            name: "info"
                        RowTitle:
                            text: "Wersja"
                        NxLabel:
                            text: root.app_version
                            color: app.c_muted
                            halign: "right"
                            size_hint_y: 1
                    RowDivider:
                    SettingsRow:
                        RowIcon:
                            name: "server"
                        RowTitle:
                            text: "Serwer"
                            size_hint_x: 0.3
                        NxLabel:
                            text: root.server_host
                            color: app.c_muted
                            halign: "right"
                            size_hint_y: 1
                            font_size: "13sp"
                            shorten: True
                            shorten_from: "right"

# ---------- Navigation drawer ----------

<NavScrim>:
    canvas:
        Color:
            rgba: (0, 0, 0, 0.32)
        Rectangle:
            pos: self.pos
            size: self.size

<DrawerItem@ButtonBehavior+BoxLayout>:
    icon: ""
    text: ""
    size_hint_y: None
    height: dp(48)
    padding: dp(12), 0
    spacing: dp(14)
    canvas.before:
        Color:
            rgba: app.c_card_press if self.state == "down" else (0, 0, 0, 0)
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
    RowIcon:
        name: root.icon
    Label:
        text: root.text
        font_size: "16sp"
        color: app.c_text
        halign: "left"
        valign: "middle"
        text_size: self.size

<DrawerProfileRow@ButtonBehavior+BoxLayout>:

<DrawerHint@Label>:
    size_hint_y: None
    height: dp(44)
    font_size: "14sp"
    color: app.c_hint
    halign: "left"
    valign: "middle"
    text_size: self.width - dp(24), self.height
    padding: dp(12), 0, 0, 0

<ConvRow>:
    orientation: "horizontal"
    size_hint_y: None
    height: dp(44)
    padding: dp(12), 0, dp(10), 0
    spacing: dp(8)
    canvas.before:
        Color:
            rgba: app.c_card_press if self.state == "down" else ((app.c_accent[:3] + [0.20]) if root.active else (0, 0, 0, 0))
        RoundedRectangle:
            pos: self.pos
            size: self.size
            radius: [dp(12)]
    Label:
        text: root.title
        font_size: "15sp"
        color: app.c_text
        halign: "left"
        valign: "middle"
        text_size: self.size
        shorten: True
        shorten_from: "right"
    LineIcon:
        name: "pin" if root.pinned else ""
        color: app.c_hint
        size_hint: None, None
        size: (dp(14), dp(14)) if root.pinned else (0, 0)
        pos_hint: {"center_y": 0.5}
        line_width: 1.2

<SettingsDrawer>:
    orientation: "vertical"
    canvas.before:
        # Solid fallback panel (used when the glass snapshot failed).
        Color:
            rgba: ([c * 0.45 for c in app.c_bg[:3]] + [1]) if root.glass_texture is None else (0, 0, 0, 0)
        Rectangle:
            pos: self.pos
            size: self.size
        # Clip the glass layers to the drawer.
        StencilPush
        Rectangle:
            pos: self.pos
            size: self.size
        StencilUse
        # Blurred snapshot of the screen behind, pinned to the window (not to the sliding drawer).
        Color:
            rgba: (1, 1, 1, 1) if root.glass_texture is not None else (0, 0, 0, 0)
        Rectangle:
            texture: root.glass_texture
            pos: 0, 0
            size: Window.size
        # Translucent violet-black tint (#0B0812 at ~0.58).
        Color:
            rgba: (0.043, 0.031, 0.071, 0.58) if root.glass_texture is not None else (0, 0, 0, 0)
        Rectangle:
            pos: self.pos
            size: self.size
        # Faint sheen from the top-left corner.
        Color:
            rgba: (1, 1, 1, 1) if (root.glass_texture is not None and root.glass_sheen is not None) else (0, 0, 0, 0)
        Rectangle:
            texture: root.glass_sheen
            pos: self.pos
            size: self.size
        StencilUnUse
        Rectangle:
            pos: self.pos
            size: self.size
        StencilPop
        # Thin light inner edge on the right border.
        Color:
            rgba: (1, 1, 1, 0.16) if root.glass_texture is not None else app.c_divider[:3] + [0.5]
        Rectangle:
            pos: self.right - dp(1), self.y
            size: dp(1), self.height
    BoxLayout:
        orientation: "vertical"
        size_hint_y: None
        height: self.minimum_height
        padding: dp(12), (dp(10) + app.safe_top), dp(12), dp(4)
        spacing: dp(2)
        DrawerItem:
            icon: "new_chat"
            text: "Nowy czat"
            on_release: app.drawer_new_chat()
        DrawerItem:
            icon: "search"
            text: "Szukaj"
            on_release: app.toggle_drawer_search()
        BoxLayout:
            size_hint_y: None
            height: dp(48) if root.search_open else 0
            opacity: 1 if root.search_open else 0
            padding: dp(0), dp(4), dp(0), dp(2)
            SettingsField:
                id: drawer_search
                hint_text: "Szukaj w rozmowach"
                multiline: False
                max_chars: 60
                disabled: not root.search_open
                on_text: app.refresh_drawer_list()
    Label:
        text: "Czaty"
        font_size: "13sp"
        color: app.c_muted
        size_hint_y: None
        height: dp(44)
        halign: "left"
        valign: "bottom"
        padding: dp(24), 0, 0, 0
        text_size: self.width, self.height
    ScrollView:
        do_scroll_x: False
        bar_width: dp(2)
        bar_color: app.c_divider
        bar_inactive_color: (0, 0, 0, 0)
        BoxLayout:
            id: drawer_list
            orientation: "vertical"
            size_hint_y: None
            height: self.minimum_height
            padding: dp(12), 0, dp(12), dp(12)
            spacing: dp(1)
    DrawerProfileRow:
        id: drawer_profile
        size_hint_y: None
        height: dp(68)
        padding: dp(20), dp(10), dp(20), dp(10)
        spacing: dp(12)
        on_release: app.drawer_open_settings()
        canvas.before:
            Color:
                rgba: app.c_divider[:3] + [0.5]
            Rectangle:
                pos: self.x, self.top - dp(1)
                size: self.width, dp(1)
            Color:
                rgba: app.c_card_press if self.state == "down" else (0, 0, 0, 0)
            Rectangle:
                pos: self.pos
                size: self.width, self.height - dp(1)
        Label:
            text: root.profile_initial
            bold: True
            font_size: "16sp"
            color: (1, 1, 1, 1)
            size_hint: None, None
            size: dp(40), dp(40)
            pos_hint: {"center_y": 0.5}
            canvas.before:
                Color:
                    rgba: (1, 1, 1, 1)
                Ellipse:
                    pos: self.pos
                    size: self.size
                    texture: app.accent_gradient
        Label:
            text: root.profile_name
            font_size: "16sp"
            color: app.c_text
            halign: "left"
            valign: "middle"
            text_size: self.size
            shorten: True
            shorten_from: "right"
        RowIcon:
            name: "gear"
            color: app.c_muted
            size: dp(24), dp(24)
"""
