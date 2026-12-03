# NEXUS AI 1.0.8 — visual rebuild and verification status

Branch: `fix/nexus-visual-redesign-2026-12`
Base: `feature/nexus-models-ghost-hand` at `da2c9f97ca8947776bd3a8b685362e15dd479774`

## Visual problems confirmed from the supplied screen recording

- The empty chat showed a tiny greeting card at the bottom of an otherwise empty screen.
- The top navigation and composer used cramped, generic controls.
- Attachment and message actions opened plain button-only popups.
- Settings were presented as a long, visually flat sequence of controls.
- The theme key `mint` was actually configured with a crimson palette and labelled NEXUS RED.

## Changes in 1.0.8

- Rebuilt the mobile chat layout with a branded header, clearer navigation, a centered empty-chat welcome view, quick prompt starters, and a simplified composer.
- Removed the generic overflow menu from the composer; assistant answer actions remain available through the existing long-press interaction.
- Reorganized history and settings into clearer sections with consistent spacing, typography, rounded surfaces, and descriptions.
- Grouped settings into dedicated visual cards for appearance, assistant profile, models, connection, and memory/history.
- Preserved live conversation search while rebuilding the history screen.
- Corrected the `mint` palette to dark graphite with mint accents.
- Kept the existing application IDs and callbacks used by chat, history, model selection, attachments, settings, memory, and backend configuration.
- Bumped the Android package version to 1.0.8.

## Verification still required

- GitHub Actions must pass source checks, regression tests, APK build, package/permission checks, and signature verification.
- Android runtime behavior and final appearance must still be checked on the target HyperOS device.
- No claim is made that CI can prove device-specific keyboard, touch, or rendering behavior.

CI note: legacy theme assertion updated to validate the mint palette in this branch.

## 1.0.9 indigo redesign verification notes

- Replaced the old green/red theme presentation with black, indigo and violet palettes.
- Added vector NEXUS logo and vector-drawn navigation/composer icons.
- Fixed the settings screen crash caused by the removed legacy `theme_select` ID.
- Connected `SettingsActionsMixin` to `NexusAppBase`, restoring theme selection, autosave and connection callbacks.
- Added regression checks for settings callback wiring, stale IDs, and legacy icon glyphs.
- Android build and device runtime validation remain pending.
- CI now parses the KV layout with Kivy on the build host before running regression tests and building the APK.

CI trigger after 1.0.9 merge: build the merged app source on the model-integration branch, including Kivy KV parsing, Python regression tests, APK signing/package checks and artifact upload. Device runtime validation remains a separate required check.