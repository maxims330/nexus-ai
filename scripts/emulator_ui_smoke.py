#!/usr/bin/env python3
"""Black-box Android UI, lifecycle and chat smoke tests driven through adb."""
import re
import shlex
import subprocess
import sys
import time
import urllib.parse
import xml.etree.ElementTree as ET


COMPONENT = "app.nexusai.nexusai/org.kivy.android.PythonActivity"
PACKAGE = "app.nexusai.nexusai"


def adb(*args, check=True):
    result = subprocess.run(
        ["adb", *args], text=True, stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, timeout=30,
    )
    if check and result.returncode:
        raise RuntimeError("adb {} failed: {}".format(" ".join(args), result.stdout[-2000:]))
    return result.stdout


def run_as_script(script, check=False):
    """Run a shell script inside the app UID via run-as.

    `adb shell` re-tokenizes argv, so `sh -c <script>` must be one remote
    command string with the script properly quoted — otherwise only the
    first word reaches `-c` (e.g. bare `mkdir` → "Needs 1 argument").
    """
    remote = "run-as {} sh -c {}".format(PACKAGE, shlex.quote(script))
    return adb("shell", remote, check=check)


def logcat():
    return adb("logcat", "-d", check=False)


def count(marker):
    return logcat().count(marker)


def wait_marker(marker, timeout=30, *, contains=None, after=0):
    deadline = time.monotonic() + timeout
    last = ""
    while time.monotonic() < deadline:
        last = logcat()
        seen = 0
        for line in last.splitlines():
            if marker in line:
                seen += 1
                if seen > after and (contains is None or contains in line):
                    print("PASS:", line.strip())
                    return line
        time.sleep(2)
    relevant = [line for line in last.splitlines() if "NEXUS_" in line or "Traceback" in line]
    raise AssertionError(
        "Timed out waiting for {!r}. Recent app markers:\n{}".format(
            marker, "\n".join(relevant[-50:])
        )
    )


def wait_new_marker(marker, before, timeout=25):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        current = count(marker)
        if current > before:
            print("PASS: {} observed ({} -> {})".format(marker, before, current))
            return
        time.sleep(1)
    # Pull a diagnostic slice so CI logs show whether dispatch fired at all.
    relevant = [
        line for line in logcat().splitlines()
        if "NEXUS_" in line or "Traceback" in line or "python" in line.lower()
    ]
    print("DIAG logcat tail:\n{}".format("\n".join(relevant[-80:])))
    raise AssertionError("UI action did not emit marker: " + marker)


def display_size():
    match = re.search(r"(?:Physical|Override) size:\s*(\d+)x(\d+)", adb("shell", "wm", "size"))
    if not match:
        raise AssertionError("Cannot determine emulator display size")
    return tuple(map(int, match.groups()))


def tap_xy(x, y):
    adb("shell", "input", "tap", str(int(x)), str(int(y)))
    time.sleep(0.6)


def tap_ratio(x, y):
    # Full-display ratios — prefer content-frame helpers for in-app chrome.
    width, height = display_size()
    tap_xy(round(width * x), round(height * y))


def _density_from_frame(frame):
    """Pixels per dp from content width (emulator reports ~392dp @ 440dpi)."""
    left, _top, right, _bottom = frame
    width_px = max(1, right - left)
    return width_px / 392.0


def header_button_points(root=None):
    """Centers for chat header (+ / Historia / Notatki / Menu).

    0.4.0 inserted Notatki between Historia and Menu — the old 3-button
    geometry tapped Notatki when aiming for Historia. Measure right→left
    from android:id/content with packing: pad16 + Menu52 + gap8 + Notatki66
    + gap8 + Historia66 + gap8 + Plus42.
    """
    if root is None:
        root = dump_ui_root()
    frame = content_frame(root)
    if frame is None:
        width, height = display_size()
        frame = (0, 0, width, height)
    _left, top, right, _bottom = frame
    d = _density_from_frame(frame)
    # Android content starts below the status bar. On the 1080x2280 CI
    # emulator the rendered 42dp buttons center at ~43dp from content top;
    # the old 37dp estimate landed near the upper edge and missed Kivy taps.
    y = top + 43 * d
    # Centers measured from the right edge (padding 16dp).
    menu_x = right - (16 + 26) * d
    notes_x = right - (16 + 52 + 8 + 33) * d
    hist_x = right - (16 + 52 + 8 + 66 + 8 + 33) * d
    plus_x = right - (16 + 52 + 8 + 66 + 8 + 66 + 8 + 21) * d
    points = {
        "new": (round(plus_x), round(y)),
        "history": (round(hist_x), round(y)),
        "notes": (round(notes_x), round(y)),
        "settings": (round(menu_x), round(y)),
    }
    print("PASS: header taps", points, "d={:.2f}".format(d))
    return points


