"""Corruption-safe JSON load/save for on-device stores (no Kivy dependency)."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any


def atomic_write_text(path: Path, text: str) -> None:
    """Write UTF-8 text via temp file + fsync + replace."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(
        prefix=path.name + ".", suffix=".tmp", dir=str(path.parent)
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temporary_name, path)
    except Exception:
        try:
            os.unlink(temporary_name)
        except OSError:
            pass
        raise


def atomic_write_json(path: Path, data: Any) -> None:
    atomic_write_text(path, json.dumps(data, ensure_ascii=False, indent=2))


def load_json_file(path: Path, default: Any) -> tuple[Any, str | None]:
    """Load JSON from path.

    Returns (data, error). Missing file → (default copy, None).
    Unreadable/corrupt JSON → (default copy, Polish error) without deleting the file.
    """
    path = Path(path)
    empty = default.copy() if isinstance(default, dict) else (
        list(default) if isinstance(default, list) else default
    )
    try:
        raw_text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return empty, None
    except UnicodeError:
        return empty, "Plik nie zawiera poprawnego UTF-8."
    except OSError as exc:
        return empty, "Nie można odczytać pliku: {}".format(type(exc).__name__)

    try:
        data = json.loads(raw_text)
    except (json.JSONDecodeError, UnicodeError):
        return empty, "Plik JSON jest uszkodzony."

    if isinstance(default, dict) and isinstance(data, dict):
        # Merge so upgrades keep new AI knobs without wiping user values.
        merged = default.copy()
        merged.update(data)
        return merged, None
    if data is None:
        return empty, None
    return data, None
