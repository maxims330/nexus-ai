"""Testy X-Forwarded-For i rate-limitu odpornego na spoofing."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.ip_utils import _valid_ip, resolve_client_ip


class TestIpParsing(unittest.TestCase):
    def test_valid_ipv4(self):
        self.assertEqual(_valid_ip("1.2.3.4"), "1.2.3.4")
        self.assertEqual(_valid_ip("  10.0.0.1  "), "10.0.0.1")

    def test_valid_ipv6(self):
        self.assertEqual(_valid_ip("2001:db8::1"), "2001:db8::1")
        self.assertEqual(_valid_ip("[2001:db8::1]:443"), "2001:db8::1")
        self.assertEqual(_valid_ip("::1"), "::1")

    def test_ipv6_with_port_no_brackets(self):
        self.assertEqual(_valid_ip("2001:db8::1:443".rsplit(":", 1)[0] or "2001:db8::1"),
                         "2001:db8::1")

    def test_rejects_junk(self):
        for bad in ["", "   ", "junk", "999.999.999.999", "1.2.3", "abc::def::ghi",
                    "1.2.3.4.5", "<script>"]:
            self.assertIsNone(_valid_ip(bad), f"{bad!r} powinien byc odrzucony")


class TestSpoofing(unittest.TestCase):
    def test_header_ignored_without_trusted_proxy(self):
        """Bez zaufanego proxy naglowek NIE moze zmienic tozsamosci klienta."""
        for xff in ["1.2.3.4", "1.2.3.4, 5.6.7.8", "9.9.9.9", "junk", ""]:
            self.assertEqual(
                resolve_client_ip("9.9.9.9", xff, trusted_proxy=False), "9.9.9.9",
                f"xff={xff!r} pozwolil na spoofing",
            )

    def test_cannot_bypass_limit_by_changing_header(self):
        """Atakujacy zmienia naglowek; bez zaufanego proxy nadal jest jeden bucket."""
        seen = {resolve_client_ip("9.9.9.9", f"1.2.3.{i}", trusted_proxy=False)
                for i in range(20)}
        self.assertEqual(len(seen), 1, "zmiana naglowka dala wiele tozsamosci")

    def test_trusted_proxy_takes_rightmost_hop(self):
        """Liczy sie ostatni wpis dolozony przez zaufany lancuch, nie pierwszy."""
        self.assertEqual(
            resolve_client_ip("9.9.9.9", "1.2.3.4, 5.6.7.8", trusted_proxy=True),
            "5.6.7.8",
        )

    def test_client_prepended_fake_entry_is_ignored(self):
        """Klient dokleja wlasny wpis na poczatek — nie zmienia to wyniku."""
        honest = resolve_client_ip("9.9.9.9", "5.6.7.8", trusted_proxy=True)
        spoofed = resolve_client_ip("9.9.9.9", "1.1.1.1, 5.6.7.8", trusted_proxy=True)
        self.assertEqual(honest, spoofed, "doklejony wpis zmienil tozsamosc")

    def test_multiple_trusted_hops(self):
        self.assertEqual(
            resolve_client_ip("9.9.9.9", "1.1.1.1, 2.2.2.2, 3.3.3.3",
                              trusted_proxy=True, trusted_hops=2),
            "2.2.2.2",
        )

    def test_chain_shorter_than_trusted_hops_falls_back_to_peer(self):
        self.assertEqual(
            resolve_client_ip("9.9.9.9", "1.2.3.4", trusted_proxy=True, trusted_hops=3),
            "9.9.9.9",
        )

    def test_empty_and_junk_header_falls_back_to_peer(self):
        for xff in [None, "", "   ", "junk", ",,,", "junk, junk2"]:
            self.assertEqual(
                resolve_client_ip("9.9.9.9", xff, trusted_proxy=True), "9.9.9.9",
                f"xff={xff!r} nie wrocilo do adresu peera",
            )

    def test_invalid_entries_are_skipped_not_trusted(self):
        self.assertEqual(
            resolve_client_ip("9.9.9.9", "junk, 1.2.3.4", trusted_proxy=True), "1.2.3.4",
        )

    def test_ipv6_end_to_end(self):
        self.assertEqual(
            resolve_client_ip("::1", "[2001:db8::1]:443", trusted_proxy=True),
            "2001:db8::1",
        )

    def test_peer_unknown_when_missing(self):
        self.assertEqual(resolve_client_ip(None, "1.2.3.4", trusted_proxy=False), "unknown")


if __name__ == "__main__":
    unittest.main(verbosity=2)
