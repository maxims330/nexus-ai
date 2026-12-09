"""Permission-light Android AlarmClock intents with desktop fallback."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

_TIME_RE = re.compile(
    r"(?i)\b(?:o\s+)?(?P<h>\d{1,2})(?:[:.](?P<m>\d{2}))?\b"
)
_TIMER_RE = re.compile(
    r"(?i)\b(?P<n>\d{1,3})\s*(?:min(?:ut(?:y|ę|e)?)?|m)\b"
)
_TIMER_HOURS_RE = re.compile(
    r"(?i)\b(?P<n>\d{1,2})\s*(?:godz(?:in(?:y|ę|e)?)?|h)\b"
)
# Relative delay: "za 10 minut" / "za 2 godziny" — must not be parsed as clock hour.
_RELATIVE_DELAY_RE = re.compile(
    r"(?i)\bza\s+(?P<n>\d{1,3})\s*(?P<unit>min(?:ut(?:y|ę|e)?)?|m|godz(?:in(?:y|ę|e)?)?|h)\b"
)
_RELATIVE_ONE_RE = re.compile(
    r"(?i)\bza\s+(?P<unit>minut[eęa]?|godzin[eęa]?)\b"
)

_ALARM_DATE_RE = re.compile(
    r"(?i)\b(?:jutro|dzisiaj|dziś|dzis|pojutrze|today|tomorrow|"
    r"poniedział(?:ek|ku)|poniedzial(?:ek|ku)|wtorek|środ(?:a|ę|e)|srod(?:a|e)|"
    r"czwart(?:ek|ku)|piątk(?:ek|u)|piatk(?:ek|u)|sobot(?:a|ę|e)|niedziel(?:a|ę|e)|"
    r"za\s+(?:\d+|jeden|jedna|dwa|dwie|trzy|cztery)\s+dni|"
    r"za\s+tydzień|za\s+tydzien|w\s+przyszłym\s+tygodniu|"
    r"w\s+przyszlym\s+tygodniu)\b|"
    r"\b\d{1,2}[./-]\d{1,2}(?:[./-]\d{2,4})?\b"
)


@dataclass
class IntentResult:
    ok: bool
    message: str
    kind: str = ""
    platform: str = "desktop"


def _is_android() -> bool:
    try:
        from jnius import autoclass  # noqa: F401

        return True
    except Exception:
        return False


_ALARM_COMMAND_RE = re.compile(
    r"(?i)^\s*(?:"
    r"przypomnij(?:\s+mi)?\b|"
    r"ustaw\s+alarm\b|"
    r"budzik\b|"
    r"przypomnienie\b|"
    r"alarm\b"
    r")"
)


def _is_remind_verb(text: str) -> bool:
    """True for command-shaped reminders — not narrative mentions of 'alarm'."""
    raw = (text or "").strip()
    if not raw:
        return False
    return bool(_ALARM_COMMAND_RE.match(raw))


def _relative_delay_seconds(text: str) -> Optional[int]:
    """Parse „za N minut/godzin” / „za godzinę” into seconds, else None."""
    raw = (text or "").strip()
    if not raw:
        return None
    match = _RELATIVE_DELAY_RE.search(raw)
    if match:
        count = int(match.group("n"))
        unit = match.group("unit").casefold()
        if unit.startswith("godz") or unit == "h":
            return count * 3600
        return count * 60
    match = _RELATIVE_ONE_RE.search(raw)
    if match:
        unit = match.group("unit").casefold()
        if unit.startswith("godzin"):
            return 3600
        return 60
    return None


def has_unsupported_alarm_date(text: str) -> bool:
    """True when a time-only Android alarm request also specifies a calendar date/day."""
    raw = (text or "").strip()
    if not raw:
        return False
    if not _is_remind_verb(raw):
        return False
    return bool(_ALARM_DATE_RE.search(raw))


def parse_alarm_message(text: str) -> Optional[tuple[int, int, str]]:
    """Return (hour, minute, label) or None; date/relative delays are not clock alarms."""
    raw = (text or "").strip()
    if not raw:
        return None
    if not _is_remind_verb(raw):
        return None
    if has_unsupported_alarm_date(raw):
        return None
    # „za 10 minut” must become a timer, not an alarm at 10:00.
    if _relative_delay_seconds(raw) is not None:
        return None
    match = _TIME_RE.search(raw)
    if not match:
        return None
    hour = int(match.group("h"))
    minute = int(match.group("m") or 0)
    if hour > 23 or minute > 59:
        return None
    label = raw
    for pattern in (
        r"(?i)^\s*przypomnij\s+mi\s+",
        r"(?i)^\s*ustaw\s+alarm\s+",
        r"(?i)^\s*budzik\s+",
        r"(?i)\bo\s+\d{1,2}(?:[:.]\d{2})?\s*",
    ):
        label = re.sub(pattern, "", label).strip(" ,.-")
    return hour, minute, label or "NEXUS"


def parse_timer_message(text: str) -> Optional[tuple[int, str]]:
    """Return (seconds, label) or None.

    Accepts explicit minutnik/timer phrasing and remind/alarm phrases with a
    relative delay („przypomnij mi za 10 minut”, „alarm za 2 godziny”).
    """
    raw = (text or "").strip()
    if not raw:
        return None
    lower = raw.casefold()
    explicit_timer = any(token in lower for token in ("minutnik", "timer", "odlicz", "stoper"))
    if not explicit_timer and not re.search(r"(?i)^\s*(?:ustaw\s+)?(?:minutnik|timer)\b", raw):
        if not _is_remind_verb(raw):
            return None
        seconds = _relative_delay_seconds(raw)
        if seconds is None or seconds <= 0:
            return None
        label = raw
        for pattern in (
            r"(?i)^\s*przypomnij\s+mi\s+",
            r"(?i)^\s*przypomnij\s+",
            r"(?i)^\s*ustaw\s+alarm\s+",
            r"(?i)^\s*alarm\s+",
            r"(?i)^\s*budzik\s+",
            r"(?i)^\s*przypomnienie\s+",
            r"(?i)\bza\s+\d{1,3}\s*(?:min(?:ut(?:y|ę|e)?)?|m|godz(?:in(?:y|ę|e)?)?|h)\b",
            r"(?i)\bza\s+(?:minut[eęa]?|godzin[eęa]?)\b",
        ):
            label = re.sub(pattern, "", label).strip(" ,.-")
        return seconds, label or "NEXUS"

    minutes = 0
    hours = 0
    m = _TIMER_RE.search(raw)
    if m:
        minutes = int(m.group("n"))
    h = _TIMER_HOURS_RE.search(raw)
    if h:
        hours = int(h.group("n"))
    seconds = hours * 3600 + minutes * 60
    if seconds <= 0:
        return None
    label = re.sub(r"(?i)^\s*(?:ustaw\s+)?(?:minutnik|timer)\s*", "", raw).strip(" ,.-")
    label = re.sub(r"(?i)\b\d{1,3}\s*(?:min(?:ut(?:y|ę|e)?)?|m|godz(?:in(?:y|ę|e)?)?|h)\b", "", label)
    label = label.strip(" ,.-") or "NEXUS"
    return seconds, label


def set_alarm(hour: int, minute: int, message: str = "NEXUS") -> IntentResult:
    if not _is_android():
        return IntentResult(
            ok=True,
            kind="alarm",
            platform="desktop",
            message=(
                "Desktop: nie uruchamiam AlarmClock. "
                "Na Androidzie ustawiłbym alarm na {:02d}:{:02d} („{}”)."
            ).format(hour, minute, message),
        )
    try:
        from jnius import autoclass

        Intent = autoclass("android.content.Intent")
        AlarmClock = autoclass("android.provider.AlarmClock")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        intent = Intent(AlarmClock.ACTION_SET_ALARM)
        intent.putExtra(AlarmClock.EXTRA_HOUR, int(hour))
        intent.putExtra(AlarmClock.EXTRA_MINUTES, int(minute))
        intent.putExtra(AlarmClock.EXTRA_MESSAGE, str(message)[:80])
        intent.putExtra(AlarmClock.EXTRA_SKIP_UI, False)
        activity = PythonActivity.mActivity
        activity.startActivity(intent)
        return IntentResult(
            ok=True,
            kind="alarm",
            platform="android",
            message="Otwieram systemowy alarm na {:02d}:{:02d} — „{}”.".format(
                hour, minute, message
            ),
        )
    except Exception as exc:
        return IntentResult(
            ok=False,
            kind="alarm",
            platform="android",
            message="Nie udało się otworzyć AlarmClock: {}.".format(type(exc).__name__),
        )


def set_timer(seconds: int, message: str = "NEXUS") -> IntentResult:
    if seconds <= 0:
        return IntentResult(ok=False, kind="timer", message="Podaj czas minutnika > 0.")
    if not _is_android():
        if seconds < 60:
            duration = "{} s".format(seconds)
        elif seconds % 60 == 0:
            duration = "{} min".format(seconds // 60)
        else:
            duration = "{} min {} s".format(seconds // 60, seconds % 60)
        return IntentResult(
            ok=True,
            kind="timer",
            platform="desktop",
            message=(
                "Desktop: nie uruchamiam minutnika systemowego. "
                "Na Androidzie ustawiłbym {} („{}”)."
            ).format(duration, message),
        )
    try:
        from jnius import autoclass

        Intent = autoclass("android.content.Intent")
        AlarmClock = autoclass("android.provider.AlarmClock")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        intent = Intent(AlarmClock.ACTION_SET_TIMER)
        intent.putExtra(AlarmClock.EXTRA_LENGTH, int(seconds))
        intent.putExtra(AlarmClock.EXTRA_MESSAGE, str(message)[:80])
        intent.putExtra(AlarmClock.EXTRA_SKIP_UI, False)
        activity = PythonActivity.mActivity
        activity.startActivity(intent)
        return IntentResult(
            ok=True,
            kind="timer",
            platform="android",
            message="Otwieram systemowy minutnik na {} s — „{}”.".format(seconds, message),
        )
    except Exception as exc:
        return IntentResult(
            ok=False,
            kind="timer",
            platform="android",
            message="Nie udało się otworzyć minutnika: {}.".format(type(exc).__name__),
        )


def share_text(text: str, title: str = "NEXUS") -> IntentResult:
    body = (text or "").strip()
    if not body:
        return IntentResult(ok=False, kind="share", message="Brak tekstu do udostępnienia.")
    if not _is_android():
        return IntentResult(
            ok=True,
            kind="share",
            platform="desktop",
            message="Desktop: skopiuj odpowiedź ręcznie (brak Android Share).",
        )
    try:
        from jnius import autoclass

        Intent = autoclass("android.content.Intent")
        String = autoclass("java.lang.String")
        PythonActivity = autoclass("org.kivy.android.PythonActivity")
        intent = Intent(Intent.ACTION_SEND)
        intent.setType("text/plain")
        intent.putExtra(Intent.EXTRA_SUBJECT, String(str(title)[:80]))
        intent.putExtra(Intent.EXTRA_TEXT, String(body[:20000]))
        chooser = Intent.createChooser(intent, String("Udostępnij odpowiedź"))
        PythonActivity.mActivity.startActivity(chooser)
        return IntentResult(
            ok=True,
            kind="share",
            platform="android",
            message="Otwieram udostępnianie Androida.",
        )
    except Exception as exc:
        return IntentResult(
            ok=False,
            kind="share",
            platform="android",
            message="Share intent niedostępny: {}.".format(type(exc).__name__),
        )
