import os
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.app import app
from backend.security import _RATE_EVENTS


class GhostIntentEndpointTests(unittest.TestCase):
    def setUp(self):
        _RATE_EVENTS.clear()
        self.env = patch.dict(
            os.environ,
            {
                "NEXUS_API_KEY": "",
                "NEXUS_RATE_LIMIT_PER_MINUTE": "30",
                "NEXUS_TRUST_PROXY": "",
            },
            clear=False,
        )
        self.env.start()
        self.client = TestClient(app)

    def tearDown(self):
        self.env.stop()
        _RATE_EVENTS.clear()

    def test_endpoint_fails_closed_when_server_key_is_not_configured(self):
        response = self.client.post(
            "/ghost/intent",
            json={"message": "NEXUS napraw błąd w czacie"},
        )
        self.assertEqual(response.status_code, 503)
        self.assertFalse(response.json().get("execution_enabled", True))

    def test_endpoint_rejects_missing_or_wrong_key(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}):
            missing = self.client.post(
                "/ghost/intent",
                json={"message": "NEXUS napraw błąd w czacie"},
            )
            wrong = self.client.post(
                "/ghost/intent",
                headers={"X-Nexus-Api-Key": "wrong-secret"},
                json={"message": "NEXUS napraw błąd w czacie"},
            )
        self.assertEqual(missing.status_code, 401)
        self.assertEqual(wrong.status_code, 401)
        self.assertNotIn("server-secret-value", missing.text)
        self.assertNotIn("server-secret-value", wrong.text)

    def test_valid_key_classifies_intent_without_enabling_execution(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}):
            response = self.client.post(
                "/ghost/intent",
                headers={"X-Nexus-Api-Key": "server-secret-value"},
                json={"message": "NEXUS napraw błąd w czacie"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["intent"], "repair")
        self.assertFalse(response.json()["execution_enabled"])
        self.assertEqual(response.json()["mode"], "classification_only")
        self.assertNotIn("server-secret-value", response.text)

    def test_capability_question_is_classified_as_information_only(self):
        with patch.dict(os.environ, {"NEXUS_API_KEY": "server-secret-value"}):
            response = self.client.post(
                "/ghost/intent",
                headers={"X-Nexus-Api-Key": "server-secret-value"},
                json={"message": "Czy Ghost Hand w NEXUS potrafi sam naprawiać błędy?"},
            )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["intent"], "capability")
        self.assertFalse(response.json()["execution_enabled"])

    def test_endpoint_uses_shared_rate_limit(self):
        with patch.dict(
            os.environ,
            {
                "NEXUS_API_KEY": "server-secret-value",
                "NEXUS_RATE_LIMIT_PER_MINUTE": "1",
            },
        ):
            headers = {"X-Nexus-Api-Key": "server-secret-value"}
            payload = {"message": "NEXUS napraw błąd w czacie"}
            first = self.client.post("/ghost/intent", headers=headers, json=payload)
            second = self.client.post("/ghost/intent", headers=headers, json=payload)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 429)


if __name__ == "__main__":
    unittest.main()
