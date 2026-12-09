"""Static "liquid glass" backdrop for the navigation drawer.

When the drawer opens, the screen behind it is snapshotted once into a small
framebuffer, blurred once (separable Gaussian, two passes) and the result is
kept as a texture that the drawer draws under a translucent violet-black tint.
Nothing is re-rendered per frame, so the cost on Android is one snapshot plus
two small blur passes per open.

Every step is wrapped so that any failure (no FBO, shader compile error, ...)
returns ``None`` and the drawer falls back to its solid panel.
"""

from __future__ import annotations

SNAPSHOT_SCALE = 0.5  # half resolution: cheap, and smooth when stretched back
BLUR_RADIUS = 10.0  # in snapshot pixels (about 20 px on screen)


def _detach(widget):
    parent = widget.parent
    if parent is None:
        return None, -1
    index = parent.canvas.indexof(widget.canvas)
    if index > -1:
        parent.canvas.remove(widget.canvas)
    return parent, index


def _reattach(widget, parent, index):
    if parent is not None and index > -1:
        parent.canvas.insert(index, widget.canvas)


def _snapshot(widget, scale):
    """Render ``widget`` (and its children) into an FBO at ``scale``."""
    from kivy.graphics import ClearBuffers, ClearColor, Fbo, Scale, Translate

    width = max(1, int(widget.width * scale))
    height = max(1, int(widget.height * scale))
    parent, index = _detach(widget)
    try:
        fbo = Fbo(size=(width, height), with_stencilbuffer=True)
        with fbo:
            ClearColor(0, 0, 0, 1)
            ClearBuffers()
            # No vertical flip here: in the desktop GL test the FBO content already comes out
            # upright (the export_as_image-style Scale(1, -1) mirrored it).
            Scale(scale, scale, 1)
            Translate(-widget.x, -widget.y, 0)
        fbo.add(widget.canvas)
        fbo.draw()
        fbo.remove(widget.canvas)
    finally:
        _reattach(widget, parent, index)
    texture = fbo.texture
    texture.wrap = "clamp_to_edge"
    texture.mag_filter = "linear"
    texture.min_filter = "linear"
    return fbo


_MAX_TEXEL = 3.0  # keep neighbouring taps within ~3 texels so the 9-tap kernel stays smooth


def _blur_glsl(horizontal, taps_step):
    axis = "vec2({0}, tex_coords.y)" if horizontal else "vec2(tex_coords.x, {0})"
    res = "resolution.x" if horizontal else "resolution.y"
    weights = {0: 0.16, 1: 0.15, 2: 0.12, 3: 0.09, 4: 0.05}
    lines = [
        "vec4 effect(vec4 color, sampler2D texture, vec2 tex_coords, vec2 coords)",
        "{",
        "    float dt = %r / %s;" % (float(taps_step), res),
        "    vec4 sum = vec4(0.0);",
    ]
    for k in range(-4, 5):
        offset = "tex_coords.%s %s %0.1f*dt" % ("x" if horizontal else "y", "+" if k >= 0 else "-", abs(k))
        lines.append("    sum += texture2D(texture, %s) * %0.2f;" % (axis.format(offset), weights[abs(k)]))
    lines += ["    return vec4(sum.xyz, 1.0);", "}", ""]
    return "\n".join(lines)


def _blur_pass(source_texture, size, glsl):
    from kivy.graphics import Color, Rectangle
    from kivy.uix.effectwidget import (
        EffectFbo,
        shader_footer_effect,
        shader_header,
        shader_uniforms,
    )

    fbo = EffectFbo(size=size)
    fbo.set_fs(shader_header + shader_uniforms + glsl + shader_footer_effect)
    with fbo:
        Color(1, 1, 1, 1)
        Rectangle(texture=source_texture, pos=(0, 0), size=size)
    fbo["resolution"] = [float(size[0]), float(size[1])]
    fbo.draw()
    texture = fbo.texture
    texture.wrap = "clamp_to_edge"
    texture.mag_filter = "linear"
    texture.min_filter = "linear"
    return fbo


def _blur(texture, size, radius):
    """Separable Gaussian blur; splits large radii into repeated small passes."""
    passes = max(1, int(-(-radius // _MAX_TEXEL)))  # ceil
    step = (radius / passes) / 4.0  # kernel spans +-4 taps
    current = texture
    keep = []
    for horizontal in (True, False):
        for _ in range(passes):
            fbo = _blur_pass(current, size, _blur_glsl(horizontal, step))
            keep.append(fbo)
            current = fbo.texture
    return current, keep


def make_glass_texture(widget, scale: float = SNAPSHOT_SCALE, radius: float = BLUR_RADIUS):
    """Return a blurred snapshot texture of ``widget`` or ``None`` on failure.

    The returned object keeps references to the framebuffers so their textures
    stay alive.
    """
    try:
        if widget.width < 2 or widget.height < 2:
            return None
        snapshot = _snapshot(widget, scale)
        size = tuple(snapshot.size)
        blurred, passes = _blur(snapshot.texture, size, radius)
        result = GlassTexture(blurred)
        result.keep = tuple([snapshot] + passes)
        return result
    except Exception as exc:  # noqa: BLE001 - glass is optional eye candy
        try:
            from kivy.logger import Logger

            Logger.warning("NEXUS glass: falling back to solid drawer (%s)", exc)
        except Exception:
            pass
        return None


class GlassTexture:
    """Holder for the blurred texture (plus the FBOs that own it)."""

    def __init__(self, texture):
        self.texture = texture
        self.keep = ()
