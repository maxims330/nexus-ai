"""Zabezpieczone endpointy /dev/* dla silnika NEXUS DEV.

Wszystkie endpointy w tym module są chronione zależnościami routera:
`enforce_rate_limit` oraz `enforce_api_key` z `backend/security.py`.
Nie polegamy na nieistniejącym middleware ani na domyślnych ustawieniach
reverse proxy. Jedno źródło prawdy chroni cały prefiks /dev/.

Zasady, których ten moduł pilnuje:
* token zatwierdzenia jest wymagany do zastosowania zmiany,
* zmiana treści unieważnia zgodę (sprawdzane w ApprovalStore),
* odrzuconej zmiany nie można ponownie zatwierdzić,
* wycofanie zmiany wymaga tokenu, którym została zatwierdzona,
* nieznane pola żądań są odrzucane, a nie cicho ignorowane,
* tokenów nie logujemy i nie zwracamy w ponownym żądaniu.
"""

from __future__ import annotations

import hmac
import os
from pathlib import Path
from typing import Any, Optional

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from nexus_dev.errors import (
    ApprovalInvalid,
    ApprovalRequired,
    ContentChanged,
    DevEngineError,
    ValidationFailed,
    WorkspaceViolation,
)
from nexus_dev.manager import DevEngine, get_dev_engine
from backend.security import enforce_api_key, enforce_rate_limit


def configured_dev_key() -> str:
    return (os.environ.get("NEXUS_DEV_API_KEY") or "").strip()


def enforce_dev_key(
    x_nexus_dev_key: Optional[str] = Header(default=None),
) -> None:
    """Fail closed: /dev/* is off unless the server sets NEXUS_DEV_API_KEY.

    `enforce_api_key` stays open when NEXUS_API_KEY is empty so old APKs keep
    chatting. /dev must not inherit that: plan/feature return approval tokens,
    so an open /dev would let any anonymous client create and approve changes.
    """
    expected = configured_dev_key()
    if not expected:
        raise HTTPException(
            status_code=404,
            detail="NEXUS DEV jest wyłączony na tym serwerze.",
        )
    provided = (x_nexus_dev_key or "").strip().encode("utf-8")
    wanted = expected.encode("utf-8")
    if len(provided) != len(wanted) or not hmac.compare_digest(provided, wanted):
        raise HTTPException(
            status_code=401,
            detail="Brak lub nieprawidłowy klucz NEXUS DEV.",
        )


router = APIRouter(
    prefix="/dev",
    tags=["nexus-dev"],
    dependencies=[
        Depends(enforce_rate_limit),
        Depends(enforce_dev_key),
        Depends(enforce_api_key),
    ],
)


def _workspace_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _core_or_none():
    """NEXUS CORE albo None; brak modelu nie może wywalić endpointu."""
    try:
        from backend.app import get_nexus_core

        return get_nexus_core()
    except Exception:
        return None


def get_engine() -> DevEngine:
    return get_dev_engine(_workspace_root(), core=_core_or_none())


class DiagnoseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report: str = Field(default="", max_length=4000)
    logs: str = Field(default="", max_length=20000)


class PlanRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report: str = Field(min_length=1, max_length=4000)
    logs: str = Field(default="", max_length=20000)


class FeatureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    request: str = Field(min_length=1, max_length=4000)
    architecture_context: str = Field(default="", max_length=20000)
    feature_name: str = Field(default="", max_length=64)


class DecisionRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str = Field(min_length=1, max_length=64)
    token: str = Field(min_length=8, max_length=256)
    reason: str = Field(default="", max_length=500)


class ChangeOnlyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str = Field(min_length=1, max_length=64)
    targets: list[str] = Field(default_factory=list, max_length=20)


class RollbackRequest(BaseModel):
    """Żądanie wycofania zmiany.

    Token jest obowiązkowy i musi być tym samym tokenem, którym zmiana
    została zatwierdzona. Bez niego posiadacz tokenu klienta mógłby wycofać
    cudzą zmianę, znając jedynie jej `change_id`.

    `extra="forbid"` odrzuca nieznane pola zamiast je po cichu ignorować —
    dzięki temu próba przesłania `force=true` kończy się błędem walidacji,
    a nie cichym przyjęciem żądania z nieoczekiwanym polem.
    """

    model_config = ConfigDict(extra="forbid")

    change_id: str = Field(min_length=1, max_length=64)
    token: str = Field(min_length=8, max_length=256)


class TestsRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    change_id: str = Field(min_length=1, max_length=64)
    targets: list[str] = Field(default_factory=list, max_length=20)