def tap_header_and_wait(header, name, marker, before, timeout=12):
    """Tap a header control at its visual center, retrying tiny Y offsets.

    Kivy's SDL surface is a single native Android view, so UIAutomator cannot
    expose child bounds. Use measured content-frame geometry and require the
    app's own screen marker after each physical tap.
    """
    x, y = header[name]
    _left, top, _right, _bottom = content_frame() or (0, 0, *display_size())
    d = _density_from_frame(content_frame() or (0, 0, *display_size()))
    for offset_dp in (0, -5, 5):
        tap_xy(x, round(y + offset_dp * d))
        deadline = time.monotonic() + timeout / 3
        while time.monotonic() < deadline:
            if count(marker) > before:
                print("PASS: {} opened via tap at ({}, {})".format(marker, x, round(y + offset_dp * d)))
                return
            time.sleep(0.5)
    relevant = [line for line in logcat().splitlines() if marker in line or "NEXUS_SCREEN_" in line]
    raise AssertionError(
        "Header control {!r} did not emit {} after center/offset taps. Recent screen markers: {}".format(
            name, marker, relevant[-20:]
        )
    )


def back_button_point(root=None):
    """Wróć on History/Settings/Notes: padding 16dp, width 80dp, row 48dp."""
    if root is None:
        root = dump_ui_root()
    frame = content_frame(root)
    if frame is None:
        width, height = display_size()
        frame = (0, 0, width, height)
    _left, top, right, _bottom = frame
    d = _density_from_frame(frame)
    x = right - (16 + 40) * d
    y = top + (16 + 24) * d
    point = (round(x), round(y))
    print("PASS: back tap", point)
    return point


def hide_keyboard():
    """Dismiss IME so taps hit the composer/Send, not the open keyboard.

    Only send BACK when the IME reports itself as shown — otherwise BACK
    would leave the chat activity. Never send ESCAPE: with Kivy's
    "virtual keyboard not allowed" mode it can blur the TextInput and
    drop the pending adb-typed text before Send is tapped.
    """
    state = adb("shell", "dumpsys", "input_method", check=False)
    if "mInputShown=true" in state or "mIsShowing=true" in state:
        adb("shell", "input", "keyevent", "4", check=False)  # BACK dismisses IME
        time.sleep(0.5)


# adb `input text` only special-cases `%s` → space. It does NOT URL-decode
# `%2B`, so percent-encoding `+` types the literal characters `%2B` or, with
# a device shell, can fail to insert anything. Use keyevents for operators.
_SAFE_TEXT = re.compile(r"^[A-Za-z0-9._,?!\:\-]+$")
_KEYEVENT_CHARS = {
    "+": "81",   # KEYCODE_PLUS
    "*": "17",   # KEYCODE_STAR
    "/": "76",   # KEYCODE_SLASH
    "=": "70",   # KEYCODE_EQUALS
    "-": "69",   # KEYCODE_MINUS
    " ": "62",   # KEYCODE_SPACE
}


def encode_adb_text(value):
    """Encode a safe alphanumeric chunk for `adb shell input text` (`%s` = space)."""
    return "".join("%s" if char == " " else char for char in value)


def type_text(value):
    """Type into the focused field without losing `+` / other operators."""
    if not value:
        return
    buffer = []

    def flush():
        if not buffer:
            return
        chunk = "".join(buffer)
        buffer.clear()
        adb("shell", "input", "text", encode_adb_text(chunk))
        time.sleep(0.15)

    for char in value:
        if char in _KEYEVENT_CHARS:
            flush()
            adb("shell", "input", "keyevent", _KEYEVENT_CHARS[char])
            time.sleep(0.12)
        elif _SAFE_TEXT.match(char):
            buffer.append(char)
        else:
            flush()
            # Last resort: percent-encode only when keyevent is unavailable.
            adb("shell", "input", "text", urllib.parse.quote(char, safe=""))
            time.sleep(0.12)
    flush()


