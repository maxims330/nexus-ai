"""Local unit conversion (no network)."""

from __future__ import annotations

from typing import Any

# Canonical unit → factor to base SI (or special for temperature).
_LENGTH = {
    "m": 1.0,
    "metr": 1.0,
    "metry": 1.0,
    "metrów": 1.0,
    "metrow": 1.0,
    "km": 1000.0,
    "kilometr": 1000.0,
    "kilometry": 1000.0,
    "cm": 0.01,
    "centymetr": 0.01,
    "mm": 0.001,
    "milimetr": 0.001,
    "mi": 1609.344,
    "mila": 1609.344,
    "mile": 1609.344,
    "ft": 0.3048,
    "stopa": 0.3048,
    "stopy": 0.3048,
    "in": 0.0254,
    "cal": 0.0254,
    "cale": 0.0254,
    "yd": 0.9144,
    "jard": 0.9144,
}

_MASS = {
    "kg": 1.0,
    "kilogram": 1.0,
    "kilogramy": 1.0,
    "g": 0.001,
    "gram": 0.001,
    "gramy": 0.001,
    "mg": 0.000001,
    "t": 1000.0,
    "tona": 1000.0,
    "lb": 0.45359237,
    "funt": 0.45359237,
    "funty": 0.45359237,
    "oz": 0.028349523125,
    "uncja": 0.028349523125,
}

_VOLUME = {
    "l": 1.0,
    "litr": 1.0,
    "litry": 1.0,
    "ml": 0.001,
    "mililitr": 0.001,
    "m3": 1000.0,
    "m³": 1000.0,
    "gal": 3.785411784,
    "galon": 3.785411784,
    "pt": 0.473176473,
    "pinta": 0.473176473,
}

# Base unit: square metres.
_AREA = {
    "m2": 1.0,
    "m²": 1.0,
    "metr2": 1.0,
    "metrów2": 1.0,
    "cm2": 0.0001,
    "cm²": 0.0001,
    "mm2": 0.000001,
    "mm²": 0.000001,
    "km2": 1_000_000.0,
    "km²": 1_000_000.0,
    "ha": 10_000.0,
    "hektar": 10_000.0,
    "hektary": 10_000.0,
    "a": 100.0,
    "ar": 100.0,
    "ary": 100.0,
}

_TEMP = {
    "c": "c",
    "celsius": "c",
    "°c": "c",
    "f": "f",
    "fahrenheit": "f",
    "°f": "f",
    "k": "k",
    "kelvin": "k",
}


def _norm_unit(raw: str) -> str:
    return (raw or "").strip().casefold().replace("°", "").replace(" ", "")


def _temp_to_c(value: float, unit: str) -> float:
    if unit == "c":
        return value
    if unit == "f":
        return (value - 32.0) * 5.0 / 9.0
    if unit == "k":
        return value - 273.15
    raise ValueError("Nieobsługiwana jednostka temperatury.")


def _c_to_temp(value_c: float, unit: str) -> float:
    if unit == "c":
        return value_c
    if unit == "f":
        return value_c * 9.0 / 5.0 + 32.0
    if unit == "k":
        return value_c + 273.15
    raise ValueError("Nieobsługiwana jednostka temperatury.")


def convert_units(value: float, from_unit: str, to_unit: str) -> dict[str, Any]:
    src = _norm_unit(from_unit)
    dst = _norm_unit(to_unit)
    if not src or not dst:
        raise ValueError("Podaj jednostki źródłową i docelową.")

    if src in _TEMP or dst in _TEMP:
        if src not in _TEMP or dst not in _TEMP:
            raise ValueError("Temperatury można przeliczać tylko między °C, °F i K.")
        celsius = _temp_to_c(float(value), _TEMP[src])
        result = _c_to_temp(celsius, _TEMP[dst])
        return {
            "ok": True,
            "value": float(value),
            "from": from_unit,
            "to": to_unit,
            "result": round(result, 6),
            "category": "temperature",
            "source": "local",
        }

    for category, table in (
        ("length", _LENGTH),
        ("mass", _MASS),
        ("volume", _VOLUME),
        ("area", _AREA),
    ):
        if src in table and dst in table:
            base = float(value) * table[src]
            result = base / table[dst]
            return {
                "ok": True,
                "value": float(value),
                "from": from_unit,
                "to": to_unit,
                "result": round(result, 8),
                "category": category,
                "source": "local",
            }

    raise ValueError(
        "Nie umiem przeliczyć „{}” → „{}”. "
        "Obsługuję długość, masę, objętość, powierzchnię i temperaturę.".format(
            from_unit, to_unit
        )
    )


def format_convert_reply(payload: dict[str, Any]) -> str:
    return "{value:g} {frm} = {result:g} {to}".format(
        value=float(payload["value"]),
        frm=payload.get("from"),
        result=float(payload["result"]),
        to=payload.get("to"),
    )
