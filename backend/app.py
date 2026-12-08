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
    model_pool_status,
    models_configured,
    rate_limit_per_minute,
)
from nexus_core.engine import NexusCore, NexusCoreError, cooldown_snapshot
from nexus_core.local_brain import try_local_answer

from nexus_ghost.sessions import get_session_manager
from pathlib import Path

APP_VERSION = "0.3.4"
GHOST_HAND_WORKSPACE = Path(os.environ.get("NEXUS_GHOST_WORKSPACE", ".")).resolve()
GHOST_SESSION_DB = Path(os.environ.get("NEXUS_GHOST_DB_PATH", str(GHOST_HAND_WORKSPACE / "scripts" / "reports" / "ghost_sessions.db")))


def ghost_hand_available() -> bool:
    """Ghost Hand is available only when NEXUS_GHOST_WORKSPACE is explicitly set and writable."""
    env = os.environ.get("NEXUS_GHOST_WORKSPACE", "").strip()
    if not env:
        return False
    try:
        path = Path(env).resolve()
        return path.is_dir() and os.access(path, os.W_OK)
    except Exception:
        return False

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
    # fast = hedged first-wins; precise = multi-model parallel + synthesis
    quality: str = Field(default="fast", max_length=32)


class ModelAnswer(BaseModel):
    model: str
    answer: str


class ChatResponse(BaseModel):
    reply: str
    models_used: list[str] = Field(default_factory=list)
    model_answers: list[ModelAnswer] = Field(default_factory=list)
    synthesis_model: str | None = None
    errors: list[dict] = Field(default_factory=list)
    mode: str | None = None
    note: str | None = None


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
    cool = cooldown_snapshot()
    pool = model_pool_status()
    return {
        "status": "ok" if configured else "degraded",
        "service": "nexus-ai",
        "engine": "NEXUS CORE",
        "version": APP_VERSION,
        "models_configured": configured,
        "models": pool["models"],
        "models_count": pool["models_count"],
        "models_with_keys": pool["models_with_keys"],
        "models_ready": pool["models_ready"],
        "missing_key_envs": pool["missing_key_envs"],
        "config_error": pool["config_error"],
        "auth_required": bool(configured_api_key()),
        "rate_limit_per_minute": rate_limit_per_minute(),
        "ghost_hand": ghost_hand_available(),
        "local_instant_brain": True,
        "providers_cooling": cool["providers_cooling"],
        "answer_cache_entries": cool["answer_cache_entries"],
    }


