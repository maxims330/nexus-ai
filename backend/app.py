from collections.abc import AsyncIterator
from functools import lru_cache
import asyncio
import json
import os
import re

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from backend.core import build_instructions, sanitize_history
from backend.security import (
    configured_api_key,
    enforce_api_key,
    enforce_rate_limit,
    models_configured,
    rate_limit_per_minute,
)
from nexus_core.engine import NexusCore, NexusCoreError

APP_VERSION = "0.2.1"

app = FastAPI(title="NEXUS AI Backend", version=APP_VERSION)

_SECRET_RE = re.compile(
    r"(?i)(bearer\s+[a-z0-9._\-+/=]{8,}|"
    r"(?:api[_-]?key|token|secret)\s*[:=]\s*\S+|"
    r"gsk_[a-z0-9_\-]{8,}|"
    r"sk-[a-z0-9_\-]{8,})"
)
_SECRET_ENV_NAMES = (
    "GROQ_API_KEY",
    "CLOUDFLARE_API_TOKEN",
    "OPENROUTER_API_KEY",
    "NEXUS_API_KEY",
)


def redact_text(text: str) -> str:
    cleaned = _SECRET_RE.sub("[REDACTED]", text)
    for name in _SECRET_ENV_NAMES:
        secret = os.environ.get(name) or ""
        if len(secret) >= 8 and secret in cleaned:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


def sanitize_provider_errors(errors: list) -> list[dict]:
    """Keep a short model/error shape and drop secret-looking fragments."""
    cleaned: list[dict] = []
    for item in errors or []:
        if not isinstance(item, dict):
            continue
        model = item.get("model")
        error = item.get("error")
        if not isinstance(model, str) or not isinstance(error, str):
            continue
        entry = {"model": model[:64], "error": redact_text(error)[:300]}
        fallback = item.get("fallback_model")
        if isinstance(fallback, str) and fallback.strip():
            entry["fallback_model"] = fallback.strip()[:64]
        cleaned.append(entry)
    return cleaned


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list, max_length=20)
    assistant_name: str = Field(default="NEXUS", min_length=1, max_length=32)
    personality: str = Field(default="Przyjazny i konkretny", max_length=80)
    custom_instructions: str = Field(default="", max_length=2000)


class ModelAnswer(BaseModel):
    model: str
    answer: str


class ChatResponse(BaseModel):
    reply: str
    models_used: list[str] = Field(default_factory=list)
    model_answers: list[ModelAnswer] = Field(default_factory=list)
    synthesis_model: str | None = None
    errors: list[dict] = Field(default_factory=list)


@app.exception_handler(RequestValidationError)
async def reject_invalid_request(request: Request, exc: RequestValidationError):
    # Validation errors echo the submitted body by default. Do not return that.
    return JSONResponse(
        status_code=422,
        content={"detail": "Nieprawidłowe dane żądania."},
    )


@lru_cache(maxsize=1)
def get_nexus_core() -> NexusCore:
    """Load free-provider configuration once; secrets remain in server env."""
    return NexusCore.from_env()


@app.get("/health")
def health():
    configured = models_configured()
    return {
        "status": "ok" if configured else "degraded",
        "service": "nexus-ai",
        "engine": "NEXUS CORE",
        "models_configured": configured,
        "auth_required": bool(configured_api_key()),
        "rate_limit_per_minute": rate_limit_per_minute(),
        "ghost_hand": False,
    }


@app.get("/capabilities")
def capabilities():
    """Feature inventory for this mainline build."""
    return {
        "chat": True,
        "nexus_core": True,
        "multi_model_synthesis": True,
        "ghost_hand": False,
        "ghost_hand_note": "Ghost Hand nie jest częścią tego wydania.",
        "stream": True,
        "streaming_note": (
            "POST /chat/stream wysyła SSE: status, delta, final albo error. "
            "POST /chat zostaje ścieżką zgodności."
        ),
        "auth_optional_env": "NEXUS_API_KEY",
        "rate_limit_env": "NEXUS_RATE_LIMIT_PER_MINUTE",
    }


