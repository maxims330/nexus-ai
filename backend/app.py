from functools import lru_cache
import re

from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from backend.core import build_instructions, sanitize_history
from backend.security import (
    configured_api_key,
    enforce_api_key,
    enforce_rate_limit,
    models_configured,
    rate_limit_per_minute,
    trust_proxy_headers,
)
from nexus_core.engine import NexusCore, NexusCoreError
from nexus_core.history import budget_history
from nexus_core.health import GLOBAL_PROVIDER_HEALTH
from nexus_ghost.diagnostics import (
    diagnostics_enabled,
    is_diagnostic_intent,
    run_diagnostics,
)

app = FastAPI(title="NEXUS AI Backend", version="0.3.0")

_SECRET_RE = re.compile(
    r"(?i)(bearer\s+[a-z0-9._\-]+|api[_-]?key\s*[:=]\s*[^\s,;]+|"
    r"gsk_[a-z0-9]+|sk-[a-z0-9]+|cf_[a-z0-9]+)"
)


def sanitize_provider_errors(errors: list) -> list[dict]:
    """Keep model/error shape for clients, but redact secret-looking fragments."""
    cleaned: list[dict] = []
    for item in errors or []:
        if not isinstance(item, dict):
            continue
        model = item.get("model")
        error = item.get("error")
        if not isinstance(model, str) or not isinstance(error, str):
            continue
        redacted = _SECRET_RE.sub("[REDACTED]", error)
        row = {"model": model[:64], "error": redacted[:300]}
        fallback = item.get("fallback_model")
        if isinstance(fallback, str) and fallback:
            row["fallback_model"] = fallback[:64]
        cleaned.append(row)
    return cleaned


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[dict] = Field(default_factory=list, max_length=20)
    assistant_name: str = Field(default="NEXUS", min_length=1, max_length=32)
    personality: str = Field(default="Przyjazny i konkretny", max_length=80)
    custom_instructions: str = Field(default="", max_length=2000)
    diagnostics: str = Field(default="", max_length=4000)


class ModelAnswer(BaseModel):
    model: str
    answer: str


class ChatResponse(BaseModel):
    reply: str
    models_used: list[str] = Field(default_factory=list)
    model_answers: list[ModelAnswer] = Field(default_factory=list)
    synthesis_model: str | None = None
    selection_model: str | None = None
    selection_method: str | None = None
    ranking: list[dict] = Field(default_factory=list)
    errors: list[dict] = Field(default_factory=list)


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
        "version": app.version,
        "models_configured": configured,
        "auth_required": bool(configured_api_key()),
        "rate_limit_per_minute": rate_limit_per_minute(),
        "trust_proxy": trust_proxy_headers(),
        "ghost_hand": diagnostics_enabled(),
        "ghost_hand_mode": "diagnostics-only" if diagnostics_enabled() else "off",
        "provider_health": GLOBAL_PROVIDER_HEALTH.snapshot(),
    }


@app.get("/capabilities")
def capabilities():
    """Honest feature inventory for clients and operators."""
    return {
        "chat": True,
        "nexus_core": True,
        "multi_model_synthesis": True,
        "local_answer_scoring": True,
        "circuit_breaker": True,
        "streaming": False,
        "streaming_note": (
            "Streaming SSE is deferred to keep the current Kivy APK contract stable; "
            "latency is reduced by skipping synthesis when local scoring finds a clear winner."
        ),
        "ghost_hand": diagnostics_enabled(),
        "ghost_hand_mode": "diagnostics-only",
        "ghost_hand_note": (
            "STAGE 1 diagnostics only. Patch/publish AutoRepair remains on "
            "feature/nexus-models-ghost-hand until a dedicated gated integration."
        ),
        "grok_provider": False,
        "grok_note": (
            "Grok API (api.x.ai) has no standing free tier; not enabled to avoid paid spend."
        ),
        "auth_optional_env": "NEXUS_API_KEY",
        "rate_limit_env": "NEXUS_RATE_LIMIT_PER_MINUTE",
        "trust_proxy_env": "NEXUS_TRUST_PROXY",
    }


@app.get("/diagnostics")
def diagnostics_endpoint(_: None = Depends(enforce_api_key)):
    if not diagnostics_enabled():
        raise HTTPException(status_code=404, detail="Diagnostyka Ghost Hand jest wyłączona.")
    report = run_diagnostics()
    return report.as_dict()


@app.post("/chat", response_model=ChatResponse)
async def chat(
    body: ChatRequest,
    request: Request,
    _auth: None = Depends(enforce_api_key),
    _rate: None = Depends(enforce_rate_limit),
):
    # STAGE 1 Ghost Hand: diagnostic intercept (no mutations).
    if diagnostics_enabled() and is_diagnostic_intent(body.message):
        report = run_diagnostics(client_notes=body.diagnostics or "")
        return ChatResponse(
            reply=report.as_chat_reply(),
            models_used=[],
            model_answers=[],
            synthesis_model=None,
            selection_model="ghost-diagnostics",
            selection_method="diagnostics",
            ranking=[],
            errors=[],
        )

    try:
        nexus = get_nexus_core()
    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=503,
            detail="Brak poprawnej konfiguracji darmowych modeli NEXUS CORE na serwerze.",
        ) from exc

    history = budget_history(sanitize_history(body.history))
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
    return ChatResponse(
        reply=reply,
        models_used=result.get("models_used", []),
        model_answers=result.get("model_answers", []),
        synthesis_model=result.get("synthesis_model"),
        selection_model=result.get("selection_model"),
        selection_method=result.get("selection_method"),
        ranking=result.get("ranking", []),
        errors=sanitize_provider_errors(result.get("errors", [])),
    )
