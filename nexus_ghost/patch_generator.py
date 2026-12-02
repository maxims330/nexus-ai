
"""Safe patch generation interface for Ghost Hand.

Does not call paid APIs. Returns a clear limitation when it cannot generate.
"""

from __future__ import annotations

from typing import Optional


def generate_patch_for_plan(plan: dict, diagnostics: dict) -> Optional[str]:
    """Attempt to generate a minimal patch.

    Currently returns None and a clear limitation. Real AI generation
    can be plugged in later without changing the call sites.
    """
    # Placeholder: no automatic generation yet.
    # Returning None signals the caller to report "patch_required".
    return None


def describe_limitation() -> str:
    return (
        "Ghost Hand przygotował izolowane środowisko, ale nie generuje "
        "automatycznie poprawek kodu. Potrzebna jest ręczna poprawka (patch)."
    )
