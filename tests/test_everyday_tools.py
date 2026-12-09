"""Everyday free tools: weather/currency/holidays/convert + intent router."""

from __future__ import annotations

import json
import os
import unittest
from datetime import date
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app, get_nexus_core
from backend.security import _RATE_EVENTS
from backend.tools.cache import currency_cache, weather_cache
from backend.tools.convert import convert_units
from backend.tools.currency import normalize_currency_code
from backend.tools.holidays import easter_sunday, polish_holidays
from backend.tools.intent_router import try_tool_answer


class EverydayToolsUnitTests(unittest.TestCase):
    def setUp(self):
        weather_cache.clear()
        currency_cache.clear()

    def test_easter_and_polish_holidays_2026(self):
        self.assertEqual(easter_sunday(2026), date(2026, 4, 5))
        names = {item["name"] for item in polish_holidays(2026)}
        self.assertIn("Wielkanoc", names)
        self.assertIn("Poniedziałek Wielkanocny", names)
        self.assertIn("Boże Ciało", names)
        self.assertIn("Narodowe Święto Niepodległości", names)
        easter = next(item for item in polish_holidays(2026) if item["name"] == "Wielkanoc")
        self.assertEqual(easter["date"], "2026-04-05")
        corpus = next(item for item in polish_holidays(2026) if item["name"] == "Boże Ciało")
        self.assertEqual(corpus["date"], "2026-06-04")

    def test_christmas_eve_is_a_public_holiday_from_2025(self):
        names_2024 = {item["name"] for item in polish_holidays(2024)}
        self.assertNotIn("Wigilia Bożego Narodzenia", names_2024)
        for year in (2025, 2026):
            with self.subTest(year=year):
                wigilia = next(
                    item for item in polish_holidays(year)
                    if item["name"] == "Wigilia Bożego Narodzenia"
                )
                self.assertEqual(wigilia["date"], "{}-12-24".format(year))

    def test_pln_amount_is_reported_without_forcing_one_unit(self):
        result = try_tool_answer("ile to 100 zł")
        self.assertIsNotNone(result)
        self.assertEqual(result["tool"], "currency")
        self.assertIn("100 PLN = 100 PLN", result["answer"])

    def test_cubic_metre_superscript_alias_converts_to_litres(self):
        result = convert_units(2, "m³", "l")
        self.assertEqual(result["result"], 2000.0)
        self.assertEqual(result["category"], "volume")

    def test_ascii_cubic_metre_intent_converts_to_litres(self):
        result = try_tool_answer("przelicz 2 m3 na l")
        self.assertIsNotNone(result)
        self.assertEqual(result["tool"], "convert")
        self.assertIn("2000", result["answer"])

    def test_polish_diacritic_unit_names_convert(self):
        result = try_tool_answer("przelicz 5 metrów na stopy")
        self.assertIsNotNone(result)
        self.assertEqual(result["tool"], "convert")
        self.assertIn("stopy", result["answer"])

    def test_unit_convert_length_and_temperature(self):
        km = convert_units(1000, "m", "km")
        self.assertEqual(km["result"], 1.0)
        fahr = convert_units(0, "c", "f")
        self.assertAlmostEqual(fahr["result"], 32.0, places=5)
        with self.assertRaises(ValueError):
            convert_units(1, "m", "kg")

    def test_currency_aliases(self):
        self.assertEqual(normalize_currency_code("euro"), "EUR")
        self.assertEqual(normalize_currency_code("zł"), "PLN")
        self.assertEqual(normalize_currency_code("usd"), "USD")
        self.assertEqual(normalize_currency_code("dolara"), "USD")
        self.assertEqual(normalize_currency_code("funta"), "GBP")


    def test_polish_locative_city_aliases(self):
        from backend.tools.weather import normalize_city_query
        self.assertEqual(normalize_city_query("Warszawie"), "Warszawa")
        self.assertEqual(normalize_city_query("Wrocławiu"), "Wrocław")
        self.assertEqual(normalize_city_query("Gdańsku"), "Gdańsk")

    def test_nameday_intent_is_short_not_holiday_dump(self):
        result = try_tool_answer("imieniny")
        self.assertIsNotNone(result)
        self.assertEqual(result["tool"], "namedays")
        self.assertIn("Imieniny dziś", result["answer"])
        self.assertNotIn("Polskie dni wolne od pracy", result["answer"])

    def test_area_convert_and_frank_korona_aliases(self):
        area = convert_units(1, "m²", "cm2")
        self.assertEqual(area["result"], 10000.0)
        self.assertEqual(area["category"], "area")
        self.assertEqual(normalize_currency_code("franków"), "CHF")
        self.assertEqual(normalize_currency_code("koron"), "CZK")

    def test_kurs_dolara_genitive_alias(self):
        with patch("backend.tools.currency.fetch_rate") as fetch_rate:
            fetch_rate.return_value = {
                "code": "USD",
                "currency": "dolar amerykański",
                "mid": 4.0,
                "effective_date": "2026-12-09",
                "table": "A",
            }
            result = try_tool_answer("kurs dolara")
        self.assertIsNotNone(result)
        self.assertEqual(result["tool"], "currency")
        self.assertIn("USD", result["answer"])
        self.assertNotIn("Nieznana waluta", result["answer"])

    def test_intent_router_convert_and_holidays_offline(self):
        convert = try_tool_answer("przelicz 10 km na mile")
        self.assertIsNotNone(convert)
        self.assertEqual(convert["mode"], "local_tools")
        self.assertEqual(convert["tool"], "convert")
        self.assertIn("mile", convert["answer"])

        holidays = try_tool_answer("święta 2026")
        self.assertIsNotNone(holidays)
        self.assertIn("Wielkanoc", holidays["answer"])
        self.assertIn("2026-04-05", holidays["answer"])

        self.assertIsNone(try_tool_answer("Opowiedz mi żart o kotach"))


