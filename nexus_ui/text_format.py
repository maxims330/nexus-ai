"""Plain helpers for chat rendering (no Kivy import at module load).

* Keep only characters the bundled fonts can draw: Roboto (default Label font)
  draws ~900 code points; DejaVuSans (also shipped with Kivy) adds arrows,
  check marks, box drawing, ★, ⚠ ... Colour emoji have no glyph in either, so
  they are mapped to a drawable substitute or dropped instead of showing tofu.
* Convert light Markdown to Kivy markup: **bold**, *italic*, `code`, fenced
  code, headings, bullets, rules and pipe tables (rendered as readable blocks).

Regex compilation is defensive: some Android/Python builds reject wide Unicode
ranges in character classes at import time — never brick the APK for that.
"""
from __future__ import annotations

import bisect
import os
import re

from nexus_ui.glyph_coverage import DEJAVU_RANGES, ROBOTO_RANGES

_KEYCAP_RE = re.compile(r"[0-9#*]\uFE0F?\u20E3")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*|__(.+?)__")
_ITALIC_RE = re.compile(r"(?<![\*\w])\*(?![\*\s])(.+?)(?<![\*\s])\*(?![\*\w])")
_BULLET_RE = re.compile(r"^(\s*)[-*+]\s+(.*)$")

try:
    _EMOJI_RE = re.compile(
        "["
        "\U0001F000-\U0001FAFF"  # mahjong .. symbols & pictographs extended-A
        "\U0000FE0F"  # variation selector
        "\U0000200D"  # ZWJ
        "\U000020E3"  # combining enclosing keycap
        "]+",
        flags=re.UNICODE,
    )
except re.error:  # pragma: no cover - exotic Python unicode builds
    _EMOJI_RE = None

# Monospace font bundled with Kivy (used for `code` and ``` blocks).
CODE_FONT = "RobotoMono-Regular"
CODE_COLOR = "c9b6ff"  # light crystalline violet, readable on #09070E
# Bundled with Kivy; draws the symbols Roboto lacks (arrows, ✔, ★, ─ ...).
FALLBACK_FONT = "DejaVuSans"
LABEL_COLOR = "b9a6e8"  # muted violet for table column labels


def _make_lookup(ranges):
    starts = [a for a, _b in ranges]
    ends = [b for _a, b in ranges]

    def covered(cp: int) -> bool:
        i = bisect.bisect_right(starts, cp) - 1
        return i >= 0 and cp <= ends[i]

    return covered


_in_roboto = _make_lookup(ROBOTO_RANGES)
_in_dejavu = _make_lookup(DEJAVU_RANGES)

_FALLBACK_AVAILABLE = None


def fallback_font_available() -> bool:
    """True when Kivy's DejaVuSans.ttf is on disk (always in the APK's Kivy)."""
    global _FALLBACK_AVAILABLE
    if _FALLBACK_AVAILABLE is None:
        try:
            import importlib.util

            spec = importlib.util.find_spec("kivy")
            base = os.path.dirname(spec.origin) if spec and spec.origin else ""
            _FALLBACK_AVAILABLE = bool(base) and os.path.isfile(
                os.path.join(base, "data", "fonts", FALLBACK_FONT + ".ttf")
            )
        except Exception:  # pragma: no cover - defensive
            _FALLBACK_AVAILABLE = False
    return _FALLBACK_AVAILABLE


def set_fallback_font_available(value) -> None:
    """Test hook: force (True/False) or reset (None) fallback-font detection."""
    global _FALLBACK_AVAILABLE
    _FALLBACK_AVAILABLE = value


