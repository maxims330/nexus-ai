# NEXUS AI 1.0.1 — overhaul status

Branch: `fix/nexus-complete-overhaul`

## Critical fix already shipped
- `kv_layout.py` was reduced to PLACEHOLDER (11 bytes). Restored full layout.
Without that restore the app had no usable UI.

## Implemented for real
- Instant theme selection via tiles (`settings_actions.py`); persists to settings.json
- Autosave for model / response length / thinking / profile fields
- HTTPS URL still explicit save + probe (safety)
- Conversation store with prune of empty chats
- Client rejection of garbage short replies (`reply_quality.py`)
- Attachment picker:
  - Android: `ACTION_GET_CONTENT` via pyjnius when runtime provides it
  - Desktop: Kivy filechooser
  - Removable chips in composer
  - Text documents can inject preview text into the message body

## Not claimed as complete without device proof
- Vision / image understanding by the model (backend `/chat` is text JSON)
- Full multipart file upload endpoint
- Pixel-perfect match to ChatGPT/Gemini (own NEXUS red/black identity)
- Emulator screenshots from this CI agent (design previews generated offline)

## Visual identity
Default palette key `mint` is branded **NEXUS RED** (deep black + neon crimson).
Additional themes: REACTOR, OBSIDIAN, EMBER, PHANTOM.

## How to verify on device (after you approve APK)
1. Theme tile changes all screens immediately; survives restart.
2. + opens system picker on Android (grant storage if prompted).
3. Chips appear; remove works; send includes attachment note / text preview.
4. Chat, history, hub, settings navigation without crash.
