#!/usr/bin/env python3
"""Black-box Android UI, lifecycle and chat smoke tests driven through adb."""
import re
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
    width, height = display_size()
    tap_xy(round(width * x), round(height * y))


def hide_keyboard():
    """Dismiss IME so taps hit the composer/Send, not the open keyboard.

    Only send BACK when the IME reports itself as shown — otherwise BACK
    would leave the chat activity.
    """
    state = adb("shell", "dumpsys", "input_method", check=False)
    if "mInputShown=true" in state or "mIsShowing=true" in state:
        adb("shell", "input", "keyevent", "4", check=False)  # BACK dismisses IME
        time.sleep(0.5)
    else:
        adb("shell", "input", "keyevent", "111", check=False)  # ESCAPE no-op if closed
        time.sleep(0.2)


def encode_adb_text(value):
    """Encode text for `adb shell input text`.

    Space must be `%s`. Other reserved shell/input characters need percent-encoding
    (`+` especially — otherwise `2+2` becomes `2 2` and Local Brain misses it).
    """
    out = []
    for char in value:
        if char == " ":
            out.append("%s")
        elif char.isalnum() or char in ("-", "_", ".", ",", "?", "!", ":"):
            out.append(char)
        else:
            out.append(urllib.parse.quote(char, safe=""))
    return "".join(out)


def dump_ui_root():
    adb("shell", "uiautomator", "dump", "/sdcard/nexus-ui.xml", check=False)
    adb("pull", "/sdcard/nexus-ui.xml", "nexus-ui-smoke.xml", check=False)
    try:
        return ET.parse("nexus-ui-smoke.xml").getroot()
    except Exception:
        return None


def bounds_center(bounds):
    match = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds or "")
    if not match:
        return None
    x1, y1, x2, y2 = map(int, match.groups())
    return ((x1 + x2) / 2.0, (y1 + y2) / 2.0)


def find_edit_center(root):
    if root is None:
        return None
    for node in root.iter("node"):
        clazz = node.attrib.get("class", "")
        if "EditText" in clazz and node.attrib.get("bounds"):
            return bounds_center(node.attrib.get("bounds"))
    return None


def composer_tap_point():
    """Prefer uiautomator EditText bounds; fall back to bottom-left composer ratio."""
    root = dump_ui_root()
    center = find_edit_center(root)
    if center:
        print("PASS: composer EditText at", center)
        return center
    width, height = display_size()
    point = (round(width * 0.34), round(height * 0.93))
    print("WARN: no EditText in uiautomator dump; fallback composer tap", point)
    return point


def send_button_tap_point():
    width, height = display_size()
    # Wyślij sits at the bottom-right of the composer row.
    return (round(width * 0.93), round(height * 0.93))


def type_and_submit(value):
    hide_keyboard()
    cx, cy = composer_tap_point()
    tap_xy(cx, cy)
    time.sleep(0.4)
    if value:
        adb("shell", "input", "text", encode_adb_text(value))
        time.sleep(0.5)
    hide_keyboard()
    sx, sy = send_button_tap_point()
    tap_xy(sx, sy)
    # Backup: Enter for multiline=False on_text_validate.
    adb("shell", "input", "keyevent", "66", check=False)
    time.sleep(2)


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

    # Empty composer submission must be ignored and must not dispatch a request.
    before = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("")
    if count("NEXUS_MESSAGE_DISPATCHED") != before:
        raise AssertionError("Empty message unexpectedly reached the dispatcher")
    print("PASS: empty message ignored")

    # Local Brain must answer without consuming a remote provider request.
    before_local = count("NEXUS_LOCAL_REPLY_COMPLETE")
    before_dispatch = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("2+2")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before_dispatch, timeout=20)
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before_local, timeout=30)

    # The backend integration must return the complete, known test token.
    before = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("Reply exactly this token: NEXUS_EMULATOR_REPLY_OK")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before, timeout=20)
    wait_marker("NEXUS_REMOTE_REPLY_COMPLETE", timeout=120, contains="test_token=True")

    # History/settings navigation and return to chat.
    hide_keyboard()
    before = count("NEXUS_SCREEN_HISTORY")
    tap_ratio(0.78, 0.055)
    wait_new_marker("NEXUS_SCREEN_HISTORY", before)
    before = count("NEXUS_SCREEN_CHAT")
    tap_ratio(0.90, 0.055)
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    before = count("NEXUS_SCREEN_SETTINGS")
    tap_ratio(0.92, 0.055)
    wait_new_marker("NEXUS_SCREEN_SETTINGS", before)
    before = count("NEXUS_SCREEN_CHAT")
    tap_ratio(0.90, 0.055)
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    before = count("NEXUS_NEW_CONVERSATION")
    tap_ratio(0.62, 0.055)
    wait_new_marker("NEXUS_NEW_CONVERSATION", before)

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
    assert_app_foreground()
    print("PASS: cold process restart")

    print("NEXUS_EMULATOR_INTERACTION_SUITE_OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("NEXUS_EMULATOR_INTERACTION_SUITE_FAILED:", exc, file=sys.stderr)
        sys.exit(1)
