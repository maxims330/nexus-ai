"""Open-Meteo weather: geocoding + forecast, Polish labels."""

from __future__ import annotations

from typing import Any

from backend.tools.cache import WEATHER_TTL_SECONDS, weather_cache
from backend.tools.http_util import ToolHttpError, fetch_json

GEOCODE_URL = "https://geocoding-api.open-meteo.com/v1/search"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# WMO weather interpretation codes → Polish short descriptions.
_WMO_PL = {
    0: "bezchmurnie",
    1: "głównie bezchmurnie",
    2: "częściowe zachmurzenie",
    3: "pochmurno",
    45: "mgła",
    48: "osadzająca się szadź",
    51: "lekka mżawka",
    53: "umiarkowana mżawka",
    55: "gęsta mżawka",
    56: "lekka marznąca mżawka",
    57: "gęsta marznąca mżawka",
    61: "lekki deszcz",
    63: "umiarkowany deszcz",
    65: "silny deszcz",
    66: "lekki marznący deszcz",
    67: "silny marznący deszcz",
    71: "lekki śnieg",
    73: "umiarkowany śnieg",
    75: "silny śnieg",
    77: "ziarna śniegu",
    80: "lekkie przelotne opady",
    81: "umiarkowane przelotne opady",
    82: "silne przelotne opady",
    85: "lekkie przelotne opady śniegu",
    86: "silne przelotne opady śniegu",
    95: "burza",
    96: "burza z lekkim gradem",
    99: "burza z silnym gradem",
}

_WEEKDAY_PL = (
    "poniedziałek",
    "wtorek",
    "środa",
    "czwartek",
    "piątek",
    "sobota",
    "niedziela",
)


def weather_code_pl(code: Any) -> str:
    try:
        key = int(code)
    except (TypeError, ValueError):
        return "nieznane warunki"
    return _WMO_PL.get(key, "kod pogody {}".format(key))


def _weekday_pl(iso_date: str) -> str:
    try:
        from datetime import date

        day = date.fromisoformat(iso_date[:10])
        return _WEEKDAY_PL[day.weekday()]
    except Exception:
        return ""


# Polish locative / colloquial city forms → nominative for Open-Meteo.
_CITY_ALIASES = {
    "warszawie": "Warszawa",
    "warszawy": "Warszawa",
    "krakowie": "Kraków",
    "krakowa": "Kraków",
    "wrocławiu": "Wrocław",
    "wroclawiu": "Wrocław",
    "wrocławia": "Wrocław",
    "wroclawia": "Wrocław",
    "poznaniu": "Poznań",
    "poznania": "Poznań",
    "gdańsku": "Gdańsk",
    "gdansku": "Gdańsk",
    "gdańska": "Gdańsk",
    "gdanska": "Gdańsk",
    "łodzi": "Łódź",
    "lodzi": "Łódź",
    "szczecinie": "Szczecin",
    "szczecina": "Szczecin",
    "lublinie": "Lublin",
    "bydgoszczy": "Bydgoszcz",
    "bialymstoku": "Białystok",
    "białymstoku": "Białystok",
    "katowicach": "Katowice",
    "katowic": "Katowice",
    "gdyni": "Gdynia",
    "sopocie": "Sopot",
    "rzeszowie": "Rzeszów",
    "rzeszowa": "Rzeszów",
    "toruniu": "Toruń",
    "torunia": "Toruń",
    "kielcach": "Kielce",
    "olsztynie": "Olsztyn",
    "opola": "Opole",
    "opolu": "Opole",
}


def normalize_city_query(city: str) -> str:
    """Map Polish locative/colloquial city forms to a geocoder-friendly name."""
    raw = (city or "").strip(" .,!?")
    if not raw:
        return ""
    key = raw.casefold()
    if key in _CITY_ALIASES:
        return _CITY_ALIASES[key]
    return raw


def geocode_city(city: str) -> dict[str, Any]:
    city = normalize_city_query(city)
    if not city:
        raise ToolHttpError("Podaj nazwę miasta, np. Warszawa.")
    cache_key = "geo:{}".format(city.casefold())
    cached = weather_cache.get(cache_key)
    if cached is not None:
        return cached
    payload = fetch_json(
        GEOCODE_URL,
        params={
            "name": city,
            "count": 5,
            "language": "pl",
            "format": "json",
            "countryCode": "PL",
        },
    )
    results = payload.get("results") if isinstance(payload, dict) else None
    if not results:
        # Retry without country filter for foreign cities.
        payload = fetch_json(
            GEOCODE_URL,
            params={
                "name": city,
                "count": 1,
                "language": "pl",
                "format": "json",
            },
        )
        results = payload.get("results") if isinstance(payload, dict) else None
    if not results:
        raise ToolHttpError(
            "Nie znaleziono miasta „{}”. Spróbuj innej nazwy.".format(city)
        )
    place = results[0]
    resolved = {
        "name": place.get("name") or city,
        "country": place.get("country") or "",
        "admin1": place.get("admin1") or "",
        "latitude": place.get("latitude"),
        "longitude": place.get("longitude"),
        "timezone": place.get("timezone") or "Europe/Warsaw",
    }
    if resolved["latitude"] is None or resolved["longitude"] is None:
        raise ToolHttpError("Geokodowanie nie zwróciło współrzędnych.")
    weather_cache.set(cache_key, resolved, WEATHER_TTL_SECONDS)
    return resolved


