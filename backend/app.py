from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
import asyncio
import json
import os
import re
import threading
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Request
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
    public_model_labels,
    rate_limit_per_minute,
)
from backend.tools.convert import convert_units
from backend.tools.currency import build_currency_payload
from backend.tools.holidays import build_holidays_payload
from backend.tools.http_util import ToolHttpError
from backend.tools.intent_router import try_tool_answer
from backend.tools.weather import build_weather_payload
from nexus_core.engine import NexusCore, NexusCoreError, cooldown_snapshot
from nexus_core.local_brain import try_local_answer
from nexus_ghost.chat_integration import handle_ghost_hand_message
from nexus_ghost.manager import get_manager

APP_VERSION = "0.4.6"


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    # Fail-closed: never register a host subprocess as "isolated".
    # Real unlock requires a verified container/sandbox runner (Render Sandboxes
    # stub is BLOCKED until credentials + probe exist). Always clear on shutdown
    # so a leaked registration from tests cannot survive process reuse.
    clear_fn = None
    try:
        from nexus_dev.isolated_runner import register_default_isolated_runner
        from nexus_dev.render_sandbox_runner import register_if_ready
        from nexus_dev.test_engine import clear_isolated_runner

        # Host cwd+env helper intentionally returns False / does not register.
        register_default_isolated_runner()
        # Real sandbox unlock — no-op while BLOCKED.
        register_if_ready()
        clear_fn = clear_isolated_runner
    except Exception:
        clear_fn = None
    try:
        yield
    finally:
        if clear_fn is not None:
            try:
                clear_fn()
            except Exception:
                pass


app = FastAPI(title="NEXUS AI Backend", version=APP_VERSION, lifespan=_lifespan)


def ghost_hand_workspace() -> Path:
    env = os.environ.get("NEXUS_GHOST_WORKSPACE", "").strip()
    return Path(env or ".").resolve()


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


def ghost_hand_status() -> dict:
    """Honest readiness fields for /health and /capabilities."""
    available = ghost_hand_available()
    workspace = ghost_hand_workspace() if available else None
    git_ok = False
    if workspace is not None:
        git_ok = (workspace / ".git").exists()
    publish_ok = bool(
        os.environ.get("NEXUS_GITHUB_TOKEN", "").strip()
        and os.environ.get("NEXUS_GITHUB_REPOSITORY", "").strip()
    )
    return {
        "ghost_hand": available,
        "ghost_hand_git": bool(available and git_ok),
        "ghost_hand_publish": bool(available and git_ok and publish_ok),
        "ghost_hand_note": (
            "Aktywny przy NEXUS_GHOST_WORKSPACE. Plan wymaga potwierdzenia; "
            "zmiany tylko w izolowanym worktree (nie na main)."
            if available
            else "Ustaw NEXUS_GHOST_WORKSPACE na zapisywalny checkout repozytorium."
        ),
    }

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
_URL_RE = re.compile(r"(?i)https?://[^\s\"'<>]+")



