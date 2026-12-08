"""Chat bubble formatting: strip emoji, light Markdown → Kivy markup."""
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "phone"))

import text_format  # noqa: E402


class TextFormatTests(unittest.TestCase):
    def test_strip_emoji_and_keycaps(self):
        self.assertEqual(text_format.strip_emoji("Cześć 😀 świecie"), "Cześć świecie")
        self.assertNotIn("1️⃣", text_format.strip_emoji("krok 1️⃣ dalej"))

    def test_emoji_only_and_keycap_only_return_empty(self):
        self.assertEqual(text_format.strip_emoji("😀"), "")
        self.assertEqual(text_format.strip_emoji("1️⃣"), "")
        self.assertEqual(text_format.strip_emoji("😀1️⃣"), "")

    def test_markdown_bold_italic_lists(self):
        out = text_format.markdown_to_markup("**mocne** i *lekko*\n- jeden\n- dwa")
        self.assertIn("[b]mocne[/b]", out)
        self.assertIn("[i]lekko[/i]", out)
        self.assertIn("• jeden", out)
        self.assertNotIn("**", out)

    def test_escapes_brackets(self):
        out = text_format.markdown_to_markup("tablica [x] ok")
        self.assertIn("&bl;x&br;", out)


if __name__ == "__main__":
    unittest.main()
