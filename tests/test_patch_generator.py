import unittest

from nexus_ghost.patch_generator import generate_patch_for_plan, describe_limitation


class PatchGeneratorTests(unittest.TestCase):
    def test_returns_none_and_limitation(self):
        patch = generate_patch_for_plan({}, {})
        self.assertIsNone(patch)
        desc = describe_limitation()
        self.assertIn("nie generuje", desc.lower())
        self.assertIn("patch", desc.lower())