def redact_text(text: str) -> str:
    cleaned = _SECRET_RE.sub("[REDACTED]", text)
    cleaned = _URL_RE.sub("[REDACTED_URL]", cleaned)
    for name in _SECRET_ENV_NAMES:
        cleaned = cleaned.replace(name, "[REDACTED_ENV]")
        secret = os.environ.get(name) or ""
        if len(secret) >= 8 and secret in cleaned:
            cleaned = cleaned.replace(secret, "[REDACTED]")
    return cleaned


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list, max_length=20)
    assistant_name: str = Field(default="NEXUS", min_length=1, max_length=32)
    personality: str = Field(default="Przyjazny i konkretny", max_length=80)
    custom_instructions: str = Field(default="", max_length=2000)
    memory: list[str] = Field(default_factory=list, max_length=50)
    conversation_context: str = Field(default="", max_length=8000)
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
    provider_warnings = []
    if configured:
        try:
            core = get_nexus_core()
            for warning in core.config_warnings:
                raw_name = str(warning.get("provider") or "unknown")
                safe_names = public_model_labels([raw_name])
                provider_warnings.append({
                    "provider": safe_names[0] if safe_names else "unknown",
                    "reason": str(warning.get("reason") or "invalid provider configuration")[:180],
                })
        except (ValueError, TypeError, OSError):
            # Health remains available even if provider initialization fails.
            provider_warnings = []
    return {
        "status": "ok" if configured else "degraded",
        "service": "nexus-ai",
        "engine": "NEXUS CORE",
        "version": APP_VERSION,
        "models_configured": configured,
        "models": pool["public_models"],
        "models_count": pool["models_count"],
        "models_with_keys": pool["models_with_keys"],
        "models_ready": pool["models_ready"],
        "missing_key_env_count": len(pool["missing_key_envs"]),
        "config_error": pool["config_error"],
        "provider_config_warnings": provider_warnings,
        "provider_config_warnings_count": len(provider_warnings),
        "auth_required": bool(configured_api_key()),
        "rate_limit_per_minute": rate_limit_per_minute(),
        **ghost_hand_status(),
        "local_instant_brain": True,
        "everyday_tools": True,
        "intent_router": True,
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
        "free_models": pool["public_models"],
        "free_models_count": pool["models_count"],
        "free_models_ready": pool["models_ready"],
        "local_instant_brain": True,
        "local_instant_note": (
            "Czas, data, bezpieczna matematyka, limity i diag odpowiadają lokalnie "
            "bez spalania darmowego quota (telefon + serwer)."
        ),
        "everyday_tools": True,
        "tools": {
            "weather": {
                "path": "/tools/weather",
                "query": ["city"],
                "source": "open-meteo",
                "cache_seconds": 600,
            },
            "currency": {
                "path": "/tools/currency",
                "query": ["code", "amount"],
                "source": "nbp",
                "cache_seconds": 3600,
            },
            "holidays": {
                "path": "/tools/holidays",
                "query": ["year"],
                "source": "computed+bundled-namedays",
            },
            "convert": {
                "path": "/tools/convert",
                "query": ["value", "from", "to"],
                "source": "local",
            },
        },
        "intent_router": True,
        "intent_router_note": (
            "Polski router intencji (pogoda, kursy NBP, święta, jednostki) "
            "odpowiada przed modelami LLM — 0 quota."
        ),
        **ghost_hand_status(),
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


def _public_model_label_map(names) -> dict[str, str]:
    unique = []
    seen = set()
    for raw in names or []:
        if isinstance(raw, str) and raw.strip():
            name = raw.strip()
            if name not in seen:
                unique.append(name)
                seen.add(name)
    return dict(zip(unique, public_model_labels(unique)))


def _chat_public_label_map(models_used, model_answers, synthesis_model, errors) -> dict[str, str]:
    names = list(models_used or [])
    for item in model_answers or []:
        if isinstance(item, dict):
            names.append(item.get("model"))
    if isinstance(synthesis_model, str):
        names.append(synthesis_model)
    for item in errors or []:
        if isinstance(item, dict):
            names.append(item.get("model"))
            names.append(item.get("fallback_model"))
    return _public_model_label_map(names)


def _public_label(name: str, labels_by_name: dict[str, str]) -> str:
    name = name.strip()
    return labels_by_name.get(name) or public_model_labels([name])[0]


def _model_answers(raw, labels_by_name=None) -> list[dict]:
    valid = []
    for item in raw or []:
        if not isinstance(item, dict):
            continue
        model = item.get("model")
        answer = item.get("answer")
        if isinstance(model, str) and isinstance(answer, str) and model.strip() and answer.strip():
            valid.append((model.strip(), answer[:48000]))
    labels_by_name = labels_by_name or _public_model_label_map(
        [model for model, _answer in valid]
    )
    return [
        {"model": _public_label(model, labels_by_name), "answer": answer}
        for model, answer in valid
    ]


def sanitize_provider_errors(errors: list, labels_by_name=None) -> list[dict]:
    """Keep a short model/error shape and drop secret-looking fragments."""
    valid = []
    for item in errors or []:
        if not isinstance(item, dict):
            continue
        model = item.get("model")
        error = item.get("error")
        fallback = item.get("fallback_model")
        if isinstance(model, str) and model.strip() and isinstance(error, str):
            valid.append((
                model.strip(),
                error,
                fallback.strip() if isinstance(fallback, str) else "",
            ))

    if labels_by_name is None:
        labels_by_name = _public_model_label_map([
            name
            for model, _error, fallback in valid
            for name in (model, fallback)
        ])

    cleaned: list[dict] = []
    for model, error, fallback in valid:
        public_model = _public_label(model, labels_by_name)
        safe_error = redact_text(error)
        for raw_name in sorted(labels_by_name, key=len, reverse=True):
            safe_error = safe_error.replace(raw_name, labels_by_name[raw_name])
        entry = {"model": public_model, "error": safe_error[:300]}
        if fallback:
            entry["fallback_model"] = _public_label(fallback, labels_by_name)
        cleaned.append(entry)
    return cleaned


def _sse(event: str, payload: dict) -> str:
    return "event: {}\ndata: {}\n\n".format(
        event, json.dumps(payload, ensure_ascii=False)
    )


def _local_style_response(local: dict) -> ChatResponse | None:
    reply = (local.get("answer") or "").strip()
    if not reply:
        return None
    raw_local_models = [
        name for name in local.get("models_used", [])
        if isinstance(name, str) and name.strip()
    ]
    labels_by_name = _chat_public_label_map(
        raw_local_models, local.get("model_answers"), None, local.get("errors")
    )
    return ChatResponse(
        reply=reply,
        models_used=[_public_label(name, labels_by_name) for name in raw_local_models],
        model_answers=_model_answers(local.get("model_answers"), labels_by_name),
        synthesis_model=None,
        errors=sanitize_provider_errors(local.get("errors", []), labels_by_name),
        mode=local.get("mode") if isinstance(local.get("mode"), str) else "local_instant",
        note=local.get("note") if isinstance(local.get("note"), str) else None,
    )


async def run_chat(
    body: ChatRequest,
    *,
    cancel_event: threading.Event | None = None,
) -> ChatResponse:
    """Shared chat execution for /chat and /chat/stream."""
    local = try_local_answer(
        body.message,
        assistant_name=body.assistant_name,
        app_version=APP_VERSION,
    )
    if local is not None:
        response = _local_style_response(local)
        if response is not None:
            return response

    # Everyday tools (weather / NBP / holidays / units) before free LLMs.
    tool = try_tool_answer(body.message)
    if tool is not None:
        response = _local_style_response(tool)
        if response is not None:
            return response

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
    recent_context = "\n".join(
        "{}: {}".format(item["role"], item["content"])
        for item in previous_turns
    )
    recalled_context = str(body.conversation_context or "").strip()
    context_parts = []
    if recalled_context:
        context_parts.append("Fragmenty z wcześniejszych rozmów:\n" + recalled_context[-6000:])
    if recent_context:
        context_parts.append("Bieżąca rozmowa:\n" + recent_context[-12000:])
    context = "\n\n".join(context_parts)[-18000:]
    instructions = build_instructions(
        body.assistant_name, body.personality, body.custom_instructions,
        memory=body.memory,
    )

    quality = (body.quality or "fast").strip().lower()
    if quality not in {"fast", "precise", "dokladny", "dokładny", "accurate", "synteza"}:
        quality = "fast"

    try:
        answer_kwargs = {
            "context": context,
            "instructions": instructions,
            "quality": quality,
        }
        if cancel_event is not None:
            answer_kwargs["cancel_event"] = cancel_event
        result = await nexus.answer(body.message, **answer_kwargs)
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
    raw_models_used = [
        name for name in result.get("models_used", [])
        if isinstance(name, str) and name.strip()
    ]
    raw_synthesis = result.get("synthesis_model")
    labels_by_name = _chat_public_label_map(
        raw_models_used,
        result.get("model_answers"),
        raw_synthesis,
        result.get("errors", []),
    )
    models_used = [_public_label(name, labels_by_name) for name in raw_models_used]
    synthesis = (
        _public_label(raw_synthesis, labels_by_name)
        if isinstance(raw_synthesis, str) and raw_synthesis.strip()
        else None
    )
    mode = result.get("mode")
    note = result.get("note")
    return ChatResponse(
        reply=reply,
        models_used=models_used,
        model_answers=_model_answers(result.get("model_answers"), labels_by_name),
        synthesis_model=synthesis,
        errors=sanitize_provider_errors(result.get("errors", []), labels_by_name),
        mode=mode if isinstance(mode, str) else None,
        note=note if isinstance(note, str) else None,
    )


_UNEXPECTED_STREAM_ERROR = {
    "status_code": 500,
    "detail": "Wewnętrzny błąd NEXUS. Spróbuj ponownie.",
}


async def _chat_sse(body: ChatRequest, request: Request) -> AsyncIterator[str]:
    """SSE compatible with the phone client: status, delta, final, error.

    Closing the connection cancels the chat task so synthesis does not start
    after the client is gone. Provider HTTP calls already inside a worker
    thread finish on their own timeout; urllib cannot be interrupted.
    """
    task: asyncio.Task | None = None
    cancel_event = threading.Event()
    try:
        yield _sse("status", {"phase": "started", "message": "NEXUS start"})
        if await request.is_disconnected():
            return
        # Local Instant Brain / everyday tools are sync and cheap —
        # resolve before "providers" noise so status stays accurate.
        local = try_local_answer(
            body.message,
            assistant_name=body.assistant_name,
            app_version=APP_VERSION,
        )
        tool = None if (local is not None and (local.get("answer") or "").strip()) else try_tool_answer(
            body.message
        )
        if (local is not None and (local.get("answer") or "").strip()) or (
            tool is not None and (tool.get("answer") or "").strip()
        ):
            try:
                response = await run_chat(body)
            except HTTPException as exc:
                detail = exc.detail if isinstance(exc.detail, str) else "Błąd żądania"
                yield _sse("error", {"status_code": exc.status_code, "detail": detail})
                return
            except Exception:
                yield _sse("error", _UNEXPECTED_STREAM_ERROR)
                return
            if await request.is_disconnected():
                return
            if response.mode == "local_tools":
                phase_msg = "Everyday tools (0 quota)"
                phase = "tools"
            else:
                phase_msg = "Local Instant Brain (0 quota)"
                phase = "local"
            yield _sse("status", {"phase": phase, "message": phase_msg})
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
        task = asyncio.create_task(run_chat(body, cancel_event=cancel_event))
        loop = asyncio.get_running_loop()
        started = loop.time()
        last_tick = started
        while not task.done():
            if await request.is_disconnected():
                cancel_event.set()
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
        except asyncio.CancelledError:
            return
        except Exception:
            # Never end the SSE stream silently: the phone would wait for
            # "final" and show a half answer. Send a terminal error instead.
            if await request.is_disconnected():
                return
            yield _sse("error", _UNEXPECTED_STREAM_ERROR)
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
            cancel_event.set()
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


def _tool_error_response(exc: Exception) -> JSONResponse:
    if isinstance(exc, ToolHttpError):
        detail = exc.message
    else:
        detail = str(exc).strip() or "Nie udało się wykonać narzędzia."
    return JSONResponse(status_code=400, content={"ok": False, "detail": detail})


@app.get("/tools/weather", dependencies=[Depends(enforce_rate_limit), Depends(enforce_api_key)])
def tools_weather(city: str = "Warszawa"):
    try:
        return build_weather_payload(city)
    except (ToolHttpError, ValueError, TypeError, KeyError) as exc:
        return _tool_error_response(exc)


@app.get("/tools/currency", dependencies=[Depends(enforce_rate_limit), Depends(enforce_api_key)])
def tools_currency(code: str = "EUR", amount: float | None = None):
    try:
        return build_currency_payload(code, amount)
    except (ToolHttpError, ValueError, TypeError, KeyError) as exc:
        return _tool_error_response(exc)


@app.get("/tools/holidays", dependencies=[Depends(enforce_rate_limit), Depends(enforce_api_key)])
def tools_holidays(year: int | None = None):
    try:
        return build_holidays_payload(year)
    except (ValueError, TypeError, KeyError) as exc:
        return _tool_error_response(exc)


@app.get("/tools/convert", dependencies=[Depends(enforce_rate_limit), Depends(enforce_api_key)])
def tools_convert(
    value: float = Query(...),
    to: str = Query(...),
    from_unit: str = Query(..., alias="from"),
):
    try:
        return convert_units(float(value), from_unit, to)
    except (ValueError, TypeError, KeyError) as exc:
        return _tool_error_response(exc)

class GhostHandRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    session_id: str = Field(min_length=8, max_length=64)
    logs: str | None = Field(default=None, max_length=8000)


@app.post("/ghost-hand", dependencies=[Depends(enforce_rate_limit), Depends(enforce_api_key)])
async def ghost_hand(body: GhostHandRequest):
    """Invoke Ghost Hand when a writable workspace is configured."""
    if not ghost_hand_available():
        raise HTTPException(
            status_code=503,
            detail=(
                "Ghost Hand niedostępny: ustaw NEXUS_GHOST_WORKSPACE na "
                "zapisywalny katalog z checkoutem repozytorium."
            ),
        )
    try:
        manager = get_manager(ghost_hand_workspace())
        controller = manager.get(body.session_id)
        core = None
        try:
            core = get_nexus_core()
        except Exception:
            core = None
        result = await handle_ghost_hand_message(
            body.message,
            controller,
            logs=body.logs,
            core=core,
        )
        if result is None:
            return {"status": "ignored", "reply": "Nie rozpoznano polecenia Ghost Hand."}
        return result
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(
            status_code=500,
            detail="Błąd Ghost Hand: {}".format(redact_text(str(exc))[:200]),
        ) from exc


# Register after backend initialization to avoid import-order/circular-init issues.
from backend.dev_api import router as dev_router

app.include_router(dev_router)
