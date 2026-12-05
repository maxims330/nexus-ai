"""Wspólne typy błędów silnika NEXUS DEV."""

from __future__ import annotations


class DevEngineError(RuntimeError):
    """Błąd bazowy silnika rozwoju."""


class ApprovalRequired(DevEngineError):
    """Operacja wymaga zatwierdzenia użytkownika, którego nie ma."""


class ApprovalInvalid(DevEngineError):
    """Token zatwierdzenia jest nieprawidłowy, wygasł lub został już użyty."""


class ContentChanged(DevEngineError):
    """Treść zmiany zmieniła się po zatwierdzeniu — zgoda jest nieaktualna."""


class WorkspaceViolation(DevEngineError):
    """Operacja próbowała wyjść poza kontrolowany katalog roboczy."""


class ValidationFailed(DevEngineError):
    """Zmiana nie przeszła walidacji statycznej."""