@app.get("/capabilities")
def capabilities():
    """Feature inventory for this mainline build."""
    pool = model_pool_status()
    return {
        "chat": True,
        "nexus_core": True,
        "multi_model_synthesis": True,
        "quality_modes": ["fast", "precise"],
        "quality_note": (
            "quality=precise uruchamia kilka modeli równolegle i syntezuje "
            "najlepszą odpowiedź (więcej darmowego limitu)."
        ),
        "free_model_pool": True,
        "free_models": pool["models"],
        "free_models_count": pool["models_count"],
        "free_models_ready": pool["models_ready"],
        "local_instant_brain": True,
        "local_instant_note": (
            "Czas, data, bezpieczna matematyka, limity i diag odpowiadają lokalnie "
            "bez spalania darmowego quota (telefon + serwer)."
        ),
        "ghost_hand": ghost_hand_available(),
        "ghost_hand_note": (
            "Aktywny przy NEXUS_GHOST_WORKSPACE. Wymaga potwierdzenia planu przed zmianami."
            if ghost_hand_available()
            else "Ghost Hand nieaktywny na tym wdrożeniu (brak zapisywalnego workspace)."
        ),
        "stream": True,
        "streaming_note": (
            "POST /chat/stream wysyła SSE: status, delta, final albo error. "
            "POST /chat zostaje ścieżką zgodności."
        ),
        "auth_optional_env": "NEXUS_API_KEY",
        "rate_limit_env": "NEXUS_RATE_LIMIT_PER_MINUTE",
        "provenance": True,
        "personalization": True,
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
    local = try_local_answer(
        body.message,
        assistant_name=body.assistant_name,
        app_version=APP_VERSION,
    )
    if local is not None:
        reply = (local.get("answer") or "").strip()
        if reply:
            return ChatResponse(
                reply=reply,
                models_used=[
                    name[:64]
                    for name in local.get("models_used", [])
                    if isinstance(name, str) and name
                ],
                model_answers=_model_answers(local.get("model_answers")),
                synthesis_model=None,
                errors=[],
                mode=local.get("mode") if isinstance(local.get("mode"), str) else "local_instant",
                note=local.get("note") if isinstance(local.get("note"), str) else None,
            )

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

    quality = (body.quality or "fast").strip().lower()
    if quality not in {"fast", "precise", "dokladny", "dokładny", "accurate", "synteza"}:
        quality = "fast"

    try:
        result = await nexus.answer(
            body.message,
            context=context,
            instructions=instructions,
            quality=quality,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Nieprawidłowe żądanie czatu.") from exc
    except NexusCoreError as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Nie udało się uzyskać odpowiedzi z darmowych modeli NEXUS CORE. "
                "Jeśli właśnie padł limit (429), poczekaj chwilę albo napisz „limity”."
            ),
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
    mode = result.get("mode")
    note = result.get("note")
    return ChatResponse(
        reply=reply,
        models_used=models_used,
        model_answers=_model_answers(result.get("model_answers")),
        synthesis_model=synthesis,
        errors=sanitize_provider_errors(result.get("errors", [])),
        mode=mode if isinstance(mode, str) else None,
        note=note if isinstance(note, str) else None,
    )


async def _chat_sse(body: ChatRequest, request: Request) -> AsyncIterator[str]:
    """SSE compatible with the phone client: status, delta, final, error.

    Closing the connection cancels the chat task so synthesis does not start
    after the client is gone. Provider HTTP calls already inside a worker
    thread finish on their own timeout; urllib cannot be interrupted.
    """
    task: asyncio.Task | None = None
    try:
        yield _sse("status", {"phase": "started", "message": "NEXUS start"})
        if await request.is_disconnected():
            return
        # Local Instant Brain is sync and cheap — resolve before "providers" noise.
        local = try_local_answer(
            body.message,
            assistant_name=body.assistant_name,
            app_version=APP_VERSION,
        )
        if local is not None and (local.get("answer") or "").strip():
            response = await run_chat(body)
            if await request.is_disconnected():
                return
            yield _sse(
                "status",
                {"phase": "local", "message": "Local Instant Brain (0 quota)"},
            )
            text = response.reply
            # Short local answers: one delta, no fake typewriter lag.
            yield _sse("delta", {"text": text})
            if await request.is_disconnected():
                return
            yield _sse("final", response.model_dump())
            return

        quality = (body.quality or "fast").strip().lower()
        if quality in {"precise", "dokladny", "dokładny", "accurate", "synteza"}:
            providers_msg = "Tryb dokładny — zbieram odpowiedzi z kilku modeli"
        else:
            providers_msg = "Hedged free models — szukam najszybszego"
        yield _sse(
            "status",
            {"phase": "providers", "message": providers_msg},
        )
        if await request.is_disconnected():
            return
        task = asyncio.create_task(run_chat(body))
        loop = asyncio.get_running_loop()
        started = loop.time()
        last_tick = started
        while not task.done():
            if await request.is_disconnected():
                task.cancel()
                try:
                    await task
                except (asyncio.CancelledError, Exception):
                    pass
                return
            await asyncio.wait({task}, timeout=0.25)
            now = loop.time()
            if now - last_tick >= 2.5 and not task.done():
                elapsed = int(now - started)
                yield _sse(
                    "status",
                    {
                        "phase": "waiting",
                        "message": "Czekam na free model… {}s (cold start OK)".format(
                            elapsed
                        ),
                    },
                )
                last_tick = now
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
        # Provenance before body so the phone can label the bubble.
        models = response.models_used or []
        if models:
            yield _sse(
                "status",
                {
                    "phase": "winner",
                    "message": "via {}".format(", ".join(models[:3])),
                    "models_used": models[:6],
                    "mode": response.mode,
                },
            )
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


@app.post("/ghost/session")
async def ghost_session(
    request: Request,
    _: None = Depends(enforce_rate_limit),
    __: None = Depends(enforce_api_key),
):
    """Issue a short-lived Ghost Hand session token when workspace is available."""
    if not ghost_hand_available():
        raise HTTPException(status_code=503, detail="Ghost Hand niedostępny.")
    client_ip = request.client.host if request.client else "unknown"
    try:
        manager = get_session_manager(GHOST_SESSION_DB)
        token = manager.issue_token(client_ip)
        return {"session_token": token, "session_id": token[:16]}
    except Exception as exc:
        raise HTTPException(status_code=500, detail="Nie udało się wydać sesji.") from exc


class GhostHandRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=8, max_length=64)
    logs: str | None = Field(default=None, max_length=8000)


@app.post("/ghost-hand")
async def ghost_hand(
    body: GhostHandRequest,
    _: None = Depends(enforce_rate_limit),
    __: None = Depends(enforce_api_key),
):
    """Invoke Ghost Hand when a writable workspace is available."""
    if not ghost_hand_available():
        raise HTTPException(
            status_code=503,
            detail="Ghost Hand niedostępny: brak zapisywalnego workspace (NEXUS_GHOST_WORKSPACE).",
        )
    try:
        manager = get_manager(GHOST_HAND_WORKSPACE)
        controller = manager.get(body.session_id)
        result = await handle_ghost_hand_message(
            body.message,
            controller,
            logs=body.logs,
            core=None,  # patch generation uses configured models when available
        )
        if result is None:
            return {"status": "ignored", "reply": "Nie rozpoznano polecenia Ghost Hand."}
        return result
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Błąd Ghost Hand: {}".format(redact_text(str(exc))[:200]),
        ) from exc