def dump_ui_root():
    adb("shell", "uiautomator", "dump", "/sdcard/nexus-ui.xml", check=False)
    adb("pull", "/sdcard/nexus-ui.xml", "nexus-ui-smoke.xml", check=False)
    try:
        return ET.parse("nexus-ui-smoke.xml").getroot()
    except Exception:
        return None


def parse_bounds(bounds):
    match = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds or "")
    if not match:
        return None
    return tuple(map(int, match.groups()))


def bounds_center(bounds):
    parsed = parse_bounds(bounds)
    if not parsed:
        return None
    x1, y1, x2, y2 = parsed
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def content_frame(root=None):
    """Locate the NEXUS content surface via uiautomator (Kivy has no EditText)."""
    if root is None:
        root = dump_ui_root()
    if root is None:
        return None
    for node in root.iter("node"):
        if node.attrib.get("resource-id") == "android:id/content":
            parsed = parse_bounds(node.attrib.get("bounds"))
            if parsed:
                return parsed
    # Fall back to the focused SDL/Kivy surface.
    for node in root.iter("node"):
        if node.attrib.get("focused") == "true":
            parsed = parse_bounds(node.attrib.get("bounds"))
            if parsed and parsed[3] - parsed[1] > 400:
                return parsed
    return None


def find_composer_edit_center(root, frame):
    """Accept an EditText only if it sits in the bottom composer band.

    After focus, uiautomator sometimes exposes a spurious top-of-screen
    EditText (IME / accessibility). Using that yanked taps to y≈177 and
    broke MESSAGE_DISPATCHED. Ignore anything above the lower 25% of the
    content frame.
    """
    if root is None or frame is None:
        return None
    _left, top, _right, bottom = frame
    band_top = top + int((bottom - top) * 0.75)
    for node in root.iter("node"):
        clazz = node.attrib.get("class", "")
        if "EditText" not in clazz:
            continue
        parsed = parse_bounds(node.attrib.get("bounds"))
        if not parsed:
            continue
        _x1, y1, _x2, y2 = parsed
        mid_y = (y1 + y2) / 2.0
        if mid_y >= band_top:
            return bounds_center(node.attrib.get("bounds"))
    return None


def composer_row_points(root=None):
    """Return (composer_xy, send_xy) using content-frame geometry, not full wm size.

    The nav bar makes Physical size taller than the Kivy surface; tapping
    `0.93 * display_height` can miss the composer. Anchor to content bottom.
    """
    if root is None:
        root = dump_ui_root()
    frame = content_frame(root)
    if frame is None:
        width, height = display_size()
        frame = (0, 0, width, height)
        print("WARN: no uiautomator content frame; using wm size", frame)
    else:
        print("PASS: content frame", frame)
    left, top, right, bottom = frame
    width = max(1, right - left)
    height = max(1, bottom - top)
    # Composer row ≈ bottom 56dp of the chat surface (~8% of a 750dp-tall frame).
    row_y = bottom - max(48, round(height * 0.045))
    edit = find_composer_edit_center(root, frame)
    if edit:
        print("PASS: bottom-band EditText at", edit)
        composer = (edit[0], row_y)  # keep Y on the composer row
    else:
        composer = (left + round(width * 0.34), row_y)
    send = (right - round(width * 0.08), row_y)
    print("PASS: composer tap {} send tap {}".format(composer, send))
    return composer, send


def composer_tap_point():
    composer, _send = composer_row_points()
    return composer


def send_button_tap_point():
    _composer, send = composer_row_points()
    return send


