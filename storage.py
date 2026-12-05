"""Local JSON persistence and HTTPS URL validation for NEXUS mobile."""

from __future__ import annotations

import json
import os
import uuid
from pathlib import Path
from urllib.parse import urlsplit

from nexus_ui.secure_store import (
    SecureStoreUnavailable,
    decrypt_secret,
    encrypt_secret,
)

DEFAULT_SETTINGS = {
    "assistant_name": "NEXUS",
    "personality": "Przyjazny i konkretny",
    "custom_instructions": "",
    "api_url": "https://nexus-ai-backend-4z66.onrender.com",
    "preferred_model": "auto",
    "response_length": "balanced",
    "thinking_mode": "standard",
    "multi_brain": False,
    "theme": "mint",
    "ghost_session_token": "",
    "client_token": "",
}

_SETTINGS_SECRETS = ("client_token", "ghost_session_token")


def _is_settings_file(path: Path) -> bool:
    return Path(path).name == "settings.json"


import threading

# One lock per target path. Two screens (chat + settings) can write the same
# JSON file at the same moment on Android; without this the loser of the race
# silently overwrites the winner and the user loses history.
_PATH_LOCKS: dict[str, threading.RLock] = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.RLock:
    key = str(Path(path).resolve())
    with _PATH_LOCKS_GUARD:
        lock = _PATH_LOCKS.get(key)
        if lock is None:
            lock = threading.RLock()
            _PATH_LOCKS[key] = lock
        return lock


def _write_json_atomic(path: Path, data) -> None:
    """Atomically replace a JSON file, serialised per path.

    The temporary file is fsynced before os.replace, and its parent directory is
    fsynced after, so a crash or battery pull cannot leave a half-written file.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with _lock_for(path):
        temporary = path.with_name(path.name + "." + uuid.uuid4().hex + ".tmp")
        try:
            payload = json.dumps(data, ensure_ascii=False, indent=2)
            with temporary.open("w", encoding="utf-8") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(str(temporary), str(path))
            try:
                dir_fd = os.open(str(path.parent), os.O_RDONLY)
                try:
                    os.fsync(dir_fd)
                finally:
                    os.close(dir_fd)
            except (OSError, AttributeError):
                # Directory fsync is not available on every platform; the
                # os.replace above is still atomic.
                pass
        finally:
            try:
                temporary.unlink(missing_ok=True)
            except OSError:
                pass


def _decode_settings_secrets(path: Path, data: dict) -> dict:
    """Load encrypted secrets and migrate any legacy plaintext values immediately."""
    migrated = False
    for field in _SETTINGS_SECRETS:
        encrypted_key = field + "_encrypted"
        encrypted = data.pop(encrypted_key, None)
        legacy_plaintext = data.pop(field, None)
        if encrypted:
            try:
                data[field] = decrypt_secret(encrypted)
            except SecureStoreUnavailable:
                # A restored settings file may outlive its Android Keystore key.
                # Drop the unusable ciphertext and require the user to enter it again.
                data[field] = ""
                migrated = True
        elif legacy_plaintext:
            data[field] = str(legacy_plaintext)
            migrated = True
        else:
            data[field] = ""

    if migrated:
        try:
            _write_settings_json(path, data)
        except SecureStoreUnavailable:
            # Never leave a legacy plaintext token on disk if Keystore migration fails.
            for field in _SETTINGS_SECRETS:
                data[field] = ""
            _write_json_atomic(path, data)
    return data


def _write_settings_json(path: Path, data: dict) -> None:
    payload = dict(data)
    for field in _SETTINGS_SECRETS:
        secret = str(payload.pop(field, "") or "")
        payload.pop(field + "_encrypted", None)
        if secret:
            payload[field + "_encrypted"] = encrypt_secret(secret)
    _write_json_atomic(path, payload)


def load_json(path: Path, default):
    """Load JSON, quarantining a corrupt file instead of silently losing data.

    A truncated or corrupted file (crash mid-write on an old build, full disk)
    used to return the default and the NEXT save overwrote the broken file with
    an empty one. The bytes are now preserved next to the original so history
    can be recovered by hand.
    """
    path = Path(path)
    try:
        with _lock_for(path):
            with path.open("r", encoding="utf-8") as handle:
                data = json.load(handle)
        if isinstance(default, dict) and isinstance(data, dict):
            merged = default.copy()
            merged.update({k: v for k, v in data.items() if k in default or k in data})
            for key, value in default.items():
                merged.setdefault(key, value)
            if _is_settings_file(path) and all(field in default for field in _SETTINGS_SECRETS):
                return _decode_settings_secrets(path, merged)
            return merged
        return data if isinstance(data, type(default)) else (
            default.copy() if isinstance(default, dict) else default
        )
    except (OSError, ValueError, TypeError) as exc:
        _quarantine_corrupt_file(path, exc)
        return default.copy() if isinstance(default, dict) else (
            list(default) if isinstance(default, list) else default
        )


def _quarantine_corrupt_file(path: Path, exc: BaseException) -> None:
    """Keep the unreadable bytes for manual recovery; never delete user data."""
    try:
        if not path.exists():
            return
        backup = path.with_name(path.name + ".corrupt-" + uuid.uuid4().hex[:8])
        path.replace(backup)
    except OSError:
        # If even the backup fails, leave the file alone rather than destroying it.
        pass


def save_json(path: Path, data) -> None:
    """Atomically persist JSON; settings secrets are encrypted before touching disk."""
    if _is_settings_file(path) and isinstance(data, dict) and any(field in data for field in _SETTINGS_SECRETS):
        _write_settings_json(path, data)
        return
    _write_json_atomic(path, data)


def is_valid_backend_url(value: str) -> bool:
    try:
        parsed = urlsplit((value or "").strip())
        return (
            parsed.scheme == "https"
            and bool(parsed.hostname)
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
            and not parsed.query
            and not parsed.fragment
        )
    except ValueError:
        return False


def sanitize_history(raw) -> list[dict]:
    if not isinstance(raw, list):
        return []
    cleaned = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        role = item.get("role")
        content = item.get("content")
        if role in ("user", "assistant") and isinstance(content, str) and content.strip():
            cleaned.append({"role": role, "content": content.strip()[:8000]})
    return cleaned[-100:]


def sanitize_memory(raw) -> list[str]:
    if not isinstance(raw, list):
        return []
    items = []
    for item in raw:
        if isinstance(item, str) and item.strip():
            items.append(item.strip()[:500])
    return items[:50]