def _model_answers(raw) -> list[dict]:
    answers = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        model = item.get("model")
        answer = item.get("answer")
        if isinstance(model, str) and isinstance(answer, str) and model and answer.strip():
            answers.append({"model": model[:64], "answer": answer[:8000]})
    return answers


def _sse(event: str, payload: dict) -> str:
    return "event: {}\ndata: {}\n\n".format(
        event, json.dumps(payload, ensure_ascii=False)
    )


async def run_chat(body: ChatRequest) -> ChatResponse:
    """Shared chat execution for /chat and /chat/stream."""
    try:
        nexus = get_nexus_core()
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Brak poprawnej konfiguracji darmowych modeli NEXUS CORE na serwerze.",
        ) from exc

    history = sanitize_history(body.history)
    current_message = {"role": "user", "content": body.message}
    if not history or history[-1] != current_message:
        history.append(current_message)

    previous_turns = history[:-1]
    context = "\n".join(
        "{}: {}".format(item["role"], item["content"])
        for item in previous_turns
    )[-12000:]
    instructions = build_instructions(
        body.assistant_name, body.personality, body.custom_instructions
    )

    try:
        result = await nexus.answer(
            body.message,
            context=context,
            instructions=instructions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Nieprawidłowe żądanie czatu.") from exc
    except NexusCoreError as exc:
        raise HTTPException(
            status_code=502,
            detail="Nie udało się uzyskać odpowiedzi z darmowych modeli NEXUS CORE.",
        ) from exc

    reply = (result.get("answer") or "").strip()
    if not reply:
        raise HTTPException(status_code=502, detail="NEXUS CORE zwrócił pustą odpowiedź.")
    models_used = [
        name[:64] for name in result.get("models_used", []) if isinstance(name, str) and name
    ]
    synthesis = result.get("synthesis_model")
    if synthesis is not None and not isinstance(synthesis, str):
        synthesis = None
    return ChatResponse(
        reply=reply,
        models_used=models_used,
        model_answers=_model_answers(result.get("model_answers")),
        synthesis_model=synthesis,
        errors=sanitize_provider_errors(result.get("errors", [])),
    )


async def _chat_sse(body: ChatRequest, request: Request) -> AsyncIterator[str]:
    """SSE compatible with the phone client: status, delta, final, error.

    Closing the connection cancels the chat task so synthesis does not start
    after the client is gone. Provider HTTP calls already inside a worker
    thread finish on their own timeout; urllib cannot be interrupted.
    """
    task: asyncio.Task | None = None
    try:
        yield _sse("status", {"phase": "started", "message": "NEXUS rozpoczyna analizę"})
        if await request.is_disconnected():
            return
        yield _sse("status", {"phase": "providers", "message": "Odpytywanie modeli"})
        if await request.is_disconnected():
            return
        task = asyncio.create_task(run_chat(body))
        while not task.done():
            if await request.is_disconnected():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
                return
            await asyncio.wait({task}, timeout=0.2)
        try:
            response = task.result()
        except HTTPException as exc:
            if await request.is_disconnected():
                return
            detail = exc.detail if isinstance(exc.detail, str) else "Błąd żądania"
            yield _sse("error", {"status_code": exc.status_code, "detail": detail})
            return
        if await request.is_disconnected():
            return
        text = response.reply
        for index in range(0, len(text), 24):
            if await request.is_disconnected():
                return
            yield _sse("delta", {"text": text[index:index + 24]})
        if await request.is_disconnected():
            return
        yield _sse("final", response.model_dump())
    finally:
        if task is not None and not task.done():
            task.cancel()


@app.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    _: None = Depends(enforce_rate_limit),
    __: None = Depends(enforce_api_key),
):
    return await run_chat(body)


@app.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    request: Request,
    _: None = Depends(enforce_rate_limit),
    __: None = Depends(enforce_api_key),
):
    return StreamingResponse(
        _chat_sse(body, request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
