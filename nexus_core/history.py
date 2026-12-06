"""Controlled conversation history budgeting for Android ↔ backend."""
from __future__ import annotations

from typing import Dict, List


def budget_history(history: List[Dict], max_chars: int = 8000, max_items: int = 20) -> List[Dict]:
    """Keep newest turns while respecting item and character budgets."""
    cleaned: List[Dict] = []
    for item in history[-max_items:]:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role not in ("user", "assistant") or not isinstance(content, str):
            continue
        text = content.strip()
        if not text:
            continue
        cleaned.append({"role": role, "content": text[:4000]})

    total = 0
    kept: List[Dict] = []
    for item in reversed(cleaned):
        size = len(item["content"]) + len(item["role"]) + 2
        if kept and total + size > max_chars:
            break
        kept.append(item)
        total += size
    kept.reverse()
    return kept