def fetch_forecast(latitude: float, longitude: float, timezone: str) -> dict[str, Any]:
    cache_key = "fc:{:.4f}:{:.4f}:{}".format(latitude, longitude, timezone)
    cached = weather_cache.get(cache_key)
    if cached is not None:
        return cached
    payload = fetch_json(
        FORECAST_URL,
        params={
            "latitude": latitude,
            "longitude": longitude,
            "timezone": timezone or "Europe/Warsaw",
            "forecast_days": 4,
            "current": ",".join(
                [
                    "temperature_2m",
                    "apparent_temperature",
                    "relative_humidity_2m",
                    "weather_code",
                    "wind_speed_10m",
                ]
            ),
            "daily": ",".join(
                [
                    "weather_code",
                    "temperature_2m_max",
                    "temperature_2m_min",
                    "precipitation_probability_max",
                ]
            ),
        },
    )
    if not isinstance(payload, dict):
        raise ToolHttpError("Nieoczekiwany format prognozy.")
    weather_cache.set(cache_key, payload, WEATHER_TTL_SECONDS)
    return payload


def build_weather_payload(city: str) -> dict[str, Any]:
    place = geocode_city(city)
    forecast = fetch_forecast(
        float(place["latitude"]),
        float(place["longitude"]),
        str(place.get("timezone") or "Europe/Warsaw"),
    )
    current = forecast.get("current") or {}
    daily = forecast.get("daily") or {}
    days = []
    dates = daily.get("time") or []
    for index, day in enumerate(dates[:4]):
        if index == 0:
            continue  # current day covered separately; keep next 3
        days.append(
            {
                "date": day,
                "weekday": _weekday_pl(str(day)),
                "weather_code": (daily.get("weather_code") or [None])[index]
                if index < len(daily.get("weather_code") or [])
                else None,
                "description": weather_code_pl(
                    (daily.get("weather_code") or [None])[index]
                    if index < len(daily.get("weather_code") or [])
                    else None
                ),
                "temp_max_c": (daily.get("temperature_2m_max") or [None])[index]
                if index < len(daily.get("temperature_2m_max") or [])
                else None,
                "temp_min_c": (daily.get("temperature_2m_min") or [None])[index]
                if index < len(daily.get("temperature_2m_min") or [])
                else None,
                "precip_probability_max": (
                    (daily.get("precipitation_probability_max") or [None])[index]
                    if index < len(daily.get("precipitation_probability_max") or [])
                    else None
                ),
            }
        )
        if len(days) >= 3:
            break

    # Also include today as first of the 3-day outlook if we have fewer than 3.
    if len(days) < 3 and dates:
        today_index = 0
        today = {
            "date": dates[today_index],
            "weekday": _weekday_pl(str(dates[today_index])),
            "weather_code": (daily.get("weather_code") or [None])[today_index]
            if today_index < len(daily.get("weather_code") or [])
            else None,
            "description": weather_code_pl(
                (daily.get("weather_code") or [None])[today_index]
                if today_index < len(daily.get("weather_code") or [])
                else None
            ),
            "temp_max_c": (daily.get("temperature_2m_max") or [None])[today_index]
            if today_index < len(daily.get("temperature_2m_max") or [])
            else None,
            "temp_min_c": (daily.get("temperature_2m_min") or [None])[today_index]
            if today_index < len(daily.get("temperature_2m_min") or [])
            else None,
            "precip_probability_max": (
                (daily.get("precipitation_probability_max") or [None])[today_index]
                if today_index < len(daily.get("precipitation_probability_max") or [])
                else None
            ),
        }
        days = [today] + days
        days = days[:3]

    return {
        "ok": True,
        "city": place["name"],
        "country": place.get("country") or "",
        "admin1": place.get("admin1") or "",
        "latitude": place["latitude"],
        "longitude": place["longitude"],
        "timezone": place.get("timezone") or "Europe/Warsaw",
        "current": {
            "temperature_c": current.get("temperature_2m"),
            "feels_like_c": current.get("apparent_temperature"),
            "humidity_pct": current.get("relative_humidity_2m"),
            "wind_kmh": current.get("wind_speed_10m"),
            "weather_code": current.get("weather_code"),
            "description": weather_code_pl(current.get("weather_code")),
            "observed_at": current.get("time"),
        },
        "forecast_days": days,
        "source": "open-meteo",
    }


def format_weather_reply(payload: dict[str, Any]) -> str:
    current = payload.get("current") or {}
    where = payload.get("city") or "?"
    if payload.get("admin1"):
        where = "{} ({})".format(where, payload["admin1"])
    lines = [
        "Pogoda — {}:".format(where),
        "Teraz: {temp}°C (odczuwalna {feels}°C), {desc}, wilgotność {hum}%, wiatr {wind} km/h.".format(
            temp=_fmt_num(current.get("temperature_c")),
            feels=_fmt_num(current.get("feels_like_c")),
            desc=current.get("description") or "?",
            hum=_fmt_num(current.get("humidity_pct"), digits=0),
            wind=_fmt_num(current.get("wind_kmh")),
        ),
        "Prognoza na 3 dni:",
    ]
    for day in payload.get("forecast_days") or []:
        label = "{} {}".format(day.get("weekday") or "", day.get("date") or "").strip()
        lines.append(
            "• {}: {} / {}°C, {} (opady max {}%).".format(
                label,
                _fmt_num(day.get("temp_min_c")),
                _fmt_num(day.get("temp_max_c")),
                day.get("description") or "?",
                _fmt_num(day.get("precip_probability_max"), digits=0),
            )
        )
    lines.append("Źródło: Open-Meteo (bez klucza).")
    return "\n".join(lines)


def _fmt_num(value: Any, digits: int = 1) -> str:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return "?"
    if digits == 0:
        return str(int(round(number)))
    text = "{:.{}f}".format(number, digits).rstrip("0").rstrip(".")
    return text or "0"
