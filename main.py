"""NEXUS AI entry — install mixins; RuntimeFixes wins over older methods."""

# Capture Python-level startup crashes on Android instead of losing the traceback
# when the process exits. The file is stored in the app's private data directory.
import faulthandler
import os
import sys
import threading
import traceback
from pathlib import Path


_CRASH_FILE = None


def _install_crash_logging() -> None:
    global _CRASH_FILE

    def _write_crash(kind: str, exc_type, exc_value, exc_tb) -> None:
        try:
            from kivy.app import App
            app = App.get_running_app()
            root = Path(app.user_data_dir) if app else Path(os.environ.get("HOME", "."))
            root.mkdir(parents=True, exist_ok=True)
            with (root / "nexus-crash.log").open("a", encoding="utf-8") as handle:
                handle.write("\\n\\n=== {} ===\\n".format(kind))
                traceback.print_exception(exc_type, exc_value, exc_tb, file=handle)
                handle.flush()
        except Exception:
            try:
                traceback.print_exception(exc_type, exc_value, exc_tb, file=sys.stderr)
            except Exception:
                pass

    previous_hook = sys.excepthook

    def _main_hook(exc_type, exc_value, exc_tb):
        _write_crash("UNHANDLED MAIN THREAD", exc_type, exc_value, exc_tb)
        previous_hook(exc_type, exc_value, exc_tb)

    sys.excepthook = _main_hook

    if hasattr(threading, "excepthook"):
        def _thread_hook(args):
            _write_crash("UNHANDLED THREAD: {}".format(args.thread.name), args.exc_type, args.exc_value, args.exc_traceback)
        threading.excepthook = _thread_hook

    try:
        from kivy.app import App
        log_root = Path(App.get_running_app().user_data_dir) if App.get_running_app() else Path(os.environ.get("HOME", "."))
        log_root.mkdir(parents=True, exist_ok=True)
        _CRASH_FILE = (log_root / "nexus-native-crash.log").open("a", encoding="utf-8")
        faulthandler.enable(file=_CRASH_FILE, all_threads=True)
    except Exception:
        pass


_install_crash_logging()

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
    "on_api_url_changed",
    "reset_api_url",
    "flush_settings_save",
    "settings_back",
    "_refresh_settings_info",
    "_confirm_destructive",
    "confirm_clear_memory",
    "open_choice_picker",
    "_clear_memory",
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
    # 0.4.1: streaming answers, Stop, local everyday commands, share.
    "_notes",
    "_local_turn",
    "_try_local",
    "send_or_stop",
    "_set_generating",
    "_unlock_send",
    "cancel_generation",
    "_is_current",
    "_begin_stream_entry",
    "_append_stream_delta",
    "_set_status_if_current",
    "_fail",
    "_request_blocking",
    "_request_stream",
    "_show_reply",
    "_show_error",
    "share_text",
):
    setattr(NexusApp, _name, getattr(RuntimeFixesMixin, _name))

if __name__ == "__main__":
    NexusApp().run()