class EverydayToolsApiTests(unittest.TestCase):
    def setUp(self):
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        weather_cache.clear()
        currency_cache.clear()
        self._env = patch.dict(
            os.environ,
            {"NEXUS_API_KEY": "", "NEXUS_RATE_LIMIT_PER_MINUTE": "30", "NEXUS_TRUST_PROXY": ""},
            clear=False,
        )
        self._env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self._env.stop()
        get_nexus_core.cache_clear()
        _RATE_EVENTS.clear()
        weather_cache.clear()
        currency_cache.clear()

    def test_capabilities_advertise_tools(self):
        payload = self.client.get("/capabilities").json()
        self.assertTrue(payload.get("everyday_tools"))
        self.assertTrue(payload.get("intent_router"))
        # Ghost Hand reports honest availability (off unless NEXUS_GHOST_WORKSPACE is set).
        self.assertIn("ghost_hand", payload)
        self.assertIn("ghost_hand_note", payload)
        tools = payload.get("tools") or {}
        for key in ("weather", "currency", "holidays", "convert"):
            self.assertIn(key, tools)
            self.assertTrue(str(tools[key].get("path", "")).startswith("/tools/"))

    def test_convert_endpoint(self):
        response = self.client.get(
            "/tools/convert",
            params={"value": 2, "from": "km", "to": "m"},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertTrue(payload.get("ok"))
        self.assertEqual(payload.get("result"), 2000.0)

    def test_holidays_endpoint(self):
        response = self.client.get("/tools/holidays", params={"year": 2026})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["year"], 2026)
        self.assertGreaterEqual(len(payload["holidays"]), 12)

    @patch("backend.tools.weather.fetch_json")
    def test_weather_endpoint_mocked(self, fetch_json):
        def _side_effect(url, params=None, **_kwargs):
            if "geocoding" in url:
                return {
                    "results": [
                        {
                            "name": "Warszawa",
                            "country": "Polska",
                            "admin1": "Mazowieckie",
                            "latitude": 52.23,
                            "longitude": 21.01,
                            "timezone": "Europe/Warsaw",
                        }
                    ]
                }
            return {
                "current": {
                    "time": "2026-12-08T12:00",
                    "temperature_2m": 1.5,
                    "apparent_temperature": -1.0,
                    "relative_humidity_2m": 80,
                    "weather_code": 3,
                    "wind_speed_10m": 12.0,
                },
                "daily": {
                    "time": ["2026-12-08", "2026-12-09", "2026-12-10", "2026-12-11"],
                    "weather_code": [3, 61, 71, 0],
                    "temperature_2m_max": [2, 3, 0, 4],
                    "temperature_2m_min": [-1, 0, -3, -1],
                    "precipitation_probability_max": [10, 60, 80, 5],
                },
            }

        fetch_json.side_effect = _side_effect
        response = self.client.get("/tools/weather", params={"city": "Warszawa"})
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["city"], "Warszawa")
        self.assertEqual(payload["current"]["description"], "pochmurno")
        self.assertEqual(len(payload["forecast_days"]), 3)

        chat = self.client.post("/chat", json={"message": "pogoda w Warszawie"})
        self.assertEqual(chat.status_code, 200)
        body = chat.json()
        self.assertEqual(body.get("mode"), "local_tools")
        self.assertIn("Pogoda", body.get("reply", ""))
        self.assertIn("local:tools", body.get("models_used", []))

    @patch("backend.tools.currency.fetch_json")
    def test_currency_endpoint_mocked(self, fetch_json):
        fetch_json.return_value = {
            "table": "A",
            "currency": "euro",
            "code": "EUR",
            "rates": [{"no": "1/A/NBP/2026", "effectiveDate": "2026-12-05", "mid": 4.25}],
        }
        response = self.client.get(
            "/tools/currency",
            params={"code": "EUR", "amount": 100},
        )
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["code"], "EUR")
        self.assertAlmostEqual(payload["pln"], 425.0, places=4)

        chat = self.client.post("/chat", json={"message": "ile to 100 euro"})
        self.assertEqual(chat.status_code, 200)
        body = chat.json()
        self.assertEqual(body.get("mode"), "local_tools")
        self.assertIn("PLN", body.get("reply", ""))


    def test_all_tool_endpoints_enforce_api_key_when_configured(self):
        cases = (
            ("/tools/weather", {"city": "Gdańsk"}),
            ("/tools/currency", {"code": "PLN", "amount": 2}),
            ("/tools/holidays", {"year": 2026}),
            ("/tools/convert", {"value": 1, "from": "km", "to": "m"}),
        )
        with patch("backend.app.build_weather_payload", return_value={"ok": True}):
            with patch.dict(os.environ, {"NEXUS_API_KEY": "tools-test-secret"}, clear=False):
                for path, params in cases:
                    with self.subTest(path=path):
                        denied = self.client.get(path, params=params)
                        self.assertEqual(denied.status_code, 401)
                        allowed = self.client.get(
                            path,
                            params=params,
                            headers={"X-Nexus-Api-Key": "tools-test-secret"},
                        )
                        self.assertEqual(allowed.status_code, 200)

    def test_health_reports_skipped_provider_without_secrets(self):
        models = [
            {
                "name": "groq-valid",
                "base_url": "https://api.groq.com/openai/v1",
                "api_key_env": "GROQ_API_KEY",
                "model": "openai/gpt-oss-20b",
                "free_tier_only": True,
            },
            {
                "name": "broken-provider",
                "base_url": "http://example.invalid/v1",
                "api_key_env": "BROKEN_PROVIDER_KEY",
                "model": "not-allowed",
                "free_tier_only": True,
            },
        ]
        secret_marker = "HEALTH_MUST_NOT_LEAK_THIS"
        with patch.dict(
            os.environ,
            {
                "NEXUS_FREE_MODELS": json.dumps(models),
                "GROQ_API_KEY": "working-test-key",
                "BROKEN_PROVIDER_KEY": secret_marker,
            },
            clear=False,
        ):
            get_nexus_core.cache_clear()
            response = self.client.get("/health")
            get_nexus_core.cache_clear()

        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(payload["provider_config_warnings_count"], 1)
        self.assertEqual(payload["provider_config_warnings"][0]["provider"], "broken-provider")
        serialized = response.text
        self.assertNotIn(secret_marker, serialized)
        self.assertNotIn("working-test-key", serialized)


if __name__ == "__main__":
    unittest.main()
