"""Simple line icons drawn with canvas instructions (no icon font needed).

Every icon is a list of primitives in a unit square (0..1, origin bottom-left):
  ("poly", [x, y, x, y, ...], closed)   polyline / polygon
  ("circle", cx, cy, r)                 outline circle
  ("ellipse", cx, cy, rx, ry)           outline ellipse
  ("arc", cx, cy, r, start_deg, end_deg) outline arc (0 deg = 3 o'clock)
  ("dot", cx, cy, r)                    filled dot
Kivy-free on purpose: the data can be unit-tested without a display.
"""

import math


def _gear():
    pts = []
    teeth = 8
    for i in range(teeth):
        base = i * 360.0 / teeth
        for off, r in ((-12, 0.30), (-8, 0.42), (8, 0.42), (12, 0.30)):
            a = math.radians(base + off)
            pts += [0.5 + r * math.cos(a), 0.5 + r * math.sin(a)]
    return [("poly", pts, True), ("circle", 0.5, 0.5, 0.13)]


def _corner(cx, cy, r, a0, a1, steps=5):
    pts = []
    for k in range(steps + 1):
        a = math.radians(a0 + (a1 - a0) * k / steps)
        pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return pts


def _new_chat():
    x0, y0, x1, y1, r = 0.16, 0.16, 0.84, 0.84, 0.12
    path = [0.52, y1]
    path += _corner(x0 + r, y1 - r, r, 90, 180)
    path += _corner(x0 + r, y0 + r, r, 180, 270)
    path += _corner(x1 - r, y0 + r, r, 270, 360)
    path += [x1, 0.46]
    pencil = [0.38, 0.38, 0.4226, 0.5074, 0.7576, 0.8424, 0.8424, 0.7576, 0.5074, 0.4226]
    return [("poly", path, False), ("poly", pencil, True)]


def _rrect(x0, y0, x1, y1, r=0.07):
    pts = []
    for cx, cy, a0 in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for k in range(5):
            a = math.radians(a0 + k * 22.5)
            pts += [cx + r * math.cos(a), cy + r * math.sin(a)]
    return ("poly", pts, True)


def sparkle_points(cx=0.5, cy=0.5, outer=0.46, inner=0.13):
    """Four-point star as (x, y) pairs, outer/inner alternating."""
    pts = []
    for i in range(8):
        a = math.radians(90 + i * 45)
        r = outer if i % 2 == 0 else inner
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _flat(points):
    out = []
    for x, y in points:
        out += [x, y]
    return out


