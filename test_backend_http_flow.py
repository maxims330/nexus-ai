"""Testy przeplywu HTTP backendu z podmienionym X-Forwarded-For.

Uruchamialne TAKZE bez FastAPI (fallback na atrape), ale gdy fastapi jest
dostepne, testy ida prawdziwym TestClientem.
"""
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.ip_utils import resolve_client_ip as _resolve  # noqa: E402

try:
    from fastapi import FastAPI, Request  # noqa: F401
    from fastapi.testclient import TestClient
    import fastapi  # noqa: F401
    HAS_FASTAPI = True
except Exception:
    HAS_FASTAPI = False


class TestResolveWrapper(unittest.TestCase):
    """Przeplyw identyfikacji klienta tak, jak wola go backend."""

    def client_ip(self, peer, xff, trusted, hops=1):
        return _resolve(peer_host=peer, forwarded_for=xff,
                        trusted_proxy=trusted, trusted_hops=hops)

    def test_render_single_proxy_config(self):
        """Render stawia jedno proxy: H=1, bierzemy jego wpis."""
        self.assertEqual(
            self.client_ip("10.0.0.5", "203.0.113.9", True, 1), "203.0.113.9")

    def test_render_plus_cloudflare_two_hops(self):
        self.assertEqual(
            self.client_ip("10.0.0.5", "203.0.113.9, 172.16.0.1", True, 2),
            "203.0.113.9")

    def test_spoof_with_proxy_still_blocked_when_hops_known(self):
        """Klient dokleja wpis, ale H=1 -> liczy sie wpis proxy."""
        self.assertEqual(
            self.client_ip("10.0.0.5", "1.1.1.1, 203.0.113.9", True, 1),
            "203.0.113.9")

    def test_no_proxy_header_ignored(self):
        self.assertEqual(self.client_ip("10.0.0.5", "203.0.113.9", False), "10.0.0.5")


@unittest.skipUnless(HAS_FASTAPI, "fastapi niedostepne w tym srodowisku")
class TestRealHTTPFlow(unittest.TestCase):
    def _app(self):
        from backend.ip_utils import resolve_client_ip
        app = FastAPI()
        seen = {}

        @app.post("/ghost/session")
        def issue(request: Request):
            ip = resolve_client_ip(
                peer_host=request.client.host if request.client else None,
                forwarded_for=request.headers.get("x-forwarded-for"),
                trusted_proxy=os.environ.get("NEXUS_TRUSTED_PROXY") == "1",
                trusted_hops=int(os.environ.get("NEXUS_TRUSTED_PROXY_HOPS", "1") or "1"),
            )
            seen["ip"] = ip
            return {"client_ip": ip}

        return app, seen

    def test_http_header_variants(self):
        app, seen = self._app()
        client = TestClient(app)
        os.environ["NEXUS_TRUSTED_PROXY"] = "1"
        try:
            for xff in ["1.2.3.4", "1.2.3.4, 5.6.7.8", "spoof, 1.2.3.4", "", "junk"]:
                r = client.post("/ghost/session", headers={"X-Forwarded-For": xff})
                self.assertEqual(r.status_code, 200)
                self.assertIsInstance(r.json()["client_ip"], str)
        finally:
            os.environ.pop("NEXUS_TRUSTED_PROXY", None)


if __name__ == "__main__":
    unittest.main(verbosity=2)
