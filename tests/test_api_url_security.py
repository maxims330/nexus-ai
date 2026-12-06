"""Security regression tests for NEXUS backend URL validation."""
import ast
import unittest
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / "phone" / "main.py").read_text(encoding="utf-8")
TREE = ast.parse(SOURCE)
FUNCTION = next(node for node in TREE.body if isinstance(node, ast.FunctionDef) and node.name == "_validate_api_base")
NAMESPACE = {"urlsplit": urlsplit, "ValueError": ValueError, "_LOCAL_HTTP_HOSTS": {
    "localhost", "127.0.0.1", "::1", "10.0.2.2", "10.0.3.2"
}}
exec(compile(ast.Module(body=[FUNCTION], type_ignores=[]), "phone/main.py", "exec"), NAMESPACE)
validate = NAMESPACE["_validate_api_base"]

# Extract the pure header policy without importing Kivy on the test runner.
HEADER_FUNCTION = next(
    node for node in TREE.body
    if isinstance(node, ast.FunctionDef) and node.name == "_auth_headers_for_url"
)
HEADER_NAMESPACE = dict(NAMESPACE)
exec(compile(ast.Module(body=[HEADER_FUNCTION], type_ignores=[]), "phone/main.py", "exec"), HEADER_NAMESPACE)
headers_for_url = HEADER_NAMESPACE["_auth_headers_for_url"]



class ApiUrlSecurityTests(unittest.TestCase):
    def test_public_https_is_allowed(self):
        self.assertTrue(validate("https://api.example.com"))

    def test_exact_local_http_hosts_are_allowed(self):
        for host in ("localhost", "127.0.0.1", "[::1]", "10.0.2.2", "10.0.3.2"):
            with self.subTest(host=host):
                self.assertTrue(validate("http://" + host + ":8000"))

    def test_public_http_is_rejected(self):
        for url in ("http://api.example.com", "http://192.0.2.10:8000"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate(url)

    def test_hostname_substring_bypass_is_rejected(self):
        for host in ("localhost.attacker.example", "127.0.0.1.attacker.example", "evil-10.0.2.2.example"):
            with self.subTest(host=host), self.assertRaises(ValueError):
                validate("http://" + host)

    def test_credentials_and_malformed_urls_are_rejected(self):
        for url in ("https://user:pass@example.com", "https:///missing-host", "http://example.com:99999"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                validate(url)


    def test_api_key_is_never_added_to_cleartext_http(self):
        for url in ("http://localhost:8000", "http://127.0.0.1:8000", "http://10.0.2.2:8000", "http://[::1]:8000"):
            with self.subTest(url=url):
                headers = headers_for_url(url, "secret-test-key")
                self.assertNotIn("X-Nexus-Api-Key", headers)

    def test_api_key_is_added_to_https(self):
        headers = headers_for_url("https://api.example.com", "secret-test-key")
        self.assertEqual(headers.get("X-Nexus-Api-Key"), "secret-test-key")

    def test_rejected_url_fails_before_header_construction(self):
        for url in ("http://api.example.com", "http://localhost.attacker.example"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                headers_for_url(url, "secret-test-key")

    def test_security_guard_is_applied_at_save_and_request_boundaries(self):
        self.assertIn("_validate_api_base(url)", SOURCE)
        self.assertIn("_validate_api_base(base)", SOURCE)
        self.assertIn("headers = self._auth_headers()", SOURCE)


if __name__ == "__main__":
    unittest.main()
