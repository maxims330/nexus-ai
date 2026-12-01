"""NEXUS AI entry — install mixins; RuntimeFixes wins over older methods."""

from nexus_ui.app import NexusApp
from nexus_ui.attachment_actions import AttachmentActionsMixin
from nexus_ui.runtime_fixes import RuntimeFixesMixin
from nexus_ui.settings_actions import SettingsActionsMixin

for _name in (
    "rebuild_theme_tiles",
    "select_theme_instant",
    "autosave_from_spinners",
    "autosave_profile_fields",
    "save_connection_settings",
):
    setattr(NexusApp, _name, getattr(SettingsActionsMixin, _name))

for _name in (
    "open_plus_menu",
    "_refresh_attachment_bar",
    "_remove_attachment",
    "_compose_message_with_attachments",
):
    if hasattr(AttachmentActionsMixin, _name):
        setattr(NexusApp, _name, getattr(AttachmentActionsMixin, _name))

# Highest priority: no settings crash, solid send + attachments.
for _name in (
    "_fill_settings_screen",
    "open_plus_menu",
    "_refresh_attachment_bar",
    "_remove_attachment",
    "_compose_outgoing",
    "send_message",
    "_request_reply",
):
    setattr(NexusApp, _name, getattr(RuntimeFixesMixin, _name))

if __name__ == "__main__":
    NexusApp().run()
