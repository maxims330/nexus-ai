"""Secret-safe diagnostic text normalization without platform dependencies."""
from __future__ import annotations

import re


def redact_diagnostic_text(value: str) -> str:
    """Redact common header, JSON, environment and provider-token secret formats."""
    content = (value or "").replace("\r", " ").replace("\n", " ")
    content = re.sub(
        r"""(?i)(["']?(?:authorization|api[_-]?key|token|password|secret)["']?\s*[:=]\s*["']?(?:bearer\s+)?)[^"'\s,;}]+""",
        r"\1[REDACTED]",
        content,
    )
    content = re.sub(
        r"(?i)\b(?:sk-[a-zA-Z0-9_-]{8,}|or-v1-[a-zA-Z0-9_-]{8,}|gsk_[a-zA-Z0-9_-]{8,}|xai-[a-zA-Z0-9_-]{8,})\b",
        "[REDACTED]",
        content,
    )
    return content
