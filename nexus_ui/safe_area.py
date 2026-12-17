"""Android system bar insets so UI does not sit under the clock / battery.

Kivy often draws edge-to-edge; without a top inset the chat header collides
with the status bar. Heights are returned in Kivy pixels (same units as
widget padding), not wrapped in ``dp()`` again.
"""

from __future__ import annotations


def _is_android() -> bool:
    try:
        from kivy.utils import platform

        return platform == "android"
    except Exception:
        return False


def _android_dimen_px(name: str) -> float:
    try:
        from jnius import autoclass  # type: ignore

        activity = autoclass("org.kivy.android.PythonActivity").mActivity
        if activity is None:
            return 0.0
        resources = activity.getResources()
        res_id = resources.getIdentifier(name, "dimen", "android")
        if res_id <= 0:
            return 0.0
        return float(resources.getDimensionPixelSize(res_id))
    except Exception:
        return 0.0


def _fallback_top_px() -> float:
    try:
        from kivy.metrics import dp

        return float(dp(28))
    except Exception:
        return 28.0


def system_insets() -> tuple[float, float]:
    """Return ``(safe_top, safe_bottom)`` in Kivy pixels.

    On non-Android platforms both are 0. On Android, fall back to a modest
    top inset when the status-bar dimen cannot be read (notch / OEM quirks).
    """
    if not _is_android():
        return 0.0, 0.0

    top = _android_dimen_px("status_bar_height")
    bottom = _android_dimen_px("navigation_bar_height")
    if top <= 0:
        top = _fallback_top_px()
    return top, bottom
