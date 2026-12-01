"""NEXUS AI entry point — theme autosave mixin installed at launch."""

from nexus_ui.app import NexusApp
from nexus_ui.settings_actions import SettingsActionsMixin

# Attach instant-settings methods without rewriting the large app.py module.
for _name in (
    "rebuild_theme_tiles",
    "select_theme_instant",
    "autosave_from_spinners",
    "autosave_profile_fields",
    "save_connection_settings",
):
    setattr(NexusApp, _name, getattr(SettingsActionsMixin, _name))

if __name__ == "__main__":
    NexusApp().run()
