"""Compatibility boundary between Ghost Hand and the production NEXUS CORE.

The production engine accepts answer(question, *, context, instructions, quality).
It does not accept the legacy preferred_model argument used by the old
Ghost Hand branch. Keep this adapter narrow and fail closed on unexpected
response shapes.
"""
from __future__ import annotations

from typing import Any


class CoreAdapterError(RuntimeError):
    """Raised when NEXUS CORE cannot provide a usable answer."""


async def answer_with_core(
    core: Any,
    question: str,
    *,
    context: str = "",
    instructions: str = "",
    quality: str = "precise",
) -> str:
    """Call the mainline async NEXUS CORE contract and return plain text."""
    if core is None or not callable(getattr(core, "answer", None)):
        raise CoreAdapterError("NEXUS CORE is unavailable")
    if not isinstance(question, str) or not question.strip():
        raise ValueError("question must not be empty")
    result = await core.answer(
        question.strip(),
        context=context if isinstance(context, str) else "",
        instructions=instructions if isinstance(instructions, str) else "",
        quality=quality if quality in {"fast", "precise"} else "precise",
    )
    if not isinstance(result, dict):
        raise CoreAdapterError("NEXUS CORE returned an unsupported response")
    answer = result.get("answer")
    if not isinstance(answer, str) or not answer.strip():
        raise CoreAdapterError("NEXUS CORE returned an empty answer")
    return answer.strip()
