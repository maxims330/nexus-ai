"""Regression tests for the Smart Router audit findings (A-D). Mocks only."""
import threading
import time
import unittest

from nexus_core.engine import ProviderConfig
from nexus_core.smart_router import (
    MAX_COOLDOWN_SECONDS, SmartRouter, parse_retry_after,
)

A = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def prov(name, host, model, vision=None):
    base = (f"https://api.cloudflare.com/client/v4/accounts/{A}/ai/v1"
            if host == "api.cloudflare.com" else f"https://{host}/v1")
    kwargs = dict(name=name, base_url=base, api_key="k", model=model, free_tier_only=True)
    if vision is not None:
        kwargs["supports_vision"] = vision
    return ProviderConfig(**kwargs)


class LegacyProvider:
    """Simulates an old config object that predates the supports_vision field."""
    def __init__(self, name, base_url, model):
        self.name, self.base_url, self.model = name, base_url, model


class TestVisionCompatibility(unittest.TestCase):
    def test_require_vision_handles_missing_field(self):
        """A: no AttributeError when a config has no supports_vision."""
        router = SmartRouter([LegacyProvider("legacy", "https://openrouter.ai/v1", "x")])
        self.assertEqual(router.select_for_request(require_vision=True), [])

    def test_provider_without_vision_flag_is_excluded_from_vision_route(self):
        """A (uzupelnienie): brak pola == brak vision, wiec nie wybieramy go na obraz."""
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        self.assertEqual(r.select_for_request(require_vision=True, reserve=False), [])
        self.assertEqual(len(r.select_for_request(require_vision=False, reserve=False)), 1)

    def test_vision_filter_keeps_only_vision_capable(self):
        r = SmartRouter([
            prov("text", "openrouter.ai", "openrouter/free", vision=False),
            prov("vis", "api.groq.com", "openai/gpt-oss-120b", vision=True),
        ])
        picked = r.select_for_request(require_vision=True, max_attempts=3)
        self.assertEqual([p.name for p in picked], ["vis"])


