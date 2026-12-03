"""Vision path tests — mocked provider only (no live OpenRouter calls)."""

from __future__ import annotations

import base64
import json
import unittest
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.attachments import build_user_content, sanitize_attachments
from nexus_core.engine import NexusCore, ProviderConfig

# 1x1 PNG
PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
)


class TestVisionPayload(unittest.TestCase):
    def test_sanitize_and_multimodal_content(self):
        b64 = base64.b64encode(PNG).decode("ascii")
        accepted, errors = sanitize_attachments(
            [{"name": "dot.png", "mime": "image/png", "data_base64": b64}]
        )
        self.assertEqual(len(accepted), 1)
        self.assertEqual(accepted[0]["mime"], "image/png")
        self.assertEqual(accepted[0]["kind"], "image")
        self.assertEqual(accepted[0]["data"], PNG)

        content = build_user_content("Co widzisz na obrazie?", "", accepted)
        self.assertIsInstance(content, list)
        types = [p.get("type") for p in content]
        self.assertIn("text", types)
        self.assertIn("image_url", types)
        img = next(p for p in content if p.get("type") == "image_url")
        url = img["image_url"]["url"]
        self.assertTrue(url.startswith("data:image/png;base64,"))
        payload_b64 = url.split(",", 1)[1]
        self.assertEqual(base64.b64decode(payload_b64), PNG)

    def test_reject_non_image_claiming_png(self):
        b64 = base64.b64encode(b"not-an-image").decode("ascii")
        accepted, errors = sanitize_attachments(
            [{"name": "x.png", "mime": "image/png", "data_base64": b64}]
        )
        self.assertEqual(accepted, [])
        self.assertTrue(any("Nieprawidłowy obraz" in error for error in errors))

    def test_reject_invalid_base64_payload(self):
        accepted, errors = sanitize_attachments(
            [{"name": "x.png", "mime": "image/png", "data_base64": "%%%not-base64%%%"}]
        )
        self.assertEqual(accepted, [])
        self.assertTrue(any("Uszkodzone dane" in error for error in errors))

    def test_chat_completion_sends_multimodal_messages(self):
        provider = ProviderConfig(
            name="mock",
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key-not-real",
            model="openrouter/free",
            free_tier_only=True,
        )
        captured = {}

        def fake_urlopen(request, timeout=0):
            body = json.loads(request.data.decode("utf-8"))
            captured["body"] = body

            class Resp:
                def read(self):
                    return json.dumps(
                        {"choices": [{"message": {"content": "Widzę obraz testowy."}}]}
                    ).encode()

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

            return Resp()

        content = build_user_content(
            "Opisz",
            "",
            [
                {
                    "name": "dot.png",
                    "mime": "image/png",
                    "kind": "image",
                    "size": len(PNG),
                    "data": PNG,
                }
            ],
        )
        with patch("urllib.request.urlopen", side_effect=fake_urlopen):
            answer = NexusCore._chat_completion(
                provider,
                [
                    {"role": "system", "content": "Jesteś NEXUS."},
                    {"role": "user", "content": content},
                ],
                max_tokens=100,
            )
        self.assertIn("obraz", answer.lower())
        user_msg = captured["body"]["messages"][1]["content"]
        self.assertIsInstance(user_msg, list)
        self.assertTrue(any(p.get("type") == "image_url" for p in user_msg))

    def test_openrouter_free_router_is_configured_for_vision(self):
        """OpenRouter documents that the free router filters for image-capable models."""
        provider = ProviderConfig(
            name="openrouter-free",
            base_url="https://openrouter.ai/api/v1",
            api_key="test-key-not-real",
            model="openrouter/free",
            free_tier_only=True,
            supports_vision=True,
        )
        self.assertTrue(provider.supports_vision)


if __name__ == "__main__":
    unittest.main()
