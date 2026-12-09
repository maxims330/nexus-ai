import ast
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TestStartupImportContracts(unittest.TestCase):
    def test_attachment_action_imports_are_defined(self):
        actions = ast.parse(
            (ROOT / "nexus_ui" / "attachment_actions.py").read_text(encoding="utf-8")
        )
        attachments = ast.parse(
            (ROOT / "nexus_ui" / "attachments.py").read_text(encoding="utf-8")
        )

        imported = set()
        for node in ast.walk(actions):
            if isinstance(node, ast.ImportFrom) and node.module == "nexus_ui.attachments":
                imported.update(alias.name for alias in node.names)

        defined = {
            node.name
            for node in attachments.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        }
        missing = sorted(imported - defined)
        self.assertEqual(
            missing,
            [],
            "attachment_actions imports missing symbols from attachments.py: "
            + ", ".join(missing),
        )

    def test_main_entrypoint_imports_all_application_modules(self):
        source = (ROOT / "main.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        imports = {
            node.module
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom) and node.module
        }
        self.assertIn("nexus_ui.app", imports)
        self.assertIn("nexus_ui.attachment_actions", imports)
        self.assertIn("nexus_ui.runtime_fixes", imports)


if __name__ == "__main__":
    unittest.main()
