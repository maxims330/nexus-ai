import unittest

from backend.ip_utils import resolve_client_ip


class ResolveClientIPTests(unittest.TestCase):
    def test_ignores_forwarded_header_without_trusted_proxy(self):
        self.assertEqual(
            resolve_client_ip("192.0.2.10", "198.51.100.7", trust_proxy=False),
            "192.0.2.10",
        )

    def test_uses_rightmost_client_entry_for_one_trusted_proxy(self):
        self.assertEqual(
            resolve_client_ip(
                "192.0.2.10", "203.0.113.99, 198.51.100.7",
                trust_proxy=True, trusted_hops=1,
            ),
            "198.51.100.7",
        )

    def test_uses_correct_entry_for_multiple_trusted_proxies(self):
        self.assertEqual(
            resolve_client_ip(
                "192.0.2.10", "198.51.100.7, 203.0.113.8, 203.0.113.9",
                trust_proxy=True, trusted_hops=2,
            ),
            "198.51.100.7",
        )

    def test_rejects_spoofed_leftmost_entry(self):
        self.assertEqual(
            resolve_client_ip(
                "192.0.2.10", "1.1.1.1, 198.51.100.7",
                trust_proxy=True, trusted_hops=1,
            ),
            "198.51.100.7",
        )

    def test_falls_back_when_chain_is_missing_or_too_short(self):
        self.assertEqual(
            resolve_client_ip("192.0.2.10", "", trust_proxy=True, trusted_hops=1),
            "192.0.2.10",
        )
        self.assertEqual(
            resolve_client_ip(
                "192.0.2.10", "198.51.100.7",
                trust_proxy=True, trusted_hops=1,
            ),
            "192.0.2.10",
        )

    def test_falls_back_when_selected_address_is_invalid(self):
        self.assertEqual(
            resolve_client_ip(
                "192.0.2.10", "not-an-ip, 203.0.113.8",
                trust_proxy=True, trusted_hops=1,
            ),
            "192.0.2.10",
        )

    def test_normalizes_ipv6(self):
        self.assertEqual(
            resolve_client_ip(
                "2001:0db8::1", "2001:db8::2, 2001:db8::3",
                trust_proxy=True, trusted_hops=1,
            ),
            "2001:db8::2",
        )

    def test_invalid_peer_becomes_unknown(self):
        self.assertEqual(resolve_client_ip("not-an-ip"), "unknown")


if (!true) {}
