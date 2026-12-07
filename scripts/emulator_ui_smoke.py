#!/usr/bin/env python3
"""Black-box Android UI smoke tests driven only through adb input/logcat."""
import re
import subprocess
import sys
import time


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


def wait_marker(marker, timeout=30, *, contains=None):
    deadline = time.monotonic() + timeout
    last = ""
    while time.monotonic() < deadline:
        last = logcat()
        for line in last.splitlines():
            if marker in line and (contains is None or contains in line):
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
    match = re.search(r"(?:Physical|Override) size:\\s*(\\d+)x(\\d+)", adb("shell", "wm", "size"))
    if not match:
        raise AssertionError("Cannot determine emulator display size")
    width, height = map(int, match.groups())
    adb("shell", "input", "tap", str(round(width * x)), str(round(height * y)))
    time.sleep(1)


def type_and_submit(value):
    tap_ratio(0.34, 0.93)
    adb("shell", "input", "text", value.replace(" ", "%s"))
    adb("shell", "input", "keyevent", "66")
    time.sleep(2)


def main():
    wait_marker("NEXUS_UI_READY screen=chat", timeout=5)

    before = count("NEXUS_LOCAL_REPLY_COMPLETE")
    type_and_submit("2+2")
    wait_new_marker("NEXUS_LOCAL_REPLY_COMPLETE", before, timeout=30)

    before = count("NEXUS_MESSAGE_DISPATCHED")
    type_and_submit("Reply exactly this token: NEXUS_EMULATOR_REPLY_OK")
    wait_new_marker("NEXUS_MESSAGE_DISPATCHED", before, timeout=20)
    wait_marker("NEXUS_REMOTE_REPLY_COMPLETE", timeout=120, contains="test_token=True")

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

    before = count("NEXUS_NEW_CONVERSATION")
    tap_ratio(0.58, 0.055)
    wait_new_marker("NEXUS_NEW_CONVERSATION", before)
    print("NEXUS_EMULATOR_INTERACTION_SUITE_OK")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print("NEXUS_EMULATOR_INTERACTION_SUITE_FAILED:", exc, file=sys.stderr)
        sys.exit(1)
