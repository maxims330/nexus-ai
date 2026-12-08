#!/usr/bin/env python3
"""Black-box Android UI, lifecycle and chat smoke tests driven through adb."""
import re
import subprocess
import sys
import time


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
        "Timed out waiting for {!r}. Recent app markers:\\n{}".format(
            marker, "\\n".join(relevant[-50:])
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


def tap_ratio(x, y):
    match = re.search(r"(?:Physical|Override) size:\s*(\d+)x(\d+)", adb("shell", "wm", "size"))
    if not match:
        raise AssertionError("Cannot determine emulator display size")
    width, height = map(int, match.groups())
    adb("shell", "input", "tap", str(round(width * x)), str(round(height * y)))
    time.sleep(1)


def type_and_submit(value):
    # Composer sits near the bottom; try a couple of y positions for robustness.
    for y in (0.93, 0.90, 0.95):
        tap_ratio(0.34, y)
        time.sleep(0.4)
    if value:
        adb("shell", "input", "text", value.replace(" ", "%s"))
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
    before = count("NEXUS_LOCAL_REPLY_COMPLETE")
    type_and_submit("2+2")
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before, timeout=30)

    # The backend integration must return the complete, known test token.
    before = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("Reply exactly this token: NEXUS_EMULATOR_REPLY_OK")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before, timeout=20)
    wait_marker("NEXUS_REMOTE_REPLY_COMPLETE", timeout=120, contains="test_token=True")

    # History/settings navigation and return to chat.
    before = count("NEXUS_SCREEN_HISTORY")
    tap_ratio(0.70, 0.055)
    wait_new_marker("NEXUS_SCREEN_HISTORY", before)
    before = count("NEXUS_SCREEN_CHAT")
    tap_ratio(0.84, 0.055)
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    before = count("NEXUS_SCREEN_SETTINGS")
    tap_ratio(0.87, 0.055)
    wait_new_marker("NEXUS_SCREEN_SETTINGS", before)
    before = count("NEXUS_SCREEN_CHAT")
    tap_ratio(0.84, 0.055)
    wait_new_marker("NEXUS_SCREEN_CHAT", before)

    # New conversation action must be responsive.
    before = count("NEXUS_NEW_CONVERSATION")
    tap_ratio(0.58, 0.055)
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
