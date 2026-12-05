"""NEXUS AI entry point.

Crash logging is initialized by NexusAppBase.build() after Kivy has created
its private app data directory. Do not touch HOME or create files at import time.
"""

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
    "_collect_local_crash_diagnostics",
    "_prepare_outgoing_worker",
    "_finish_outgoing_preparation",
    "_finish_outgoing_preparation_impl",
    "_request_reply",
    "_request_reply_impl",
    "send_message",
    "write_device_diagnostic_report",
    "_write_diagnostic_report_from_menu",
):
    setattr(NexusApp, _name, getattr(RuntimeFixesMixin, _name))

if __name__ == "__main__":
    NexusApp().run()
