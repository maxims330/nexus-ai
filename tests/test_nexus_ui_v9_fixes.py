"""0.4.1 phone-test fixes: tables, undrawable glyphs, stale server URL, compact sheets."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from nexus_ui import text_format as tf  # noqa: E402
from nexus_ui.glyph_coverage import ROBOTO_RANGES  # noqa: E402
from nexus_ui.storage import (  # noqa: E402
    DEFAULT_SETTINGS,
    LIVE_BACKEND_URL,
    STALE_BACKEND_URLS,
    migrate_backend_url,
)

TAG_RE = re.compile(r"\[/?(?:b|i|font|color|size)(?:=[^\]]*)?\]")


def visible(markup):
    return TAG_RE.sub("", markup)


def in_roboto(ch):
    cp = ord(ch)
    return any(a <= cp <= b for a, b in ROBOTO_RANGES)


TABLE = (
    "Plan:\n"
    "| Dzień | Gdzie | Koszt |\n"
    "| --- | :---: | ---: |\n"
    "| **Sobota** | Wawel, *rano* | 50 zł |\n"
    "| Niedziela | **Kazimierz** | `0` |\n"
    "Smacznego!"
)


class TableRenderingTests(unittest.TestCase):
    def test_table_has_no_raw_markdown(self):
        out = tf.markdown_to_markup(TABLE)
        text = visible(out)
        self.assertNotIn("|", text)
        self.assertNotIn("---", text)
        self.assertNotIn("**", text)

    def test_rows_become_blocks_with_labels(self):
        out = tf.markdown_to_markup(TABLE)
        self.assertIn("[b]Sobota[/b]", out)
        self.assertIn("[b]Niedziela[/b]", out)
        self.assertIn("Gdzie:", out)
        self.assertIn("Koszt:", out)
        self.assertIn("[b]Kazimierz[/b]", out)  # bold inside a cell
        self.assertIn("[i]rano[/i]", out)  # italic inside a cell
        self.assertNotIn("[b][b]", out)
        self.assertTrue(out.startswith("Plan:"))
        self.assertTrue(out.rstrip().endswith("Smacznego!"))

    def test_two_column_table_is_label_value_lines(self):
        out = tf.markdown_to_markup("| Co | Ile |\n|---|---|\n| **Chleb** | 2 |\n| Mleko | 1 |")
        self.assertIn("[b]Chleb[/b]: 2", out)
        self.assertIn("[b]Mleko[/b]: 1", out)

    def test_pipe_text_without_separator_is_not_a_table(self):
        out = tf.markdown_to_markup("a | b to zwykły tekst")
        self.assertIn("a | b", out)

    def test_bold_in_list_items(self):
        out = tf.markdown_to_markup("- **Rynek**: start\n* *kawa* i **ciastko**\n  - **mocne** dalej\n1. **Krok**")
        self.assertIn("• [b]Rynek[/b]: start", out)
        self.assertIn("• [i]kawa[/i] i [b]ciastko[/b]", out)
        self.assertIn("    • [b]mocne[/b] dalej", out)
        self.assertIn("1. [b]Krok[/b]", out)
        self.assertNotIn("**", visible(out))


class GlyphTests(unittest.TestCase):
    def tearDown(self):
        tf.set_fallback_font_available(None)

    def test_greeting_emoji_never_reaches_label(self):
        for fallback in (False, True):
            tf.set_fallback_font_available(fallback)
            out = tf.markdown_to_markup("Cześć! 👋🏻 Jak mogę pomóc? 🫡😀")
            self.assertTrue(out.startswith("Cześć! Jak mogę pomóc?"), out)
            self.assertNotIn("\U0001F44B", out)

    def test_without_fallback_font_every_char_is_roboto(self):
        tf.set_fallback_font_available(False)
        sample = "✅ gotowe → dalej ⭐ ★ ⚠ ❌ ─ ● 👍 ✨ Zażółć gęślą jaźń\n---"
        out = visible(tf.markdown_to_markup(sample))
        bad = [ch for ch in out if not ch.isspace() and not in_roboto(ch)]
        self.assertEqual(bad, [])
        self.assertIn("->", out)
        self.assertIn("Zażółć gęślą jaźń", out)

    def test_with_fallback_font_symbols_use_dejavu(self):
        tf.set_fallback_font_available(True)
        out = tf.markdown_to_markup("✅ gotowe → dalej")
        self.assertIn("[font=DejaVuSans]\u2714[/font]", out)
        self.assertIn("[font=DejaVuSans]\u2192[/font]", out)
        # Outside DejaVu runs, everything is drawable by Roboto.
        rest = re.sub(r"\[font=DejaVuSans\].*?\[/font\]", "", out)
        self.assertEqual([c for c in visible(rest) if not c.isspace() and not in_roboto(c)], [])

    def test_user_text_is_cleaned_too(self):
        tf.set_fallback_font_available(False)
        out = tf.plain_display("hej 👋 [x]")
        self.assertEqual(out, "hej  &bl;x&br;")


class BackendUrlTests(unittest.TestCase):
    def test_default_is_live_backend(self):
        self.assertEqual(DEFAULT_SETTINGS["api_url"], "https://nexus-ai-backend-4z66.onrender.com")
        self.assertEqual(LIVE_BACKEND_URL, DEFAULT_SETTINGS["api_url"])

    def test_stale_urls_migrate(self):
        self.assertIn("https://nexus-ai-backend-042.onrender.com", STALE_BACKEND_URLS)
        for old in (
            "https://nexus-ai-backend-042.onrender.com",
            "https://nexus-ai-backend-042.onrender.com/",
            " https://NEXUS-AI-BACKEND-042.onrender.com ",
            "",
            None,
            "http://insecure.example",
        ):
            self.assertEqual(migrate_backend_url(old), LIVE_BACKEND_URL, old)

    def test_custom_url_kept(self):
        self.assertEqual(migrate_backend_url("https://my-own.example.com/"), "https://my-own.example.com")

    def test_app_base_applies_migration_on_load(self):
        src = (ROOT / "nexus_ui" / "app_base.py").read_text(encoding="utf-8")
        self.assertIn("migrate_backend_url(raw_url)", src)

    def test_no_stale_url_shipped_in_client(self):
        for path in list((ROOT / "nexus_ui").glob("*.py")) + [ROOT / "main.py"]:
            text = path.read_text(encoding="utf-8")
            if path.name == "storage.py":
                text = text.split("STALE_BACKEND_URLS")[0]
            self.assertNotIn("backend-042", text, path.name)


class CompactSheetTests(unittest.TestCase):
    def setUp(self):
        self.app = (ROOT / "nexus_ui" / "app.py").read_text(encoding="utf-8")
        self.kv = (ROOT / "nexus_ui" / "kv_layout.py").read_text(encoding="utf-8")
        self.sheets = (ROOT / "nexus_ui" / "sheets.py").read_text(encoding="utf-8")

    def test_no_fixed_ratio_dialogs_left(self):
        for path in (ROOT / "nexus_ui").glob("*.py"):
            text = path.read_text(encoding="utf-8")
            for ratio in ("(0.88, 0.4)", "(0.92, 0.75)", "(0.9, 0.55)", "(0.88, 0.42)"):
                self.assertNotIn(ratio, text, path.name)

    def test_sheet_buttons_are_48dp_with_primary_kind(self):
        block = self.kv.split("<SheetButton@Button>:")[1].split("\n<")[0]
        self.assertIn("height: dp(48)", block)
        self.assertIn('self.kind == "primary"', block)
        chip = self.kv.split("<SheetChip@Button>:")[1].split("\n<")[0]
        self.assertIn("dp(48)", chip)

    def test_sheets_fit_content(self):
        self.assertIn("def fit_popup_to_content", self.sheets)
        self.assertIn("content.height + title_h", self.sheets)
        self.assertIn("minimum_height", self.sheets)

    def test_menus_use_compact_sheets(self):
        for name in ("open_message_menu", "open_assistant_message_menu", "popup"):
            body = self.app.split("    def {}(".format(name))[1].split("\n    def ")[0]
            self.assertIn("open_sheet", body, name)
        memory = self.app.split("    def open_memory_manager(")[1].split("\n    def confirm_clear_history")[0]
        self.assertIn("Pamięć jest pusta", memory)
        self.assertIn("SheetEmptyIcon", memory)
        self.assertIn('add.kind = "primary"', memory)
        self.assertIn("fit_popup_to_content", memory)


if __name__ == "__main__":
    unittest.main()