ICONS = {
    "menu": [("poly", [0.14, 0.64, 0.86, 0.64], False), ("poly", [0.14, 0.36, 0.60, 0.36], False)],
    "back": [("poly", [0.82, 0.5, 0.18, 0.5], False), ("poly", [0.46, 0.76, 0.18, 0.5, 0.46, 0.24], False)],
    "chevron_right": [("poly", [0.36, 0.78, 0.64, 0.5, 0.36, 0.22], False)],
    "chevron_down": [("poly", [0.22, 0.62, 0.5, 0.34, 0.78, 0.62], False)],
    "plus": [("poly", [0.5, 0.18, 0.5, 0.82], False), ("poly", [0.18, 0.5, 0.82, 0.5], False)],
    "arrow_up": [("poly", [0.5, 0.18, 0.5, 0.82], False), ("poly", [0.24, 0.55, 0.5, 0.82, 0.76, 0.55], False)],
    "gear": _gear(),
    "search": [("circle", 0.44, 0.56, 0.26), ("poly", [0.63, 0.37, 0.82, 0.18], False)],
    "new_chat": _new_chat(),
    "sparkle": [("poly", _flat(sparkle_points()), True)],
    "contrast": [("circle", 0.5, 0.5, 0.34), ("poly", [0.5, 0.16, 0.5, 0.84], False), ("poly", [0.5, 0.84, 0.68, 0.76, 0.76, 0.5, 0.68, 0.24, 0.5, 0.16], False)],
    "lines": [("poly", [0.18, 0.74, 0.82, 0.74], False), ("poly", [0.18, 0.5, 0.64, 0.5], False), ("poly", [0.18, 0.26, 0.5, 0.26], False)],
    "bolt": [("poly", [0.56, 0.86, 0.26, 0.46, 0.5, 0.46, 0.42, 0.14, 0.74, 0.58, 0.5, 0.58, 0.56, 0.86], True)],
    "layers": [("poly", [0.5, 0.84, 0.16, 0.66, 0.5, 0.48, 0.84, 0.66, 0.5, 0.84], True), ("poly", [0.16, 0.46, 0.5, 0.28, 0.84, 0.46], False), ("poly", [0.16, 0.28, 0.5, 0.1, 0.84, 0.28], False)],
    "user": [("circle", 0.5, 0.66, 0.15), ("arc", 0.5, 0.18, 0.32, 20, 160)],
    "note": [_rrect(0.2, 0.14, 0.8, 0.86), ("poly", [0.34, 0.64, 0.66, 0.64], False), ("poly", [0.34, 0.46, 0.66, 0.46], False), ("poly", [0.34, 0.28, 0.5, 0.28], False)],
    "memory": [_rrect(0.26, 0.26, 0.74, 0.74, 0.06), ("poly", [0.4, 0.26, 0.4, 0.12], False), ("poly", [0.6, 0.26, 0.6, 0.12], False), ("poly", [0.4, 0.74, 0.4, 0.88], False), ("poly", [0.6, 0.74, 0.6, 0.88], False), ("poly", [0.26, 0.4, 0.12, 0.4], False), ("poly", [0.26, 0.6, 0.12, 0.6], False), ("poly", [0.74, 0.4, 0.88, 0.4], False), ("poly", [0.74, 0.6, 0.88, 0.6], False)],
    "trash": [("poly", [0.16, 0.76, 0.84, 0.76], False), ("poly", [0.38, 0.76, 0.38, 0.86, 0.62, 0.86, 0.62, 0.76], False), ("poly", [0.24, 0.76, 0.28, 0.14, 0.72, 0.14, 0.76, 0.76], False), ("poly", [0.42, 0.6, 0.42, 0.3], False), ("poly", [0.58, 0.6, 0.58, 0.3], False)],
    "eraser": [("poly", [0.16, 0.76, 0.84, 0.76], False), ("poly", [0.24, 0.76, 0.28, 0.14, 0.72, 0.14, 0.76, 0.76], False)],
    "globe": [("circle", 0.5, 0.5, 0.34), ("ellipse", 0.5, 0.5, 0.14, 0.34), ("poly", [0.16, 0.5, 0.84, 0.5], False)],
    "info": [("circle", 0.5, 0.5, 0.34), ("poly", [0.5, 0.46, 0.5, 0.7], False), ("dot", 0.5, 0.3, 0.025)],
    "server": [_rrect(0.16, 0.56, 0.84, 0.84, 0.06), _rrect(0.16, 0.16, 0.84, 0.44, 0.06), ("dot", 0.3, 0.7, 0.025), ("dot", 0.3, 0.3, 0.025)],
    "refresh": [("arc", 0.5, 0.5, 0.3, 40, 340), ("poly", [0.5, 0.88, 0.7, 0.78, 0.52, 0.64], False)],
    "check": [("poly", [0.2, 0.52, 0.42, 0.3, 0.8, 0.7], False)],
    "dots": [("dot", 0.22, 0.5, 0.05), ("dot", 0.5, 0.5, 0.05), ("dot", 0.78, 0.5, 0.05)],
    "pin": [("poly", [0.5, 0.1, 0.5, 0.5], False), ("poly", [0.3, 0.5, 0.7, 0.5, 0.64, 0.84, 0.36, 0.84, 0.3, 0.5], True)],
    "rename": [("poly", [0.26, 0.2, 0.34, 0.42, 0.72, 0.8, 0.8, 0.72, 0.42, 0.34, 0.26, 0.2], True), ("poly", [0.5, 0.16, 0.84, 0.16], False)],
    # Filled rounded square on the send button while an answer streams (Stop).
    "stop": [("rect", 0.0, 0.0, 1.0, 1.0, 0.18)],
    "share": [("circle", 0.72, 0.78, 0.11), ("circle", 0.28, 0.5, 0.11), ("circle", 0.72, 0.22, 0.11), ("poly", [0.38, 0.56, 0.62, 0.72], False), ("poly", [0.38, 0.44, 0.62, 0.28], False)],
    "copy": [_rrect(0.34, 0.34, 0.84, 0.84, 0.06), ("poly", [0.26, 0.66, 0.16, 0.66, 0.16, 0.16, 0.66, 0.16, 0.66, 0.26], False)],
    "close": [("poly", [0.28, 0.28, 0.72, 0.72], False), ("poly", [0.28, 0.72, 0.72, 0.28], False)],
    "image": [_rrect(0.14, 0.2, 0.86, 0.8, 0.06), ("poly", [0.2, 0.28, 0.42, 0.52, 0.56, 0.38, 0.66, 0.48, 0.8, 0.3], False), ("circle", 0.66, 0.64, 0.06)],
}


def sparkle_vertices(x, y, w, h):
    """Mesh vertices (x, y, u, v) for a filled star as a triangle fan."""
    verts = [x + w * 0.5, y + h * 0.5, 0.5, 0.5]
    pts = sparkle_points()
    for px, py in pts + [pts[0]]:
        verts += [x + px * w, y + py * h, 0.5, py]
    return verts


def sparkle_indices():
    return list(range(10))
