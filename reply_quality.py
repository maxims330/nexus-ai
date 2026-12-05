"""Client-side reply quality checks - reject truncated/garbage model output."""

from __future__ import annotations


def is_usable_reply(text: str, min_chars: int = 2) -> bool:
    value = (text or "").strip()
    if len(value) < min_chars:
        return False
    alnum = sum(1 for ch in value if ch.isalnum())
    if alnum < 1:
        return False
    return True


def normalize_reply(text: str) -> str:
    return (text or "").replace("\r\n", "\n").replace("\r", "\n").strip()
