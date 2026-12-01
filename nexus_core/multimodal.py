"""Shared helpers for multimodal chat payloads."""

from __future__ import annotations

from typing import Any


def build_text_user_content(question: str, context: str = "") -> str:
    parts = []
    if (context or "").strip():
        parts.append("KONTEKST WCZEŚNIEJSZEJ ROZMOWY:\n" + context.strip())
    parts.append("AKTUALNE PYTANIE UŻYTKOWNIKA:\n" + (question or "").strip())
    return "\n\n".join(parts)


def as_messages(system_prompt: str, user_content: Any) -> list[dict[str, Any]]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_content},
    ]
