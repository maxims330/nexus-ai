"""Plain helpers for chat bubble rendering (no Kivy).

Strip emoji/keycaps that Inter cannot draw, and convert light Markdown to
Kivy markup (``[b]`` / ``[i]`` / newlines).

Regex compilation is defensive: some Android/Python builds reject wide Unicode
ranges in character classes at import time — never brick the APK for that.
"""
from __future__ import annotations

import re

_KEYCAP_RE = re.compile(r"[0-9#*]\uFE0F?\u20E3")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_BULLET_RE = re.compile(r"(?m)^\s*[-*]\s+")

try:
    _EMOJI_RE = re.compile(
        "["
        "\U0001F1E0-\U0001F1FF"  # flags
        "\U0001F300-\U0001F9FF"  # misc pictographs (kept under U+1FA00 for safety)
        "\U00002700-\U000027BF"  # dingbats
        "\U00002600-\U000026FF"  # misc symbols
        "\U0000FE0F"  # variation selector
        "\U0000200D"  # ZWJ
        "\U000020E3"  # combining enclosing keycap
        "]+",
        flags=re.UNICODE,
    )
except re.error:  # pragma: no cover - exotic Python unicode builds
    _EMOJI_RE = None


def _drop_emoji(text: str) -> str:
    out = _KEYCAP_RE.sub("", text or "")
    if _EMOJI_RE is not None:
        return _EMOJI_RE.sub("", out)
    return "".join(ch for ch in out if ord(ch) < 0x10000 or ch.isspace())


def strip_emoji(text: str) -> str:
    if not text:
        return ""
    out = _KEYCAP_RE.sub("", text)
    if _EMOJI_RE is not None:
        out = _EMOJI_RE.sub("", out)
    else:
        # Fallback: drop non-BMP characters that usually render as boxes.
        out = "".join(ch for ch in out if ord(ch) < 0x10000 or ch.isspace())
    out = re.sub(r"[^\S\n]{2,}", " ", out)
    return out.strip()


def _escape_markup(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("[", "&bl;")
        .replace("]", "&br;")
    )


_HEADING_RE = re.compile(r"^\s{0,3}(#{1,6})\s+(.+?)\s*#*\s*$")
_INLINE_CODE_RE = re.compile(r"`([^`\n]+)`")
_FENCE_RE = re.compile(r"^\s*```")
_HR_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")

# Monospace font bundled with Kivy (used for `code` and ``` blocks).
CODE_FONT = "RobotoMono-Regular"
CODE_COLOR = "c9b6ff"  # light crystalline violet, readable on #09070E


def _inline(line: str) -> str:
    """Bold / italic / `code` on one line, everything else escaped."""
    placeholders = []

    def _hold(markup_chunk: str) -> str:
        placeholders.append(markup_chunk)
        return "\x00PH{}\x00".format(len(placeholders) - 1)

    work = _INLINE_CODE_RE.sub(
        lambda m: _hold(
            "[font={}][color={}]{}[/color][/font]".format(
                CODE_FONT, CODE_COLOR, _escape_markup(m.group(1))
            )
        ),
        line,
    )
    work = _BOLD_RE.sub(lambda m: _hold("[b]" + _escape_markup(m.group(1)) + "[/b]"), work)
    work = _ITALIC_RE.sub(lambda m: _hold("[i]" + _escape_markup(m.group(1)) + "[/i]"), work)
    work = _escape_markup(work)
    work = _BULLET_RE.sub("• ", work)
    for index, chunk in enumerate(placeholders):
        work = work.replace("\x00PH{}\x00".format(index), chunk)
    return work


def markdown_to_markup(text: str) -> str:
    """Convert a subset of Markdown to Kivy Label markup.

    Supported: **bold**, *italic*, `code`, ``` code blocks ```, # headings,
    - / * bullets, --- rules. An unclosed ``` (still streaming) renders as code.
    """
    if not text:
        return ""
    out = []
    in_code = False
    for raw_line in text.strip("\n").split("\n"):
        if _FENCE_RE.match(raw_line):
            in_code = not in_code
            continue
        if in_code:
            # Keep indentation inside code blocks; only drop undrawable emoji.
            line = _drop_emoji(raw_line.rstrip())
            out.append(
                "[font={}][color={}]{}[/color][/font]".format(
                    CODE_FONT, CODE_COLOR, _escape_markup(line) or " "
                )
            )
            continue
        line = strip_emoji(raw_line)
        heading = _HEADING_RE.match(line)
        if heading:
            level = len(heading.group(1))
            size = {1: "19sp", 2: "17sp"}.get(level, "16sp")
            out.append("[size={}][b]{}[/b][/size]".format(size, _inline(heading.group(2)).replace("[b]", "").replace("[/b]", "")))
            continue
        if _HR_RE.match(line):
            out.append("[color=4a3a6a]" + "\u2500" * 18 + "[/color]")
            continue
        out.append(_inline(line))
    return "\n".join(out).strip("\n")


def format_chat_text(text: str) -> str:
    return markdown_to_markup(text or "")
