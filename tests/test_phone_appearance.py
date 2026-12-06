"""Theme store and settings migration for the phone client. No Kivy."""
import json
import tempfile
import unittest
from pathlib import Path

from phone.appearance import (
    THEMES,
    attach_active_conversation,
    contrast_ratio,
    appearance_summary,
    brand_hex,
    default_settings,
    describe_capabilities,
    dump_settings,
    kept_message,
    load_settings_file,
    migrate_settings,
    on_accent_color,
    parse_capabilities,
    preference_fields,
    resolve_appearance,
)

ROOT = Path(__file__).resolve().parents[1]

# Shape of GET /capabilities on the current NEXUS CORE build (no model picker).
CURRENT_CAPABILITIES = {
    "chat": True,
    "nexus_core": True,
    "multi_model_synthesis": True,
    "local_instant_brain": True,
    "local_instant_note": "Czas, data i matematyka lokalnie.",
    "ghost_hand": False,
    "ghost_hand_note": "Ghost Hand nie jest częścią tego wydania.",
    "stream": True,
    "streaming_note": "POST /chat/stream wysyła SSE.",
    "provenance": True,
}

LEGACY = {
    "assistant_name": "Aria",
    "personality": "Krótko i rzeczowo",
    "custom_instructions": "Mów po polsku.",
    "api_url": "https://nexus.example.com",
    "api_key": "secret-token",
    "active_conversation_id": "abc123",
}


class SettingsMigrationTests(unittest.TestCase):
    def test_legacy_file_keeps_connection_and_gains_defaults(self):
        migrated = migrate_settings(dict(LEGACY))
        for key, value in LEGACY.items():
            self.assertEqual(migrated[key], value)
        self.assertEqual(migrated["theme_id"], "noir")
        self.assertEqual(migrated["accent_id"], "theme")
        self.assertEqual(migrated["bubble_style"], "rounded")
        self.assertEqual(migrated["font_scale"], "normal")
        self.assertEqual(migrated["density"], "comfortable")
        self.assertEqual(migrated["background"], "none")
        self.assertEqual(migrated["preferred_mode"], "auto")
        self.assertEqual(migrated["preferred_model"], "")
        self.assertEqual(LEGACY["api_key"], "secret-token")

    def test_migrate_does_not_mutate_input(self):
        raw = dict(LEGACY)
        migrate_settings(raw)
        self.assertEqual(set(raw), set(LEGACY))

    def test_migrate_is_idempotent(self):
        once = migrate_settings(dict(LEGACY))
        twice = migrate_settings(once)
        self.assertEqual(once, twice)

    def test_invalid_appearance_falls_back(self):
        migrated = migrate_settings({
            "theme_id": "hotpink",
            "accent_id": "nope",
            "bubble_style": "square",
            "font_scale": 12,
            "density": None,
            "background": "stars",
            "api_url": "https://keep.me",
        })
        self.assertEqual(migrated["theme_id"], "noir")
        self.assertEqual(migrated["accent_id"], "theme")
        self.assertEqual(migrated["bubble_style"], "rounded")
        self.assertEqual(migrated["font_scale"], "normal")
        self.assertEqual(migrated["density"], "comfortable")
        self.assertEqual(migrated["background"], "none")
        self.assertEqual(migrated["api_url"], "https://keep.me")

    def test_unknown_keys_survive(self):
        migrated = migrate_settings({"future_flag": True, "api_key": "k"})
        self.assertTrue(migrated["future_flag"])
        self.assertEqual(migrated["api_key"], "k")

    def test_non_dict_input_is_defaults(self):
        for raw in (None, [], "settings", 3):
            self.assertEqual(migrate_settings(raw), default_settings())

    def test_empty_name_and_url_use_defaults(self):
        migrated = migrate_settings({"assistant_name": "   ", "api_url": ""})
        self.assertEqual(migrated["assistant_name"], "NEXUS")
        self.assertEqual(migrated["api_url"], default_settings()["api_url"])

    def test_corrupt_file_is_not_rewritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text("{not json", encoding="utf-8")
            loaded, rewrite = load_settings_file(path)
            self.assertEqual(loaded, default_settings())
            self.assertFalse(rewrite)
            self.assertEqual(path.read_text(encoding="utf-8"), "{not json")

    def test_legacy_file_roundtrip_preserves_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps(LEGACY), encoding="utf-8")
            loaded, rewrite = load_settings_file(path)
            self.assertTrue(rewrite)
            self.assertEqual(loaded["api_key"], "secret-token")
            self.assertEqual(loaded["api_url"], "https://nexus.example.com")
            path.write_text(dump_settings(loaded), encoding="utf-8")
            again, rewrite_again = load_settings_file(path)
            self.assertFalse(rewrite_again)
            self.assertEqual(again["api_key"], "secret-token")
            self.assertEqual(again["active_conversation_id"], "abc123")
            self.assertEqual(again["theme_id"], "noir")

    def test_missing_file_does_not_request_rewrite(self):
        loaded, rewrite = load_settings_file("/tmp/nexus-missing-settings-1576.json")
        self.assertFalse(rewrite)
        self.assertEqual(loaded["assistant_name"], "NEXUS")


