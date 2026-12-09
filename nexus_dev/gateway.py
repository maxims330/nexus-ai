"""Wspólna warstwa dostępu do modelu dla silnika NEXUS DEV.

Silnik nie tworzy własnego klienta HTTP ani nie czyta kluczy API.
Korzysta z NEXUS CORE przekazanego z backendu, dzięki czemu obowiązują
te same allowlisty providerów, limity i logika darmowych modeli.

Jeśli model jest niedostępny, warstwa zwraca jawny status `requires_model`
zamiast wymyślać treść. To rozróżnienie jest krytyczne: brak modelu to
ograniczenie środowiska, a nie sukces.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any, Optional

STATUS_OK = "ok"
STATUS_REQUIRES_MODEL = "requires_model"
STATUS_MODEL_ERROR = "model_error"

_FENCE_RE = re.compile(r"```(?:json|python|diff|text)?\s*\n(.*?)```", re.DOTALL)


@dataclass
class ModelResult:
    status: str
    text: str = ""
    error: str = ""
    model_used: str = ""

    @property
    def ok(self) -> bool:
        return self.status == STATUS_OK and bool(self.text.strip())

    def to_dict(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "text": self.text,
            "error": self.error,
            "model_used": self.model_used,
        }


def extract_code_block(text: str) -> str:
    """Wyciągnij treść z bloku kodu, jeśli model ją ogrodził."""
    if not text:
        return ""
    match = _FENCE_RE.search(text)
    if match:
        return match.group(1).strip()
    return text.strip()


def strip_json_fences(text: str) -> str:
    """Usuń ogrodzenie z odpowiedzi, która ma być JSON-em."""
    candidate = extract_code_block(text)
    if candidate.startswith("```"):
        candidate = candidate.strip("`")
    return candidate.strip()


class ModelGateway:
    """Bezpieczna warstwa wywołań modelu używana przez silnik rozwoju."""

    def __init__(self, core: Any = None) -> None:
        self._core = core

    @property
    def available(self) -> bool:
        return self._core is not None and hasattr(self._core, "answer")

    async def ask(
        self,
        prompt: str,
        *,
        instructions: str = "",
        max_chars: int = 20000,
    ) -> ModelResult:
        """Zapytaj model. Nigdy nie zmyśla wyniku."""
        if not self.available:
            return ModelResult(
                status=STATUS_REQUIRES_MODEL,
                error=(
                    "NEXUS CORE nie jest dostępny w tym środowisku. "
                    "Generowanie kodu wymaga skonfigurowanego modelu na serwerze."
                ),
            )
        safe_prompt = (prompt or "")[:max_chars]
        try:
            result = await self._core.answer(
                safe_prompt,
                instructions=instructions,
                preferred_model="auto",
            )
        except Exception as exc:  # provider failure, rate limit, timeout
            return ModelResult(
                status=STATUS_MODEL_ERROR,
                error="{}: {}".format(type(exc).__name__, str(exc)[:300]),
            )
        text = _coerce_answer(result)
        if not text.strip():
            return ModelResult(
                status=STATUS_MODEL_ERROR, error="Model zwrócił pustą odpowiedź"
            )
        model_used = ""
        if isinstance(result, dict):
            used = result.get("synthesis_model") or result.get("models_used") or []
            if isinstance(used, list) and used:
                model_used = str(used[0])
            elif isinstance(used, str):
                model_used = used
        return ModelResult(status=STATUS_OK, text=text, model_used=model_used)

    async def ask_json(
        self,
        prompt: str,
        *,
        instructions: str = "",
        max_chars: int = 20000,
    ) -> tuple[Optional[dict], ModelResult]:
        """Zapytaj model i sparsuj JSON. Zwraca (dane, wynik)."""
        result = await self.ask(prompt, instructions=instructions, max_chars=max_chars)
        if not result.ok:
            return None, result
        payload = strip_json_fences(result.text)
        try:
            data = json.loads(payload)
        except (json.JSONDecodeError, ValueError):
            return None, ModelResult(
                status=STATUS_MODEL_ERROR,
                error="Model nie zwrócił poprawnego JSON-a",
                model_used=result.model_used,
            )
        if not isinstance(data, dict):
            return None, ModelResult(
                status=STATUS_MODEL_ERROR,
                error="Odpowiedź modelu nie jest obiektem JSON",
                model_used=result.model_used,
            )
        return data, result


def _coerce_answer(result: Any) -> str:
    """Wyciągnij tekst odpowiedzi z różnych kształtów zwracanych przez CORE."""
    if isinstance(result, str):
        return result
    if isinstance(result, dict):
        for key in ("answer", "reply", "text", "content"):
            value = result.get(key)
            if isinstance(value, str) and value.strip():
                return value
        answers = result.get("model_answers")
        if isinstance(answers, list) and answers:
            first = answers[0]
            if isinstance(first, dict) and isinstance(first.get("answer"), str):
                return first["answer"]
    return ""
