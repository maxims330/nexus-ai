"""NEXUS AI — indigo / violet dark design system."""
from __future__ import annotations

THEMES = {
"mint":{"label":"INDIGO CORE","bg":(0.018,0.012,0.040,1.0),"panel":(0.035,0.024,0.075,1.0),"card":(0.060,0.040,0.115,1.0),"card_press":(0.095,0.065,0.175,1.0),"accent":(0.285,0.185,0.690,1.0),"accent_press":(0.375,0.255,0.820,1.0),"accent_line":(0.665,0.555,1.000,0.98),"text":(0.955,0.945,1.000,1.0),"muted":(0.665,0.625,0.805,1.0),"hint":(0.430,0.385,0.575,1.0),"cursor":(0.710,0.625,1.000,1.0),"user_bar":(0.335,0.235,0.680,0.92),"assistant_bar":(0.625,0.510,1.000,0.98),"divider":(0.255,0.190,0.440,0.88),"overlay":(0,0,0,0.62),"splash_tint":(1,1,1,0.94),"chat_tint":(1,1,1,0.72)},
"reactor":{"label":"VIOLET PULSE","bg":(0.014,0.010,0.032,1.0),"panel":(0.030,0.018,0.060,1.0),"card":(0.055,0.030,0.095,1.0),"card_press":(0.095,0.050,0.155,1.0),"accent":(0.390,0.155,0.690,1.0),"accent_press":(0.500,0.205,0.820,1.0),"accent_line":(0.800,0.555,1.000,0.98),"text":(0.970,0.935,1.000,1.0),"muted":(0.705,0.590,0.790,1.0),"hint":(0.470,0.355,0.560,1.0),"cursor":(0.820,0.560,1.000,1.0),"user_bar":(0.420,0.220,0.570,0.90),"assistant_bar":(0.750,0.480,0.980,0.96),"divider":(0.300,0.155,0.410,0.86),"overlay":(0,0,0,0.62),"splash_tint":(1,1,1,0.94),"chat_tint":(1,1,1,0.72)},
"obsidian":{"label":"MIDNIGHT","bg":(0.008,0.008,0.022,1.0),"panel":(0.020,0.020,0.050,1.0),"card":(0.038,0.035,0.078,1.0),"card_press":(0.070,0.060,0.125,1.0),"accent":(0.245,0.190,0.590,1.0),"accent_press":(0.330,0.255,0.730,1.0),"accent_line":(0.570,0.510,0.920,0.96),"text":(0.940,0.935,0.985,1.0),"muted":(0.595,0.590,0.735,1.0),"hint":(0.385,0.375,0.510,1.0),"cursor":(0.650,0.590,0.980,1.0),"user_bar":(0.270,0.220,0.540,0.90),"assistant_bar":(0.540,0.470,0.900,0.96),"divider":(0.190,0.165,0.355,0.88),"overlay":(0,0,0,0.66),"splash_tint":(1,1,1,0.94),"chat_tint":(1,1,1,0.72)},
"ember":{"label":"AMETHYST","bg":(0.022,0.010,0.038,1.0),"panel":(0.045,0.020,0.075,1.0),"card":(0.075,0.035,0.120,1.0),"card_press":(0.120,0.055,0.185,1.0),"accent":(0.445,0.205,0.650,1.0),"accent_press":(0.555,0.275,0.780,1.0),"accent_line":(0.840,0.625,1.000,0.98),"text":(0.975,0.945,1.000,1.0),"muted":(0.735,0.625,0.810,1.0),"hint":(0.500,0.385,0.575,1.0),"cursor":(0.865,0.650,1.000,1.0),"user_bar":(0.460,0.245,0.600,0.90),"assistant_bar":(0.805,0.575,0.970,0.96),"divider":(0.335,0.175,0.440,0.88),"overlay":(0,0,0,0.62),"splash_tint":(1,1,1,0.94),"chat_tint":(1,1,1,0.72)},
"phantom":{"label":"DEEP SPACE","bg":(0.010,0.012,0.040,1.0),"panel":(0.020,0.030,0.085,1.0),"card":(0.035,0.050,0.125,1.0),"card_press":(0.060,0.085,0.185,1.0),"accent":(0.190,0.265,0.720,1.0),"accent_press":(0.255,0.355,0.850,1.0),"accent_line":(0.500,0.620,1.000,0.98),"text":(0.935,0.955,1.000,1.0),"muted":(0.570,0.650,0.840,1.0),"hint":(0.355,0.435,0.615,1.0),"cursor":(0.555,0.680,1.000,1.0),"user_bar":(0.230,0.330,0.660,0.90),"assistant_bar":(0.470,0.620,1.000,0.96),"divider":(0.160,0.235,0.475,0.88),"overlay":(0,0,0,0.64),"splash_tint":(1,1,1,0.94),"chat_tint":(1,1,1,0.72)}
}
DEFAULT_THEME="mint"
THEME_ORDER=("mint","reactor","obsidian","ember","phantom")

def normalize_theme(key: str | None) -> str:
    value=str(key or DEFAULT_THEME).strip().lower()
    if value=="bloodline": return "ember"
    return value if value in THEMES else DEFAULT_THEME

def theme_labels() -> tuple[str,...]:
    return tuple(THEMES[name]["label"] for name in THEME_ORDER)

def label_to_key(label: str) -> str:
    wanted=str(label or "").strip().upper()
    for key,data in THEMES.items():
        if data["label"]==wanted: return key
    return DEFAULT_THEME
