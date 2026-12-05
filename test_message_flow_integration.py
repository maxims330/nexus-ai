"""Testy integracyjne: wiadomosc -> router -> provider -> odpowiedz.

Wszystko na mockach _chat_completion. Zero ruchu sieciowego, zero kosztu.
Sprawdzaja cykl zycia rezerwacji, brak podwojnego opoznienia i przeplyw fallbacku.
"""
import asyncio
import time
import unittest

from nexus_core.engine import NexusCore, NexusCoreError, ProviderConfig
from nexus_core.smart_router import MAX_COOLDOWN_SECONDS, SmartRouter

A = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def prov(name, model, host="openrouter.ai", vision=False):
    base = (f"https://api.cloudflare.com/client/v4/accounts/{A}/ai/v1"
            if host == "api.cloudflare.com" else f"https://{host}/v1")
    return ProviderConfig(name=name, base_url=base, api_key="k", model=model,
                          free_tier_only=True, supports_vision=vision)


class FlowTests(unittest.TestCase):
    def core(self, providers):
        c = NexusCore(providers)
        return c

    # ---------- 1. CYKL ZYCIA REZERWACJI ----------
    def test_reservation_released_immediately_on_success(self):
        """Rezerwacja nie moze blokowac providera po udanej odpowiedzi."""
        c = self.core([prov("p1", "openrouter/free")])
        c._chat_completion = lambda p, m, t: "Odpowiedz OK"
        r = asyncio.run(c.answer("hej"))
        self.assertEqual(r["answer"], "Odpowiedz OK")
        # po sukcesie provider MUSI byc natychmiast dostepny
        self.assertTrue(c.router.available_providers(now=time.time()),
                        "provider pozostal zarezerwowany po sukcesie")

    def test_reservation_replaced_by_cooldown_on_failure(self):
        """Po bledzie rezerwacja ma zostac zastapiona realnym cooldownem."""
        c = self.core([prov("p1", "openrouter/free")])
        def boom(p, m, t):
            raise NexusCoreError("p1 provider_rate_limit (HTTP 429)", kind="rate_limit",
                                 status=429, retry_after="90")
        c._chat_completion = boom
        with self.assertRaises(NexusCoreError):
            asyncio.run(c.answer("hej"))
        h = c.router.health["p1"]
        self.assertFalse(h.is_available(time.time()))
        # Retry-After 90s ma wygrac z baza 30s
        self.assertAlmostEqual(h.cooldown_until, time.time() + 90, delta=3)

    def test_timeout_leaves_provider_in_cooldown(self):
        c = self.core([prov("p1", "openrouter/free")])
        def slow(p, m, t):
            raise NexusCoreError("p1 provider_network_error: TimeoutError", kind="network")
        c._chat_completion = slow
        with self.assertRaises(NexusCoreError):
            asyncio.run(c.answer("hej"))
        self.assertFalse(c.router.health["p1"].is_available(time.time()))

    # ---------- 2. BRAK PODWOJNEGO OPOZNIENIA ----------
    def test_retry_after_does_not_stack_with_backoff(self):
        """Retry-After ma ZASTAPIC backoff, nie dodawac sie do niego."""
        r = SmartRouter([prov("p1", "openrouter/free")])
        now = 1000.0
        h = r.health["p1"]
        h.record_failure(now, "x", retry_after=10.0)          # baza 30 -> max(30,10)=30
        first = h.cooldown_until - now
        self.assertEqual(first, 30.0, "krotszy Retry-After nie moze skracac backoffu")

        h2 = SmartRouter([prov("p2", "openrouter/free")]).health["p2"]
        h2.record_failure(now, "x", retry_after=300.0)        # max(30,300)=300
        self.assertEqual(h2.cooldown_until - now, 300.0)

    def test_cooldown_never_doubles_on_repeated_failures(self):
        """Kolejne bledy licza sie od teraz, a nie sumuja cooldownow."""
        r = SmartRouter([prov("p1", "openrouter/free")])
        h = r.health["p1"]
        h.record_failure(1000.0, "x", retry_after=60.0)
        h.record_failure(1000.0, "x", retry_after=60.0)
        self.assertLessEqual(h.cooldown_until - 1000.0, MAX_COOLDOWN_SECONDS)

    # ---------- 3. PRZEPLYW FALLBACKU ----------
    def test_fallback_to_second_provider(self):
        c = self.core([prov("primary", "openrouter/free"),
                       prov("backup", "openai/gpt-oss-120b", host="api.groq.com")])
        calls = []
        def fake(p, m, t):
            calls.append(p.name)
            if p.name == "primary":
                raise NexusCoreError("primary provider_outage (HTTP 503)",
                                     kind="outage", status=503)
            return "Odpowiedz backupu"
        c._chat_completion = fake
        r = asyncio.run(c.answer("hej"))
        self.assertEqual(r["answer"], "Odpowiedz backupu")
        self.assertIn("backup", r["models_used"])
        self.assertEqual(r["errors"][0]["kind"], "outage")

    def test_all_fail_raises_with_kinds(self):
        c = self.core([prov("p1", "openrouter/free")])
        def boom(p, m, t):
            raise NexusCoreError("p1 provider_config (HTTP 401)", kind="config", status=401)
        c._chat_completion = boom
        with self.assertRaises(NexusCoreError) as ctx:
            asyncio.run(c.answer("hej"))
        self.assertIn("provider_config", str(ctx.exception))

    def test_second_request_uses_provider_that_succeeded_before(self):
        """Po sukcesie kolejna wiadomosc musi trafic do tego samego providera."""
        c = self.core([prov("p1", "openrouter/free")])
        seen = []
        def fake(p, m, t):
            seen.append(p.name)
            return "OK"
        c._chat_completion = fake
        asyncio.run(c.answer("hej"))
        asyncio.run(c.answer("hej znowu"))
        self.assertEqual(seen, ["p1", "p1"], "drugie zadanie nie dotarlo do providera")

    # ---------- 4. BŁĄD KONFIGURACJI NIE TRUJE PULI ----------
    def test_401_puts_provider_out_but_others_survive(self):
        good = prov("good", "openai/gpt-oss-120b", host="api.groq.com")
        bad = prov("bad", "openrouter/free")
        c = self.core([bad, good])
        def fake(p, m, t):
            if p.name == "bad":
                raise NexusCoreError("bad provider_config (HTTP 401)", kind="config", status=401)
            return "dobre"
        c._chat_completion = fake
        r = asyncio.run(c.answer("hej"))
        self.assertEqual(r["answer"], "dobre")
        self.assertFalse(c.router.health["bad"].is_available(time.time()))
        self.assertTrue(c.router.health["good"].is_available(time.time()))

    # ---------- 5. ZGODNOSC Z LISTA MODELI ----------
    def test_list_models_handles_legacy_provider_without_vision_field(self):
        class Legacy:
            name = "legacy"
            model = "openrouter/free"
            base_url = "https://openrouter.ai/v1"
            free_tier_only = True
        c = self.core([prov("p1", "openrouter/free")])
        c.providers = [Legacy()]
        out = c.list_models()   # nie moze rzucic AttributeError
        self.assertEqual(out[0]["supports_vision"], False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