# Emoji / symbols with a drawable stand-in; first drawable candidate wins.
_SUBSTITUTES = {
    0x2705: ("\u2714", "+"),  # ✅
    0x2611: ("\u2714", "+"),  # ☑
    0x2714: ("\u2714", "+"),  # ✔
    0x2713: ("\u2713", "+"),  # ✓
    0x274C: ("\u2716", "\u00d7"),  # ❌
    0x274E: ("\u2716", "\u00d7"),  # ❎
    0x2716: ("\u2716", "\u00d7"),  # ✖
    0x2717: ("\u2717", "\u00d7"),  # ✗
    0x2718: ("\u2718", "\u00d7"),  # ✘
    0x2B50: ("\u2605", "*"),  # ⭐
    0x1F31F: ("\u2605", "*"),  # 🌟
    0x2605: ("\u2605", "*"),  # ★
    0x2192: ("\u2192", "->"),  # →
    0x27A1: ("\u2192", "->"),  # ➡
    0x2190: ("\u2190", "<-"),  # ←
    0x2B05: ("\u2190", "<-"),  # ⬅
    0x2194: ("\u2194", "<->"),  # ↔
    0x21D2: ("\u21d2", "=>"),  # ⇒
    0x2191: ("\u2191", "^"),  # ↑
    0x2B06: ("\u2191", "^"),  # ⬆
    0x2193: ("\u2193", "v"),  # ↓
    0x2B07: ("\u2193", "v"),  # ⬇
    0x25CF: ("\u2022",),  # ●
    0x25AA: ("\u2022",),  # ▪
    0x25A0: ("\u2022",),  # ■
    0x25E6: ("\u2022",),  # ◦
    0x25B8: ("\u2022",),  # ▸
    0x25BA: ("\u2022",),  # ►
    0x2500: ("\u2500", "\u2014"),  # ─
    0x2501: ("\u2500", "\u2014"),  # ━
    0x26A0: ("\u26a0", "!"),  # ⚠
    0x2757: ("!",),  # ❗
    0x2755: ("!",),  # ❕
    0x2753: ("?",),  # ❓
    0x2754: ("?",),  # ❔
    0x2764: ("\u2764",),  # ❤ (dropped when no fallback font)
}


def _drawable(ch: str) -> bool:
    cp = ord(ch)
    if ch.isspace() or _in_roboto(cp):
        return True
    return fallback_font_available() and _in_dejavu(cp)


def drawable_text(text: str) -> str:
    """Replace or drop every character the bundled fonts cannot draw."""
    if not text:
        return ""
    out = []
    for ch in text:
        cp = ord(ch)
        candidates = _SUBSTITUTES.get(cp)
        if candidates is not None:
            for cand in candidates:
                if all(_drawable(c) for c in cand):
                    out.append(cand)
                    break
            continue
        if _drawable(ch):
            out.append(ch)
    return "".join(out)


def _wrap_fallback(markup: str) -> str:
    """Draw runs of non-Roboto characters with DejaVuSans (markup tags are ASCII)."""
    if not markup or not fallback_font_available():
        return markup
    out = []
    run = []
    for ch in markup:
        if not ch.isspace() and not _in_roboto(ord(ch)):
            run.append(ch)
            continue
        if run:
            out.append("[font={}]{}[/font]".format(FALLBACK_FONT, "".join(run)))
            run = []
        out.append(ch)
    if run:
        out.append("[font={}]{}[/font]".format(FALLBACK_FONT, "".join(run)))
    return "".join(out)


def _drop_emoji(text: str) -> str:
    out = _KEYCAP_RE.sub("", text or "")
    if _EMOJI_RE is not None:
        out = _EMOJI_RE.sub("", out)
    return drawable_text(out)


def strip_emoji(text: str) -> str:
    """Drop emoji/keycaps and anything undrawable; tidy the leftover spaces."""
    if not text:
        return ""
    out = _drop_emoji(text)
    out = re.sub(r"[^\S\n]{2,}", " ", out)
    return out.strip()


def _escape_markup(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("[", "&bl;")
        .replace("]", "&br;")
    )


def plain_display(text: str) -> str:
    """User-typed text: no Markdown, only drawable glyphs, escaped for markup."""
    cleaned = _drop_emoji(text or "")
    return _wrap_fallback(_escape_markup(cleaned))


_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_FENCE_RE = re.compile(r"^\s*```")
_HR_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
_TABLE_SEP_RE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _inline(line: str) -> str:
    """Bold / italic / `code` on one line, everything else escaped."""
    placeholders = []

    def _hold(markup_chunk: str) -> str:
        placeholders.append(markup_chunk)
        return "\x00PH{}\x00".format(len(placeholders) - 1)

    def _restore(chunk: str) -> str:
        # Placeholders may nest (bold containing code); resolve innermost-last.
        for _ in range(4):
            if "\x00PH" not in chunk:
                break
            for index, held in enumerate(placeholders):
                chunk = chunk.replace("\x00PH{}\x00".format(index), held)
        return chunk

    work = _INLINE_CODE_RE.sub(
        lambda m: _hold(
            "[font={}][color={}]{}[/color][/font]".format(
                CODE_FONT, CODE_COLOR, _escape_markup(m.group(1))
            )
        ),
        line,
    )

    def _bold(m):
        inner = m.group(1) if m.group(1) is not None else m.group(2)
        inner = _ITALIC_RE.sub(lambda im: "\x01" + im.group(1) + "\x02", inner)
        inner = _escape_markup(inner).replace("\x01", "[i]").replace("\x02", "[/i]")
        return _hold("[b]" + inner + "[/b]")

    work = _BOLD_RE.sub(_bold, work)
    work = _ITALIC_RE.sub(lambda m: _hold("[i]" + _escape_markup(m.group(1)) + "[/i]"), work)
    work = _escape_markup(work)
    return _restore(work)


