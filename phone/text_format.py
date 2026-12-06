"""Plain helpers for chat bubble rendering (no Kivy).

Strip emoji/keycaps that Inter cannot draw, and convert light Markdown to
Kivy markup (``[b]`` / ``[i]`` / newlines).
"""
from __future__ import annotations

import re

# Broad emoji / symbol ranges + keycap sequences (digit/hash/star + FE0F + 20E3).
_EMOJI_RE = re.compile(
    "["
    "\U0001F1E0-\U0001F1FF"  # flags
    "\U0001F300-\U0001FAFF"  # misc pictographs / supplemental
    "\U00002700-\U000027BF"  # dingbats
    "\U00002600-\U000026FF"  # misc symbols
    "\U00002300-\U000023FF"  # technical
    "\U00002B00-\U00002BFF"
    "\U0000FE0F"  # variation selector
    "\U0000200D"  # ZWJ
    "\U000020E3"  # combining enclosing keycap
    "]+",
    flags=re.UNICODE,
)
_KEYCAP_RE = re.compile(r"[0-9#*]\uFE0F?\u20E3")
_BOLD_RE = re.compile(r"\*\*(.+?)\*\*")
_ITALIC_RE = re.compile(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)")
_BULLET_RE = re.compile(r"(?m)^\s*[-*]\s+")


def strip_emoji(text: str) -> str:
    if not text:
        return ""
    out = _KEYCAP_RE.sub("", text)
    out = _EMOJI_RE.sub("", out)
    # Collapse leftover double spaces from removals, keep newlines.
    out = re.sub(r"[^\S\n]{2,}", " ", out)
    return out.strip() if out.strip() else text.strip()


def _escape_markup(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("[", "&bl;")
        .replace("]", "&br;")
    )


def markdown_to_markup(text: str) -> str:
    """Convert a subset of Markdown to Kivy Label markup."""
    if not text:
        return ""
    cleaned = strip_emoji(text)
    # Escape first, then re-insert tags from protected markers.
    placeholders = []

    def _hold(markup_chunk: str) -> str:
        placeholders.append(markup_chunk)
        return "\x00PH{}\x00".format(len(placeholders) - 1)

    work = cleaned
    work = _BOLD_RE.sub(lambda m: _hold("[b]" + _escape_markup(m.group(1)) + "[/b]"), work)
    work = _ITALIC_RE.sub(lambda m: _hold("[i]" + _escape_markup(m.group(1)) + "[/i]"), work)
    work = _escape_markup(work)
    work = _BULLET_RE.sub("• ", work)
    for index, chunk in enumerate(placeholders):
        work = work.replace("\x00PH{}\x00".format(index), chunk)
    return work


def format_chat_text(text: str) -> str:
    return markdown_to_markup(text or "")