def arm_smoke_flag():
    """Create the explicit smoke_flag marker in app-private storage (run-as only)."""
    # APP_DIR is android files/; python cwd is files/app — write both.
    script = (
        "mkdir -p files/app && "
        "printf 1 > files/smoke_flag && "
        "printf 1 > files/app/smoke_flag && "
        "ls -la files/smoke_flag files/app/smoke_flag"
    )
    out = run_as_script(script, check=False)
    # ls -la must list smoke_flag; a mangled run-as used to print only mkdir errors.
    if "files/smoke_flag" not in out.replace("./", ""):
        raise AssertionError("Failed to arm smoke_flag via run-as: {}".format(out[:500]))
    print("PASS: smoke_flag armed in app-private storage")
    print("DIAG run-as flag:", out.strip()[:300])


def write_smoke_inbox(value):
    """Drop a one-line message into app-private files (run-as; requires smoke_flag)."""
    payload = value.replace("'", "").replace("\n", " ").strip()
    script = (
        "test -f files/smoke_flag -o -f files/app/smoke_flag || "
        "{{ echo missing-smoke-flag >&2; exit 2; }}; "
        "printf %s {msg} > files/smoke_inbox.txt; "
        "printf %s {msg} > files/app/smoke_inbox.txt; "
        "wc -c files/smoke_inbox.txt files/app/smoke_inbox.txt"
    ).format(msg=shlex.quote(payload))
    out = run_as_script(script, check=False)
    if (
        "missing-smoke-flag" in out
        or "No such file" in out
        or "smoke_inbox.txt" not in out
    ):
        raise AssertionError("smoke inbox write failed: {}".format(out[:500]))
    print("PASS: smoke inbox write attempted ({})".format(payload[:48]))
    print("DIAG run-as inbox:", out.strip()[:300])


def read_private_app_file(name):
    """Read one known app-private JSON file from either supported APP_DIR path."""
    if name not in ("notes_todos.json", "conversations.json"):
        raise ValueError("Unexpected private file name")
    script = (
        "for f in files/{0} files/app/{0}; do "
        "if [ -f \"$f\" ]; then echo ---$f; cat \"$f\"; fi; done"
    ).format(name)
    return run_as_script(script, check=False)


def assert_private_app_file_contains(name, marker):
    content = read_private_app_file(name)
    if marker not in content:
        raise AssertionError(
            "Expected {!r} in app-private {}. Output: {}".format(
                marker, name, content[-1200:]
            )
        )
    print("PASS: {} contains {!r}".format(name, marker))


def corrupt_notes_store_for_recovery_test():
    """Corrupt only the CI emulator's private notes file to exercise recovery."""
    script = (
        "found=0; "
        "for f in files/notes_todos.json files/app/notes_todos.json; do "
        "if [ -f \"$f\" ]; then printf '{broken json' > \"$f\"; "
        "echo \"$f\"; found=1; fi; done; "
        "test \"$found\" -eq 1"
    )
    out = run_as_script(script, check=False)
    if "notes_todos.json" not in out:
        raise AssertionError("Could not locate app-private notes store to corrupt: {}".format(out))
    print("PASS: CI-only notes corruption fixture installed")


def assert_no_traceback_and_alive():
    """Hard gates: process up, no Python Traceback / FATAL in logcat."""
    assert_app_foreground()
    log = logcat()
    if "Traceback (most recent call last):" in log or "FATAL EXCEPTION" in log:
        hits = [
            line for line in log.splitlines()
            if "Traceback" in line or "FATAL EXCEPTION" in line or "AndroidRuntime" in line
        ]
        raise AssertionError(
            "Python Traceback or FATAL EXCEPTION in logcat:\n{}".format("\n".join(hits[-40:]))
        )
    print("PASS: no Traceback/FATAL; process alive")


def type_and_submit(value):
    """Submit via smoke inbox (armed flag) through the real send_message path.

    Kivy on Android logs "virtual keyboard not allowed", so adb `input text`
    is unreliable. CI arms smoke_flag then writes smoke_inbox.txt; the app
    fills the composer and calls the same send_message() as Wyślij.
    """
    hide_keyboard()
    root = dump_ui_root()
    (cx, cy), (sx, sy) = composer_row_points(root)
    # Keep a real composer tap so focus/UI stay exercised.
    tap_xy(cx, cy)
    time.sleep(0.4)
    if value:
        type_text(value)  # best-effort; may be a no-op under SDL
        time.sleep(0.2)
        write_smoke_inbox(value)
        time.sleep(1.2)
    else:
        # Empty submit: exercise Send tap only (inbox must stay empty).
        hide_keyboard()
        _composer, (sx, sy) = composer_row_points()
        tap_xy(sx, sy)
        adb("shell", "input", "keyevent", "66", check=False)
        time.sleep(1.0)


