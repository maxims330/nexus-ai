from functools import lru_cache
import re

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from backend.core import build_instructions, sanitize_history
from nexus_core.engine import NexusCore, NexusCoreError

app = FastAPI(title="NEXUS AI Backend", version="0.2.0")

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
        cleaned.append({"model": model[:64], "error": redacted[:300]})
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


@lru_cache(maxsize=1)
def get_nexus_core() -> NexusCore:
    """Load free-provider configuration once; secrets remain in server env."""
    return NexusCore.from_env()


@app.get("/health")
def health():
    return {"status": "ok", "service": "nexus-ai", "engine": "NEXUS CORE"}


@app.post("/chat", response_model=ChatResponse)
async def chat(body: ChatRequest):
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
    return ChatResponse(
        reply=reply,
        models_used=result.get("models_used", []),
        model_answers=result.get("model_answers", []),
        synthesis_model=result.get("synthesis_model"),
        errors=sanitize_provider_errors(result.get("errors", [])),
    )
