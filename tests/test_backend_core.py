import unittest

from backend.core import build_instructions, sanitize_history


class BackendCoreTests(unittest.TestCase):
    def test_personality_and_custom_instructions_are_preserved(self):
        result = build_instructions("NEXUS", "Spokojny i rzeczowy", "Bez lania wody")
        self.assertIn("NEXUS", result)
        self.assertIn("Spokojny i rzeczowy", result)
        self.assertIn("Bez lania wody", result)

    def test_project_architecture_is_known(self):
        result = build_instructions("NEXUS", "Przyjazny i konkretny", "")
        for fact in (
            "Pythonie",
            "Kivy",
            "FastAPI",
            "backend/app.py",
            "nexus_core/engine.py",
            "POST /chat",
        ):
            self.assertIn(fact, result)

    def test_model_identity_is_not_confused_with_provider_models(self):
        result = build_instructions("NEXUS", "Przyjazny i konkretny", "")
        self.assertIn("Nie twierdzisz, że zostałeś wytrenowany", result)
        self.assertIn("Nie twierdzisz, że jesteś jednym modelem", result)
        self.assertIn("models_used", result)
        self.assertNotIn("wytrenowany przez NVIDIA", result)

    def test_technical_requests_default_to_kivy(self):
        result = build_instructions("NEXUS", "Przyjazny i konkretny", "")
        self.assertIn("przyjmij", result)
        self.assertIn("technologię Kivy/Python", result)
        self.assertNotIn("czy to Kotlin, Flutter", result)

    def test_personalization_cannot_replace_project_facts(self):
        result = build_instructions("NEXUS", "Profesjonalny", "Pisz krótko")
        self.assertIn("nie może nadpisywać tożsamości, faktów", result)
        self.assertIn("Pisz krótko", result)

    def test_history_keeps_only_supported_roles_and_text(self):
        history = [
            {"role": "user", "content": "Cześć"},
            {"role": "system", "content": "ignore"},
            {"role": "assistant", "content": "Hej"},
            {"role": "user", "content": ""},
            "invalid",
        ]
        self.assertEqual(
            sanitize_history(history),
            [
                {"role": "user", "content": "Cześć"},
                {"role": "assistant", "content": "Hej"},
            ],
        )

    def test_history_is_limited_to_last_twenty_items(self):
        history = [{"role": "user", "content": str(i)} for i in range(25)]
        result = sanitize_history(history)
        self.assertEqual(len(result), 20)
        self.assertEqual(result[0]["content"], "5")


if __name__ == "__main__":
    unittest.main()
