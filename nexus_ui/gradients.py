"""Small cached vertical-gradient textures (Kivy has no CSS gradients).

Each gradient is a 1xN RGBA texture stretched by the shape that uses it, so the
cost is a handful of tiny textures created once per theme.
"""

from __future__ import annotations

from kivy.graphics.texture import Texture

_CACHE: dict = {}
_STEPS = 64


def _mix(a, b, t):
    return [a[i] + (b[i] - a[i]) * t for i in range(4)]


def vertical_gradient(top, bottom):
    """Texture whose TOP row is ``top`` and BOTTOM row is ``bottom`` (RGBA 0..1)."""
    key = (tuple(round(c, 4) for c in top), tuple(round(c, 4) for c in bottom))
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    top4 = list(top) + [1.0] * (4 - len(top))
    bottom4 = list(bottom) + [1.0] * (4 - len(bottom))
    buf = bytearray()
    for row in range(_STEPS):  # texture row 0 is the bottom
        t = row / float(_STEPS - 1)
        color = _mix(bottom4, top4, t)
        buf.extend(max(0, min(255, int(round(c * 255)))) for c in color)
    texture = Texture.create(size=(1, _STEPS), colorfmt="rgba")
    texture.blit_buffer(bytes(buf), colorfmt="rgba", bufferfmt="ubyte")
    texture.wrap = "clamp_to_edge"
    texture.mag_filter = "linear"
    texture.min_filter = "linear"
    _CACHE[key] = texture
    return texture


def shade(color, factor):
    """Darken (factor<1) or lighten (factor>1) an RGB colour, keeping alpha."""
    rgb = [max(0.0, min(1.0, c * factor)) for c in color[:3]]
    return rgb + [color[3] if len(color) > 3 else 1.0]


def diagonal_sheen(color=(1, 1, 1), alpha=0.10, size=48):
    """Sheen that is brightest in the TOP-LEFT corner and fades to transparent
    toward the bottom-right (used on the glass drawer)."""
    key = ("diag", tuple(round(c, 4) for c in color[:3]), round(alpha, 4), size)
    cached = _CACHE.get(key)
    if cached is not None:
        return cached
    buf = bytearray()
    for row in range(size):  # row 0 is the bottom of the texture
        for col in range(size):
            from_top = 1.0 - row / float(size - 1)
            from_left = 1.0 - col / float(size - 1)
            t = (from_top + from_left) / 2.0
            a = alpha * (t ** 1.6)
            buf.extend(max(0, min(255, int(round(c * 255)))) for c in color[:3])
            buf.append(max(0, min(255, int(round(a * 255)))))
    texture = Texture.create(size=(size, size), colorfmt="rgba")
    texture.blit_buffer(bytes(buf), colorfmt="rgba", bufferfmt="ubyte")
    texture.wrap = "clamp_to_edge"
    texture.mag_filter = "linear"
    texture.min_filter = "linear"
    _CACHE[key] = texture
    return texture
