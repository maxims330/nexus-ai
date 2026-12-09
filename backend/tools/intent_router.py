"""Fast Polish intent router — resolve everyday tools before free LLMs."""

from __future__ import annotations

import re
from typing import Any

from backend.tools.convert import convert_units, format_convert_reply
from backend.tools.currency import (
    _CURRENCY_ALIASES,
    build_currency_payload,
    format_currency_reply,
)
from backend.tools.holidays import build_holidays_payload, format_holidays_reply
from backend.tools.http_util import ToolHttpError
from backend.tools.weather import build_weather_payload, format_weather_reply

_AMOUNT_RE = re.compile(
    r"(?P<amount>\d+(?:[.,]\d+)?)\s*(?P<label>[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż€$£zł.]{1,16})",
    re.UNICODE,
)
_ILE_TO_RE = re.compile(
    r"(?i)^\s*(?:ile\s+(?:to|wynosi)|przelicz|kurs)\s+"
    r"(?P<amount>\d+(?:[.,]\d+)?)\s*"
    r"(?P<label>[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż€$£zł.]{2,16})"
    r"(?:\s+(?:na|w)\s+pln)?\s*[?]?\s*$",
    re.UNICODE,
)
_KURS_RE = re.compile(
    r"(?i)^\s*(?:jaki\s+jest\s+)?kurs\s+(?:walut(?:y|owy)?\s+)?"
    r"(?P<label>[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż€$£]{2,16})\s*[?]?\s*$",
    re.UNICODE,
)
_WEATHER_RE = re.compile(
    r"(?i)^\s*(?:jaka\s+jest\s+)?(?:"
    r"(?:pogoda|prognoza\s+pogody)(?:\s+(?:w|we|na|dla))?"
    r"|prognoza\s+(?:w|we|dla)"
    r")\s+(?P<city>.+?)\s*[?]?\s*$",
    re.UNICODE,
)
_WEATHER_SHORT_RE = re.compile(r"(?i)^\s*pogoda\s*[?]?\s*$")
_HOLIDAY_RE = re.compile(
    r"(?i)^\s*(?:jakie\s+)?(?:święta|swieta|dni\s+wolne|wolne)"
    r"(?:\s+(?:w|na))?\s*(?P<year>\d{4})?\s*[?]?\s*$",
    re.UNICODE,
)
_NAMEDAY_RE = re.compile(
    r"(?i)^\s*(?:czyje\s+)?(?:imieniny|imieniny\s+dziś|imieniny\s+dzis)\s*[?]?\s*$",
)
_CONVERT_RE = re.compile(
    r"(?i)^\s*(?:przelicz|ile\s+to\s+jest|zamien|zamień)\s+"
    r"(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<frm>[A-Za-z°μµ²³]+)\s+"
    r"(?:na|do|w)\s+"
    r"(?P<to>[A-Za-z°μµ²³]+)\s*[?]?\s*$",
    re.UNICODE,
)
_CONVERT_ARROW_RE = re.compile(
    r"(?i)^\s*(?P<value>\d+(?:[.,]\d+)?)\s*"
    r"(?P<frm>[A-Za-z°μµ²³]+)\s*(?:->|→|=)\s*(?P<to>[A-Za-z°μµ²³]+)\s*[?]?\s*$",
    re.UNICODE,
)


# ISO codes published in NBP table A (plus PLN). A bare 3-letter word such as
# "lat" or "kot" must not be treated as a currency, so non-alias codes are only
# accepted when the user typed them in upper case ("kurs THB").
_NBP_CODES = frozenset(
    "PLN THB USD AUD HKD CAD NZD SGD EUR HUF CHF GBP UAH JPY CZK DKK ISK NOK SEK "
    "RON BGN TRY ILS CLP PHP MXN ZAR BRL MYR IDR INR KRW CNY XDR".split()
)

# Words that show the "city" capture is really a longer question, not a place.
_WEATHER_STOPWORDS = frozenset(
    "i oraz a albo czy co jak jaka jaki jakie kiedy dlaczego ile gdzie że ze "
    "rok roku lata lat miesiąc miesiac tydzień tydzien weekend gospodarki "
    "gospodarka kraju polityki rynku".split()
)


