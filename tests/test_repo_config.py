import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


class RepoConfigTests(unittest.TestCase):
    def test_versions_match_and_android_sdk_is_pinned(self):
        spec = (ROOT / "buildozer.spec").read_text(encoding="utf-8")
        app = (ROOT / "backend" / "app.py").read_text(encoding="utf-8")
        # 0.4.1 = phone client (root main.py + nexus_ui); backend stays 0.4.0 until it changes.
        self.assertIn("version = 0.4.1", spec)
        self.assertIn('APP_VERSION = "0.4.0"', app)
        self.assertIn("pyjnius", spec)
        self.assertIn("tzdata", spec)
        self.assertIn("package.domain = app.nexusai", spec)
        self.assertIn("android.skip_update = True", spec)
        self.assertIn("source.exclude_dirs = backend,nexus_core,nexus_ghost,phone,tests,scripts,", spec)
        self.assertIn("_nexus_source", spec)
        workflow = (ROOT / ".github" / "workflows" / "build-apk.yml").read_text(encoding="utf-8")
        self.assertIn("build-tools;35.0.0", workflow)
        self.assertIn('python-version: "3.11"', workflow)
        self.assertNotIn("build-tools;38.0.0rc1", workflow)

    def test_tests_workflow_is_not_path_filtered(self):
        workflow = (ROOT / ".github" / "workflows" / "nexus-core-tests.yml").read_text(encoding="utf-8")
        self.assertNotIn("paths:", workflow)
        self.assertIn("pull_request:", workflow)
        self.assertIn("requirements-dev.txt", workflow)

    def test_render_blueprint_stays_free_and_lists_runtime_env(self):
        text = (ROOT / "render.yaml").read_text(encoding="utf-8")
        self.assertIn("plan: free", text)
        self.assertNotIn("OPENAI", text)
        for key in (
            "NEXUS_FREE_MODELS",
            "GROQ_API_KEY",
            "CLOUDFLARE_API_TOKEN",
            "OPENROUTER_API_KEY",
            "NEXUS_JUDGE_PROVIDER",
            "NEXUS_SOFT_DEADLINE_SECONDS",
            "NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS",
            "NEXUS_RACE_SIZE",
            "NEXUS_HEDGE_DELAY_SECONDS",
            "NEXUS_EXTRA_ANSWER_WAIT_SECONDS",
            "NEXUS_PROVIDER_COOLDOWN_SECONDS",
            "NEXUS_ANSWER_CACHE_TTL_SECONDS",
            "NEXUS_MAX_TOKENS",
            "NEXUS_API_KEY",
            "NEXUS_RATE_LIMIT_PER_MINUTE",
            "NEXUS_TRUST_PROXY",
        ):
            self.assertIn("key: {}".format(key), text)

        example = (ROOT / ".env.example").read_text(encoding="utf-8")
        for key in (
            "NEXUS_FREE_MODELS",
            "NEXUS_JUDGE_PROVIDER",
            "NEXUS_SOFT_DEADLINE_SECONDS",
            "NEXUS_MIN_ANSWERS_BEFORE_SYNTHESIS",
            "NEXUS_RACE_SIZE",
            "NEXUS_HEDGE_DELAY_SECONDS",
            "NEXUS_EXTRA_ANSWER_WAIT_SECONDS",
            "NEXUS_PROVIDER_COOLDOWN_SECONDS",
            "NEXUS_ANSWER_CACHE_TTL_SECONDS",
            "NEXUS_MAX_TOKENS",
            "GROQ_API_KEY",
            "CLOUDFLARE_API_TOKEN",
            "OPENROUTER_API_KEY",
            "NEXUS_API_KEY",
            "NEXUS_RATE_LIMIT_PER_MINUTE",
            "NEXUS_TRUST_PROXY",
        ):
            self.assertRegex(example, re.compile(r"^{}=".format(key), re.M))
        self.assertIn("groq-oss-20b", example)
        self.assertIn("cloudflare-mistral", example)
        self.assertIn("openrouter-free", example)
        self.assertIn("openrouter/free", example)
        self.assertIn("NEXUS_RACE_SIZE=2", example)
        self.assertIn("NEXUS_HEDGE_DELAY_SECONDS=1.2", example)
        self.assertNotIn("OPENAI_API_KEY", example)

    def test_stale_root_files_are_gone_and_readme_exists(self):
        self.assertTrue((ROOT / "README.md").is_file())
        self.assertFalse((ROOT / "package.json").exists())
        self.assertFalse((ROOT / "README.md.github" / "workflows" / "build-apk.yml").exists())
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("OPENAI_API_KEY", readme)

    def test_keep_warm_helper_and_optional_workflow_exist(self):
        script = ROOT / "scripts" / "keep_warm.sh"
        self.assertTrue(script.is_file())
        text = script.read_text(encoding="utf-8")
        self.assertIn("/health", text)
        self.assertIn("https://", text)
        self.assertIn("NEXUS_BACKEND_URL", text)

        workflow = (ROOT / ".github" / "workflows" / "keep-warm.yml").read_text(encoding="utf-8")
        self.assertIn("NEXUS_BACKEND_HEALTH_URL", workflow)
        self.assertIn("*/10 * * * *", workflow)
        self.assertIn("scripts/keep_warm.sh", workflow)
        deploy = (ROOT / "NEXUS_BACKEND_DEPLOY_PL.md").read_text(encoding="utf-8")
        self.assertIn("keep_warm.sh", deploy)


if __name__ == "__main__":
    unittest.main()
