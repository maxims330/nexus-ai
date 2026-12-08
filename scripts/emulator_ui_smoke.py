#!/usr/bin/env python3
"""Black-box Android UI, lifecycle and chat smoke tests driven through adb."""
import re
import subprocess
import sys
import time
import urllib.parse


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
    raise AssertionError("UI action did not emit marker: " + marker)


def display_size():
    match = re.search(r"(?:Physical|Override) size:\s*(\d+)x(\d+)", adb("shell", "wm", "size"))
    if not match:
        raise AssertionError("Cannot determine emulator display size")
    return map(int, match.groups())


def tap_ratio(x, y):
    width, height = display_size()
    adb("shell", "input", "tap", str(round(width * x)), str(round(height * y)))
    time.sleep(1)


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


def type_and_submit(value):
    # Focus composer (left/center of bottom input row).
    tap_ratio(0.34, 0.93)
    if value:
        adb("shell", "input", "text", encode_adb_text(value))
        time.sleep(0.5)
    # Prefer the Wyślij button — more reliable than Enter on some Kivy/SDL builds.
    tap_ratio(0.93, 0.93)
    # Also fire Enter for multiline=False on_text_validate as a backup.
    adb("shell", "input", "keyevent", "66")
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
    # Use encoded "2+2" so adb does not turn '+' into a space.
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
    # Header: [title ...][+][Historia][Menu] — ratios for 1080-wide Pixel 4.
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

    # New conversation action must be responsive ("+" near right of title).
    before = count("NEXUS_NEW_CONVERSATION")
    tap_ratio(0.62, 0.055)
    wait_new_marker("NEXUS_NEW_CONVERSATION", before)

    # Android HOME -> return to NEXUS. Verify the app remains alive and foregrounded.
    adb("shell", "input", "keyevent", "3")
    time.sleep(2)
    adb("shell", "am", "start", "-n", COMPONENT)
    time.sleep(3)
    assert_app_foreground()
    print("PASS: background and foreground resume")

    # A full process restart must boot back to the real chat-ready state.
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