def _known_currency(label: str) -> bool:
    raw = (label or "").strip()
    if raw.casefold().replace(".", "") in _CURRENCY_ALIASES:
        return True
    return raw.isupper() and raw in _NBP_CODES


def _plausible_city(city: str) -> bool:
    if not city or len(city) > 40 or any(ch.isdigit() for ch in city):
        return False
    words = city.replace(",", " ").split()
    if not words or len(words) > 3:
        return False
    return not any(word.casefold() in _WEATHER_STOPWORDS for word in words)


def _parse_amount(raw: str) -> float:
    return float(raw.replace(",", "."))


def _tool_result(kind: str, answer: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "answer": answer,
        "models_used": ["local:tools"],
        "model_answers": [{"model": "local:tools", "answer": answer[:48000]}],
        "errors": [],
        "mode": "local_tools",
        "note": "Polish intent router · 0 free-model quota",
        "tool": kind,
    }
    if data is not None:
        payload["tool_data"] = data
    return payload


def _weather(city: str) -> dict[str, Any]:
    try:
        data = build_weather_payload(city)
        return _tool_result("weather", format_weather_reply(data), data)
    except ToolHttpError as exc:
        return _tool_result("weather", exc.message)
    except (ValueError, TypeError, KeyError) as exc:
        return _tool_result("weather", str(exc) or "Nie udało się pobrać pogody.")


def _currency(label: str, amount: float) -> dict[str, Any]:
    try:
        data = build_currency_payload(label, amount)
        return _tool_result("currency", format_currency_reply(data), data)
    except ToolHttpError as exc:
        return _tool_result("currency", exc.message)
    except (ValueError, TypeError, KeyError) as exc:
        return _tool_result("currency", str(exc) or "Nie udało się pobrać kursu.")


def _holidays(year: int | None = None) -> dict[str, Any]:
    try:
        data = build_holidays_payload(year)
        return _tool_result("holidays", format_holidays_reply(data), data)
    except (ValueError, TypeError, KeyError) as exc:
        return _tool_result("holidays", str(exc) or "Nie udało się wyliczyć świąt.")


def _convert(value: float, frm: str, to: str) -> dict[str, Any]:
    try:
        data = convert_units(value, frm, to)
        return _tool_result("convert", format_convert_reply(data), data)
    except (ValueError, TypeError, KeyError) as exc:
        return _tool_result("convert", str(exc) or "Nie udało się przeliczyć jednostek.")


def try_tool_answer(message: str) -> dict[str, Any] | None:
    """Return a local tool answer dict or None when the message should hit LLMs."""
    text = (message or "").strip()
    if not text or len(text) > 400:
        return None

    match = _WEATHER_RE.match(text)
    if match:
        city = (match.group("city") or "").strip(" .,!?")
        if (
            city
            and city.casefold() not in {"dziś", "dzis", "dzisiaj", "jutro"}
            and _plausible_city(city)
        ):
            return _weather(city)

    if _WEATHER_SHORT_RE.match(text):
        return _weather("Warszawa")

    match = _ILE_TO_RE.match(text)
    if match and _known_currency(match.group("label")):
        return _currency(match.group("label"), _parse_amount(match.group("amount")))

    match = _KURS_RE.match(text)
    if match and _known_currency(match.group("label")):
        return _currency(match.group("label"), 1.0)

    soft = _AMOUNT_RE.fullmatch(text.rstrip("?"))
    if soft and _known_currency(soft.group("label")):
        return _currency(soft.group("label"), _parse_amount(soft.group("amount")))

    match = _HOLIDAY_RE.match(text)
    if match:
        year_raw = match.group("year")
        year = int(year_raw) if year_raw else None
        return _holidays(year)

    if _NAMEDAY_RE.match(text):
        return _holidays()

    match = _CONVERT_RE.match(text) or _CONVERT_ARROW_RE.match(text)
    if match:
        return _convert(
            _parse_amount(match.group("value")),
            match.group("frm"),
            match.group("to"),
        )

    return None