class TestRetryAfter(unittest.TestCase):
    # --- Form 1: delta-seconds ---
    def test_parses_delta_seconds(self):
        self.assertEqual(parse_retry_after("120"), 120.0)
        self.assertEqual(parse_retry_after(" 45 "), 45.0)
        self.assertEqual(parse_retry_after("1.5"), 1.5)
        self.assertEqual(parse_retry_after("0.0"), 0.0)

    # --- Form 2: HTTP-date (RFC 9110) ---
    def test_parses_http_date_in_future(self):
        now = 1_000_000.0
        future = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(now + 300))
        self.assertAlmostEqual(parse_retry_after(future, now=now), 300.0, delta=1.0)

    def test_parses_http_date_in_past_as_ready_now(self):
        now = 1_000_000.0
        past = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(now - 600))
        self.assertEqual(parse_retry_after(past, now=now), 0.0)

    def test_http_date_equal_to_now_is_zero(self):
        now = 1_000_000.0
        same = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(now))
        self.assertEqual(parse_retry_after(same, now=now), 0.0)

    def test_http_date_is_capped(self):
        now = 1_000_000.0
        far = time.strftime("%a, %d %b %Y %H:%M:%S GMT", time.gmtime(now + 100_000))
        self.assertEqual(parse_retry_after(far, now=now), MAX_COOLDOWN_SECONDS)

    def test_http_date_without_weekday_still_parsed(self):
        now = 1_000_000.0
        stamp = time.strftime("%d %b %Y %H:%M:%S GMT", time.gmtime(now + 60))
        self.assertAlmostEqual(parse_retry_after(stamp, now=now), 60.0, delta=1.0)

    # --- Rejected values ---
    def test_rejects_untrusted_values(self):
        for bad in [None, "", "   ", "abc", "-5", "NaN", "inf", "-inf",
                    "zxc", "Wed, 99 Foo 2026 99:99:99 GMT", [], {}]:
            self.assertIsNone(parse_retry_after(bad), f"{bad!r} should be rejected")

    # --- Cap ---
    def test_clamps_absurd_delta(self):
        self.assertEqual(parse_retry_after("999999999"), MAX_COOLDOWN_SECONDS)

    def test_cooldown_uses_retry_after_when_longer(self):
        h = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")]).health["or"]
        now = 1000.0
        h.record_failure(now, "429", retry_after=300.0)
        self.assertAlmostEqual(h.cooldown_until, now + 300.0)

    def test_cooldown_never_exceeds_cap(self):
        h = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")]).health["or"]
        now = 1000.0
        for _ in range(20):
            h.record_failure(now, "429", retry_after=999999.0)
        self.assertLessEqual(h.cooldown_until - now, MAX_COOLDOWN_SECONDS)

    def test_record_result_passes_header_through(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        r.record_result("or", success=False, error="429", retry_after="120")
        self.assertAlmostEqual(
            r.health["or"].cooldown_until, time.time() + 120, delta=2
        )

    def test_success_resets_state(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        r.record_result("or", success=False, error="500")
        r.record_result("or", success=True)
        self.assertEqual(r.health["or"].consecutive_failures, 0)
        self.assertEqual(r.health["or"].cooldown_until, 0.0)
        self.assertTrue(r.available_providers())


class TestReservation(unittest.TestCase):
    def test_reservation_blocks_concurrent_selection(self):
        """C: two simultaneous requests must not get the same sole provider."""
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        first = r.select_for_request(max_attempts=1)
        second = r.select_for_request(max_attempts=1)
        self.assertEqual([p.name for p in first], ["or"])
        self.assertEqual(second, [], "second concurrent call must not reuse a reserved provider")

    def test_release_frees_provider(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        r.select_for_request(max_attempts=1)
        r.release("or")
        self.assertEqual(len(r.select_for_request(max_attempts=1)), 1)

    def test_concurrent_threads_never_double_book(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        got, lock = [], threading.Lock()

        def worker():
            picked = r.select_for_request(max_attempts=1)
            with lock:
                got.append(picked)

        threads = [threading.Thread(target=worker) for _ in range(12)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        winners = [g for g in got if g]
        self.assertEqual(len(winners), 1, f"exactly one reservation expected, got {len(winners)}")

    def test_selection_without_reservation_is_read_only(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        r.select_for_request(max_attempts=1, reserve=False)
        self.assertEqual(len(r.select_for_request(max_attempts=1)), 1)


class TestFailoverBehaviour(unittest.TestCase):
    def test_groups_are_independent(self):
        r = SmartRouter([
            prov("or1", "openrouter.ai", "openrouter/free"),
            prov("or2", "openrouter.ai", "google/gemma-4-26b-a4b-it:free"),
            prov("g1", "api.groq.com", "openai/gpt-oss-120b"),
        ])
        self.assertEqual(r.independent_groups_available(), {"openrouter", "groq"})

    def test_select_prefers_distinct_groups(self):
        r = SmartRouter([
            prov("or1", "openrouter.ai", "openrouter/free"),
            prov("g1", "api.groq.com", "openai/gpt-oss-120b"),
            prov("or2", "openrouter.ai", "google/gemma-4-26b-a4b-it:free"),
        ])
        picked = r.select_for_request(max_attempts=2, reserve=False)
        groups = [r.health[p.name].independent_group for p in picked]
        self.assertEqual(len(set(groups)), 2)

    def test_failure_then_recovery_cycle(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        self.assertTrue(r.available_providers())
        r.record_result("or", success=False, error="HTTP 503")
        self.assertFalse(r.available_providers())
        r.health["or"].cooldown_until = time.time() - 1
        self.assertTrue(r.available_providers())

    def test_backoff_grows_then_caps(self):
        h = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")]).health["or"]
        h.record_failure(0.0, "x"); first = h.cooldown_until
        h.record_failure(0.0, "x"); second = h.cooldown_until
        self.assertGreater(second, first)
        for _ in range(10):
            h.record_failure(0.0, "x")
        self.assertLessEqual(h.cooldown_until, MAX_COOLDOWN_SECONDS)

    def test_unknown_provider_is_ignored(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        r.record_result("does-not-exist", success=False, error="x")  # must not raise

    def test_status_summary_shape(self):
        r = SmartRouter([prov("or", "openrouter.ai", "openrouter/free")])
        r.record_result("or", success=False, error="429")
        s = r.status_summary()["or"]
        self.assertEqual(s["independent_group"], "openrouter")
        self.assertFalse(s["available"])
        self.assertGreaterEqual(s["cooldown_remaining_s"], 0)
        self.assertIn("last_error", s)


if __name__ == "__main__":
    unittest.main(verbosity=2)