def _engine_error(exc: Exception) -> HTTPException:
    """Zamień wyjątek silnika na bezpieczną odpowiedź HTTP."""
    if isinstance(exc, ApprovalInvalid):
        return HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ContentChanged):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, ApprovalRequired):
        return HTTPException(status_code=404, detail=str(exc))
    if isinstance(exc, ValidationFailed):
        return HTTPException(status_code=422, detail=str(exc))
    if isinstance(exc, WorkspaceViolation):
        return HTTPException(status_code=400, detail=str(exc))
    if isinstance(exc, DevEngineError):
        return HTTPException(status_code=400, detail=str(exc))
    return HTTPException(status_code=500, detail="Błąd silnika NEXUS DEV.")


@router.get("/status")
def dev_status(request: Request) -> dict[str, Any]:
    """Pełny status silnika — wyłącznie dla uwierzytelnionego klienta.

    Informacje operacyjne (`model_available`, `pending_approvals`) są tu,
    a nie w publicznym /health, żeby nie ujawniać rozpoznania systemu
    nieuwierzytelnionemu klientowi.

    Odpowiedź nie zawiera absolutnych ścieżek: `workspace` jest redagowany
    przez `engine.status()`, więc klient nie poznaje struktury serwera.
    """
    from backend.security import configured_api_key

    engine = get_engine()
    status = engine.status()
    # /dev always requires NEXUS_DEV_API_KEY (fail-closed). Chat API key is optional.
    status["auth_enforced"] = bool(configured_dev_key())
    status["chat_api_key_configured"] = bool(configured_api_key())
    status["protected_by"] = (
        "router dependencies: enforce_rate_limit + enforce_dev_key + enforce_api_key"
    )
    return status


@router.post("/diagnose")
def dev_diagnose(body: DiagnoseRequest, request: Request) -> dict[str, Any]:
    engine = get_engine()
    try:
        return engine.diagnose(report=body.report, logs=body.logs or None)
    except Exception as exc:
        raise _engine_error(exc) from exc


@router.post("/plan")
async def dev_plan(body: PlanRequest, request: Request) -> dict[str, Any]:
    engine = get_engine()
    try:
        return await engine.analyze_and_plan(body.report, logs=body.logs or None)
    except Exception as exc:
        raise _engine_error(exc) from exc


@router.post("/feature")
async def dev_feature(body: FeatureRequest, request: Request) -> dict[str, Any]:
    engine = get_engine()
    try:
        return await engine.build_feature(
            body.request,
            architecture_context=body.architecture_context,
            feature_name=body.feature_name,
        )
    except Exception as exc:
        raise _engine_error(exc) from exc


@router.post("/approve")
def dev_approve(body: DecisionRequest, request: Request) -> dict[str, Any]:
    """Zatwierdź i zastosuj zmianę w izolowanym katalogu roboczym.

    Token jest jednorazowy. Zmiana trafia wyłącznie do kopii roboczej,
    nigdy do głównego katalogu projektu ani do main.

    Odpowiedź nie ujawnia absolutnej ścieżki workspace — silnik zwraca ją
    jako identyfikator zredagowany; dane potrzebne do dalszej pracy
    (change_id, lista plików) pozostają dostępne.
    """
    engine = get_engine()
    try:
        return engine.approve(body.change_id, body.token)
    except Exception as exc:
        raise _engine_error(exc) from exc


@router.post("/reject")
def dev_reject(body: DecisionRequest, request: Request) -> dict[str, Any]:
    engine = get_engine()
    try:
        return engine.reject(body.change_id, body.token, body.reason)
    except Exception as exc:
        raise _engine_error(exc) from exc


@router.post("/tests")
def dev_tests(body: TestsRequest, request: Request) -> dict[str, Any]:
    engine = get_engine()
    try:
        return engine.run_tests(body.change_id, body.targets or None)
    except Exception as exc:
        raise _engine_error(exc) from exc


@router.post("/rollback")
def dev_rollback(body: RollbackRequest, request: Request) -> dict[str, Any]:
    """Wycofaj zmianę w izolowanym workspace.

    Wymaga tokenu zatwierdzenia tej konkretnej zmiany. `force=True` nie jest
    i nie będzie wystawiane przez HTTP — model żądania ma `extra="forbid"`,
    więc próba przesłania takiego pola kończy się błędem walidacji.
    """
    engine = get_engine()
    try:
        return engine.rollback(body.change_id, body.token)
    except Exception as exc:
        raise _engine_error(exc) from exc


@router.get("/pending")
def dev_pending(request: Request) -> dict[str, Any]:
    engine = get_engine()
    return {"pending": engine.approvals.list_pending()}


@router.get("/report")
def dev_report(request: Request) -> dict[str, Any]:
    engine = get_engine()
    return engine.build_report()