def _split_row(line: str) -> list:
    body = line.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    cells = re.split(r"(?<!\\)\|", body)
    return [cell.strip().replace("\\|", "|") for cell in cells]


def _is_table_start(lines: list, index: int) -> bool:
    if index + 1 >= len(lines):
        return False
    head, sep = lines[index], lines[index + 1]
    return (
        "|" in head
        and "|" in sep
        and bool(_TABLE_SEP_RE.match(sep))
        and len(_split_row(head)) > 1
    )


def _render_table(header: list, rows: list) -> list:
    """Each row becomes a block: bold first cell, then 'Label: value' lines."""
    labels = [_inline(strip_emoji(h)) for h in header]
    out = []
    for row_index, row in enumerate(rows):
        cells = [strip_emoji(c) for c in row]
        if not any(cells):
            continue
        if row_index and len(labels) > 2:
            out.append("")
        if len(labels) <= 1:
            out.append(_inline(cells[0]))
            continue
        title = _inline(cells[0] if cells else "").replace("[b]", "").replace("[/b]", "")
        rest = list(zip(labels[1:], cells[1:] + [""] * max(0, len(labels) - len(cells))))
        if len(labels) == 2:
            out.append("[b]{}[/b]: {}".format(title, _inline(rest[0][1]) if rest else ""))
            continue
        out.append("[b]{}[/b]".format(title))
        for label, value in rest:
            if not value:
                continue
            label_markup = label.replace("[b]", "").replace("[/b]", "")
            out.append("   [color={}]{}:[/color] {}".format(LABEL_COLOR, label_markup, _inline(value)))
    return out


def markdown_to_markup(text: str) -> str:
    """Convert a subset of Markdown to Kivy Label markup.

    Supported: **bold** / __bold__, *italic*, `code`, ``` code blocks ```,
    # headings, - / * / + bullets (with nesting), --- rules and | pipe | tables.
    An unclosed ``` (still streaming) renders as code.
    """
    if not text:
        return ""
    out = []
    in_code = False
    lines = text.strip("\n").split("\n")
    i = 0
    while i < len(lines):
        raw_line = lines[i]
        if _FENCE_RE.match(raw_line):
            in_code = not in_code
            i += 1
            continue
        if in_code:
            # Keep indentation inside code blocks; only drop undrawable glyphs.
            line = _drop_emoji(raw_line.rstrip())
            out.append(
                "[font={}][color={}]{}[/color][/font]".format(
                    CODE_FONT, CODE_COLOR, _escape_markup(line) or " "
                )
            )
            i += 1
            continue
        if _is_table_start(lines, i):
            header = _split_row(lines[i])
            rows = []
            i += 2
            while i < len(lines) and "|" in lines[i] and lines[i].strip():
                rows.append(_split_row(lines[i]))
                i += 1
            if out and out[-1] != "":
                out.append("")
            out.extend(_render_table(header, rows))
            if i < len(lines) and lines[i].strip():
                out.append("")
            continue
        i += 1
        if _HR_RE.match(raw_line):
            out.append("[color=4a3a6a]" + drawable_text("\u2500" * 18) + "[/color]")
            continue
        line = strip_emoji(raw_line) if raw_line.strip() else ""
        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            size = {1: "19sp", 2: "17sp"}.get(level, "16sp")
            title = _inline(heading.group(2)).replace("[b]", "").replace("[/b]", "")
            out.append("[size={}][b]{}[/b][/size]".format(size, title))
            continue
        bullet = _BULLET_RE.match(drawable_text(raw_line.rstrip()))
        if bullet and bullet.group(2).strip():
            indent = len(bullet.group(1).replace("\t", "    "))
            pad = "    " * min(3, indent // 2)
            out.append(pad + "\u2022 " + _inline(strip_emoji(bullet.group(2))))
            continue
        out.append(_inline(line))
    return _wrap_fallback("\n".join(out).strip("\n"))


def format_chat_text(text: str) -> str:
    return markdown_to_markup(text or "")