class ThemeResolveTests(unittest.TestCase):
    def test_default_is_noir_brand(self):
        view = resolve_appearance({})
        self.assertEqual(view["theme_id"], "noir")
        self.assertEqual(view["accent"], THEMES["noir"]["accent"])
        self.assertEqual(view["bg"], THEMES["noir"]["bg"])
        self.assertEqual(brand_hex(), "#0B0A10")
        spec = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        self.assertIn("android.presplash_color = #0B0A10", spec)
        self.assertGreaterEqual(contrast_ratio(view["text"], view["bg"]), 4.5)
        self.assertGreaterEqual(contrast_ratio(view["user_text"], view["user"]), 4.5)
        self.assertGreaterEqual(contrast_ratio(view["accent_text"], view["accent"]), 4.5)
        self.assertGreaterEqual(contrast_ratio(view["muted"], view["bg"]), 4.5)

    def test_explicit_crimson_is_kept(self):
        migrated = migrate_settings({"theme_id": "crimson", "api_url": "https://keep.me"})
        self.assertEqual(migrated["theme_id"], "crimson")
        self.assertEqual(migrated["api_url"], "https://keep.me")

    def test_accent_override_keeps_surfaces(self):
        view = resolve_appearance({"theme_id": "light", "accent_id": "teal"})
        self.assertEqual(view["bg"], THEMES["light"]["bg"])
        self.assertEqual(view["text"], THEMES["light"]["text"])
        self.assertNotEqual(view["accent"], THEMES["light"]["accent"])

    def test_light_text_is_darker_than_background(self):
        view = resolve_appearance({"theme_id": "light"})
        self.assertLess(sum(view["text"][:3]), sum(view["bg"][:3]))

    def test_amoled_background_is_black(self):
        view = resolve_appearance({"theme_id": "amoled"})
        self.assertEqual(view["bg"], (0.0, 0.0, 0.0, 1.0))

    def test_metrics_follow_ids(self):
        view = resolve_appearance({
            "bubble_style": "pill",
            "font_scale": "xlarge",
            "density": "compact",
            "background": "glow",
        })
        self.assertEqual(view["bubble_radius"], 28)
        self.assertAlmostEqual(view["font_scale"], 1.32)
        self.assertAlmostEqual(view["density"], 0.86)
        self.assertEqual(view["background"], "glow")
        self.assertIn("Pigułka", appearance_summary({
            "bubble_style": "pill",
            "theme_id": "lagoon",
        }))

    def test_gold_accent_uses_dark_label(self):
        view = resolve_appearance({"accent_id": "gold"})
        self.assertLess(view["accent_text"][0], 0.3)
        self.assertGreater(on_accent_color((0.1, 0.1, 0.4, 1))[0], 0.9)


class CapabilitiesTests(unittest.TestCase):
    def test_current_server_has_no_model_picker(self):
        parsed = parse_capabilities(CURRENT_CAPABILITIES)
        self.assertTrue(parsed["ok"])
        self.assertFalse(parsed["choice"])
        self.assertTrue(parsed["multi_model"])
        self.assertTrue(parsed["stream"])
        self.assertTrue(parsed["local_instant"])
        self.assertTrue(parsed["provenance"])
        self.assertFalse(parsed["ghost_hand"])
        self.assertEqual(preference_fields({"preferred_model": "groq"}, parsed), {})
        text = "\n".join(describe_capabilities(parsed))
        self.assertIn("Local Instant Brain", text)
        self.assertIn("via", text)
        self.assertIn("nie udostępnia", text)

    def test_model_list_enables_preference_payload(self):
        parsed = parse_capabilities({
            "models": [{"id": "groq-oss", "label": "Groq"}, "cloudflare"],
            "modes": ["auto", "fast"],
        })
        self.assertTrue(parsed["choice"])
        self.assertEqual(parsed["models"][0]["id"], "groq-oss")
        fields = preference_fields(
            {"preferred_mode": "fast", "preferred_model": "groq-oss"},
            parsed,
        )
        self.assertEqual(fields["preferred_mode"], "fast")
        self.assertEqual(fields["preferred_model"], "groq-oss")
        self.assertEqual(
            preference_fields({"preferred_mode": "auto", "preferred_model": ""}, parsed),
            {},
        )
        self.assertNotIn(
            "preferred_model",
            preference_fields({"preferred_model": "paid-model"}, parsed),
        )

    def test_garbage_payload_degrades(self):
        parsed = parse_capabilities(["nope"])
        self.assertFalse(parsed["ok"])
        self.assertFalse(parsed["choice"])
        self.assertEqual(preference_fields(default_settings(), None), {})

    def test_nested_capabilities_object(self):
        parsed = parse_capabilities({
            "capabilities": {"supports_model_choice": True, "models": ["alpha"]},
        })
        self.assertTrue(parsed["choice"])
        self.assertEqual(parsed["models"][0]["label"], "alpha")


class ActiveConversationTests(unittest.TestCase):
    def test_live_object_is_what_gets_saved(self):
        stored = {"id": "abc", "messages": []}
        live = {"id": "abc", "messages": [{"role": "user", "content": "cześć"}]}
        attached = attach_active_conversation([stored, {"id": "other"}], live)
        self.assertIs(attached[0], live)
        self.assertEqual(attached[1]["id"], "other")

    def test_missing_active_is_inserted(self):
        live = {"id": "new", "messages": [{"role": "assistant", "content": "8"}]}
        attached = attach_active_conversation([], live)
        self.assertEqual(attached[0]["messages"][0]["content"], "8")


class ProvenanceKeepTests(unittest.TestCase):
    def test_provenance_survives_message_filter(self):
        message = {
            "role": "assistant",
            "content": "8",
            "provenance": "via local:instant · 0 quota",
        }
        kept = kept_message(message)
        self.assertEqual(kept["provenance"], "via local:instant · 0 quota")
        self.assertIsNone(kept_message({"role": "system", "content": "x"}))
        self.assertIsNone(kept_message({"role": "user", "content": 1}))


if __name__ == "__main__":
    unittest.main()
