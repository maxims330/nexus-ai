import unittest

from backend.core import (
    NEXUS_CONVERSATION_STYLE,
    NEXUS_CORE_IDENTITY,
    NEXUS_DIALOGUE_EXAMPLES,
    NEXUS_IDENTITY_CORE,
    NEXUS_LENGTH_RULES,
    NEXUS_PROJECT_CONTEXT,
    NEXUS_TECHNICAL_RULES,
    build_instructions,
    sanitize_history,
)


class BackendCoreTests(unittest.TestCase):
    def test_personality_and_custom_instructions_are_preserved(self):
        result = build_instructions("NEXUS", "Spokojny i rzeczowy", "Bez lania wody")
        self.assertIn("NEXUS", result)
        self.assertIn("Spokojny i rzeczowy", result)
        self.assertIn("Bez lania wody", result)

    def test_identity_sections_are_present_and_composed(self):
        self.assertIn("Jesteś NEXUS", NEXUS_IDENTITY_CORE)
        self.assertIn("STYL ROZMOWY", NEXUS_CONVERSATION_STYLE)
        self.assertIn("DŁUGOŚĆ ODPOWIEDZI", NEXUS_LENGTH_RULES)
        self.assertIn("ROZMOWY O NEXUS AI", NEXUS_TECHNICAL_RULES)
        self.assertIn("Testuję twoją funkcjonalność", NEXUS_DIALOGUE_EXAMPLES)
        self.assertIn(NEXUS_IDENTITY_CORE, NEXUS_CORE_IDENTITY)
        self.assertIn(NEXUS_DIALOGUE_EXAMPLES, NEXUS_CORE_IDENTITY)
        self.assertIn(NEXUS_PROJECT_CONTEXT, NEXUS_CORE_IDENTITY)
        self.assertNotIn("u mnie spokojnie", NEXUS_DIALOGUE_EXAMPLES.lower())
        self.assertIn("Jestem tu", NEXUS_DIALOGUE_EXAMPLES)

    def test_project_context_explains_real_stack_and_model_uncertainty(self):
        self.assertIn("Pythonie z użyciem Kivy", NEXUS_PROJECT_CONTEXT)
        self.assertIn("FastAPI", NEXUS_PROJECT_CONTEXT)
        self.assertIn("nexus_core/engine.py", NEXUS_PROJECT_CONTEXT)
        self.assertIn("mogą się zmieniać", NEXUS_PROJECT_CONTEXT)
        self.assertIn("Czerwono-czarny cyberpunk", NEXUS_PROJECT_CONTEXT)

    def test_instructions_preserve_polish_diacritics_and_line_breaks(self):
        result = build_instructions("NEXUS", "Przyjazny i konkretny", "")
        self.assertIn("ą, ć, ę, ł, ń, ó, ś, ź, ż", result)
        self.assertIn("\n\nUżytkownik może", result)
        self.assertNotIn("\\n\\nUżytkownik może", result)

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
