# Development Guide (for humans and AI assistants)

This file helps ChatGPT, Grok, Claude and others work faster and safer on NEXUS AI.

## Quick commands

```bash
# Run all tests
python -m pytest tests/ -q

# Run only phone-related tests
python -m pytest tests/test_phone_build_source.py tests/test_phone_appearance.py tests/test_local_brain.py -q

# Sync phone ZIP after editing phone/main.py
python scripts/sync_phone_zip.py

# Check ZIP is in sync
python scripts/sync_phone_zip.py --check
```

## Project layout

- `phone/` — Android Kivy client (`main.py`, `appearance.py`, `local_brain.py`)
- `backend/` — FastAPI app
- `nexus_core/` — free model router
- `nexus_ghost/` — Ghost Hand code repair
- `tests/` — unit and integration tests
- `.github/workflows/` — CI (APK build, core tests)

## Rules (do not break)

1. **Zero-cost** — only free models (Groq, Cloudflare, OpenRouter free). No paid fallback.
2. **No secrets in code** — keys stay in environment variables.
3. **Backward compatible** — Android ↔ backend API must keep working.
4. **Tests must pass** — run `pytest tests/` before committing.
5. **Phone ZIP** — after changing `phone/main.py` run `python scripts/sync_phone_zip.py`.

## Common tasks for AI assistants

- Add a local command → edit `phone/main.py` (`send_message` / slash handlers) + test in `tests/`.
- Change theme → `phone/appearance.py` (`_PALETTES`, `ACCENTS`).
- Fix backend endpoint → `backend/app.py` + corresponding test.
- Ghost Hand → `nexus_ghost/` (only active when `NEXUS_GHOST_WORKSPACE` is set).

## Diagnostic for the user

On the phone the user can type:
- `nexus diag` or `/diag` — secret-free report (auto-copied to clipboard)
- `/help` — list of slash commands

## Current branch

Work on `security/block-public-http-034` unless told otherwise.
Do not merge to production without explicit request.
