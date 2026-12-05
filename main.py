"""NEXUS AI entry — jawne, weryfikowalne wstrzykniecie mixinow.

Kazda metoda jest sprawdzana przed przypisaniem. Brak wymaganej metody to
blad startu z czytelnym komunikatem, a nie ciche pominiecie i awaria pozniej.
"""
import faulthandler
import os
import sys
import threading
import traceback
from pathlib import Path

_CRASH_FILE = None


def _install_crash_logging() -> None:
    global _CRASH_FILE

    def _write_crash(kind, exc_type, exc_value, exc_tb) -> None:
        try:
            from kivy.app import App
            app = App.get_running_app()
            root = Path(app.user_data_dir) if app else Path(os.environ.get("HOME", "."))
            root.mkdir(parents=True, exist_ok=True)
            with (root / "nexus-crash.log").open("a", encoding="utf-8") as handle:
                handle.write("\n\n=== {} ===\n".format(kind))
                traceback.print_exception(exc_type, exc_value, exc_tb, file=handle)
                handle.flush()
        except Exception:
            try:
                traceback.print_exception(exc_type, exc_value, exc_tb, file=sys.stderr)
            except Exception:
                pass

    previous = sys.excepthook

    def _main_hook(exc_type, exc_value, exc_tb):
        _write_crash("UNHANDLED MAIN THREAD", exc_type, exc_value, exc_tb)
        previous(exc_type, exc_value, exc_tb)

    sys.excepthook = _main_hook

    if hasattr(threading, "excepthook"):
        def _thread_hook(args):
            _write_crash("UNHANDLED THREAD: {}".format(args.thread.name),
                         args.exc_type, args.exc_value, args.exc_traceback)
        threading.excepthook = _thread_hook

    try:
        from kivy.app import App
        app = App.get_running_app()
        root = Path(app.user_data_dir) if app else Path(os.environ.get("HOME", "."))
        root.mkdir(parents=True, exist_ok=True)
        _CRASH_FILE = (root / "nexus-native-crash.log").open("a", encoding="utf-8")
        faulthandler.enable(file=_CRASH_FILE, all_threads=True)
    except Exception:
        pass


_install_crash_logging()

from nexus_ui.app import NexusApp
from nexus_ui.attachment_actions import AttachmentActionsMixin
from nexus_ui.runtime_fixes import RuntimeFixesMixin
from nexus_ui.settings_actions import SettingsActionsMixin


class NexusStartupError(RuntimeError):
    """Raised when a mixin the app depends on is missing or incomplete."""


def _install(target, mixin, names, required=True):
    """Copy explicitly named methods; collect (and optionally reject) gaps."""
    missing = []
    for name in names:
        method = getattr(mixin, name, None)
        if method is None or not callable(method):
            missing.append(name)
            continue
        setattr(target, name, method)
    if missing and required:
        raise NexusStartupError(
            "{}.{} nie dostarcza wymaganych metod: {}".format(
                mixin.__module__, mixin.__name__, ", ".join(sorted(missing))
            )
        )
    return missing


def install_mixins() -> dict:
    """Wire every mixin in one place. Returns a report of what was installed."""
    report = {"installed": {}, "missing_optional": {}}

    report["installed"]["SettingsActionsMixin"] = _install(
        NexusApp, SettingsActionsMixin,
        ("rebuild_theme_tiles", "select_theme_instant", "autosave_from_spinners",
         "autosave_profile_fields", "save_connection_settings"),
    )

    report["missing_optional"]["AttachmentActionsMixin"] = _install(
        NexusApp, AttachmentActionsMixin,
        ("open_plus_menu", "_refresh_attachment_bar", "_remove_attachment",
         "_compose_message_with_attachments"),
        required=False,
    )

    report["installed"]["RuntimeFixesMixin"] = _install(
        NexusApp, RuntimeFixesMixin,
        ("_fill_settings_screen", "open_plus_menu", "_refresh_attachment_bar",
         "_remove_attachment", "_compose_outgoing", "_collect_local_crash_diagnostics",
         "_prepare_outgoing_worker", "_finish_outgoing_preparation",
         "_finish_outgoing_preparation_impl", "_request_reply", "_request_reply_impl",
         "send_message"),
    )
    return report


_MIXIN_REPORT = install_mixins()

if __name__ == "__main__":
    NexusApp().run()