def assert_app_foreground():
    state = adb("shell", "dumpsys", "activity", "activities")
    if PACKAGE not in state or not re.search(r"mResumedActivity|ResumedActivity", state):
        raise AssertionError("NEXUS is not reported as the resumed foreground activity")
    pid = adb("shell", "pidof", PACKAGE).strip()
    if not pid:
        raise AssertionError("NEXUS process is not running")
    print("PASS: foreground activity and process verified (pid={})".format(pid))


def main():
    wait_marker("NEXUS_UI_READY screen=chat", timeout=5)
    assert_no_traceback_and_alive()
    arm_smoke_flag()

    # Empty composer submission must be ignored and must not dispatch a request.
    before = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("")
    if count("NEXUS_MESSAGE_DISPATCHED") != before:
        raise AssertionError("Empty message unexpectedly reached the dispatcher")
    print("PASS: empty message ignored")
    assert_no_traceback_and_alive()

    # Local Brain via the real send_message path (ASCII `help` identity).
    before_local = count("NEXUS_LOCAL_REPLY_COMPLETE")
    before_dispatch = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("help")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before_dispatch, timeout=25)
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before_local, timeout=30)
    assert_no_traceback_and_alive()

    # Backend integration must return the complete, known test token.
    before = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("Reply exactly this token: NEXUS_EMULATOR_REPLY_OK")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before, timeout=25)
    wait_marker("NEXUS_REMOTE_REPLY_COMPLETE", timeout=120, contains="test_token=True")
    assert_no_traceback_and_alive()

    # Real on-device note/todo commands must persist to app-private storage.
    for command, marker in (
        ("zanotuj NEXUS_EMULATOR_NOTE_OK", "NEXUS_EMULATOR_NOTE_OK"),
        ("dodaj do listy NEXUS_EMULATOR_TODO_OK", "NEXUS_EMULATOR_TODO_OK"),
    ):
        before_dispatch = count("NEXUS_MESSAGE_DISPATCHED")
        before_local = count("NEXUS_LOCAL_REPLY_COMPLETE")
        type_and_submit(command)
        wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before_dispatch, timeout=25)
        wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before_local, timeout=30)
        assert_private_app_file_contains("notes_todos.json", marker)
        assert_no_traceback_and_alive()

    # Relative reminders must become timers (not clock alarms at HH:00).
    before_dispatch = count("NEXUS_MESSAGE_DISPATCHED")
    before_local = count("NEXUS_LOCAL_REPLY_COMPLETE")
    type_and_submit("przypomnij mi za 10 minut")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before_dispatch, timeout=25)
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before_local, timeout=30)
    assert_private_app_file_contains("conversations.json", "minutnik")
    assert_no_traceback_and_alive()
    print("PASS: relative reminder uses timer path")

    # Date-qualified alarms must be refused rather than silently set for today.
    before_dispatch = count("NEXUS_MESSAGE_DISPATCHED")
    before_local = count("NEXUS_LOCAL_REPLY_COMPLETE")
    type_and_submit("przypomnij mi jutro o 8")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before_dispatch, timeout=25)
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before_local, timeout=30)
    assert_private_app_file_contains("conversations.json", "Nie ustawiłem alarmu")
    assert_no_traceback_and_alive()

    # History / notes / settings navigation (4-button header) and return to chat.
    hide_keyboard()
    header = header_button_points()
    before = count("NEXUS_SCREEN_HISTORY")
    tap_header_and_wait(header, "history", "NEXUS_SCREEN_HISTORY", before)
    before = count("NEXUS_SCREEN_CHAT")
    tap_xy(*back_button_point())
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    header = header_button_points()
    before = count("NEXUS_SCREEN_NOTES")
    before_body = count("NEXUS_NOTES_BODY")
    tap_header_and_wait(header, "notes", "NEXUS_SCREEN_NOTES", before)
    wait_new_marker("NEXUS_NOTES_BODY", before_body, timeout=12)
    # Body must surface the note/todo we just wrote (not an empty/stale screen).
    wait_marker("NEXUS_NOTES_BODY", timeout=8, contains="NEXUS_EMULATOR_NOTE_OK")
    wait_marker("NEXUS_NOTES_BODY", timeout=8, contains="NEXUS_EMULATOR_TODO_OK")
    print("PASS: notes screen body lists note and todo")
    before = count("NEXUS_SCREEN_CHAT")
    tap_xy(*back_button_point())
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    header = header_button_points()
    before = count("NEXUS_SCREEN_SETTINGS")
    tap_header_and_wait(header, "settings", "NEXUS_SCREEN_SETTINGS", before)
    before = count("NEXUS_SCREEN_CHAT")
    tap_xy(*back_button_point())
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    header = header_button_points()
    before = count("NEXUS_NEW_CONVERSATION")
    tap_header_and_wait(header, "new", "NEXUS_NEW_CONVERSATION", before)
    assert_no_traceback_and_alive()

    adb("shell", "input", "keyevent", "3")
    time.sleep(2)
    adb("shell", "am", "start", "-n", COMPONENT)
    time.sleep(3)
    assert_app_foreground()
    print("PASS: background and foreground resume")

    before = count("NEXUS_UI_READY screen=chat")
    adb("shell", "am", "force-stop", PACKAGE)
    time.sleep(2)
    adb("shell", "am", "start", "-n", COMPONENT)
    wait_new_marker("NEXUS_UI_READY screen=chat", before, timeout=90)
    # Re-arm after cold start — flag lives in app files and survives, but be explicit.
    arm_smoke_flag()
    assert_no_traceback_and_alive()
    print("PASS: cold process restart")

    # Reload a deliberately corrupt notes file. A note command must return a
    # recovery reply, preserve the original bytes, and leave ordinary chat alive.
    corrupt_notes_store_for_recovery_test()
    before = count("NEXUS_UI_READY screen=chat")
    adb("shell", "am", "force-stop", PACKAGE)
    time.sleep(2)
    adb("shell", "am", "start", "-n", COMPONENT)
    wait_new_marker("NEXUS_UI_READY screen=chat", before, timeout=90)
    arm_smoke_flag()

    before_dispatch = count("NEXUS_MESSAGE_DISPATCHED")
    before_local = count("NEXUS_LOCAL_REPLY_COMPLETE")
    type_and_submit("zanotuj NEXUS_CORRUPT_STORE_SHOULD_NOT_OVERWRITE")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before_dispatch, timeout=25)
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before_local, timeout=30)
    assert_private_app_file_contains("conversations.json", "Zapis zablokowany")
    notes_data = read_private_app_file("notes_todos.json")
    if "broken json" not in notes_data or "NEXUS_CORRUPT_STORE_SHOULD_NOT_OVERWRITE" in notes_data:
        raise AssertionError("Corrupt notes file was changed or overwritten: {}".format(notes_data[-1200:]))
    assert_no_traceback_and_alive()

    # Opening Notatki with a corrupt store must show recovery copy, not a blank body.
    hide_keyboard()
    header = header_button_points()
    before = count("NEXUS_SCREEN_NOTES")
    before_body = count("NEXUS_NOTES_BODY")
    tap_header_and_wait(header, "notes", "NEXUS_SCREEN_NOTES", before)
    wait_new_marker("NEXUS_NOTES_BODY", before_body, timeout=12)
    wait_marker("NEXUS_NOTES_BODY", timeout=8, contains="Nie można bezpiecznie wczytać notatek")
    print("PASS: corrupt notes screen shows recovery body")
    before = count("NEXUS_SCREEN_CHAT")
    tap_xy(*back_button_point())
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    # A corrupt notes store must not block unrelated local chat commands.
    before_dispatch = count("NEXUS_MESSAGE_DISPATCHED")
    before_local = count("NEXUS_LOCAL_REPLY_COMPLETE")
    type_and_submit("help")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before_dispatch, timeout=25)
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before_local, timeout=30)
    assert_no_traceback_and_alive()

    print("NEXUS_EMULATOR_INTERACTION_SUITE_OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("NEXUS_EMULATOR_INTERACTION_SUITE_FAILED:", exc, file=sys.stderr)
        sys.exit(1)
