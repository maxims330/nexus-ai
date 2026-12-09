"""Regression: Ghost Hand / DEV must call NexusCore.answer with a real signature."""

from __future__ import annotations

import asyncio
import unittest


class PreferredModelKwargRegressionTests(unittest.TestCase):
    def test_diagnose_plan_does_not_pass_preferred_model(self):
        from nexus_ghost.patch_generator import diagnose_plan

        class Core:
            async def answer(
                self,
                question,
                *,
                context="",
                instructions="",
                quality="fast",
                cancel_event=None,
            ):
                if "preferred_model" in (context, instructions):
                    raise AssertionError("unexpected")
                return {"answer": "1) fakt\n2) dowód", "models_used": ["mock"]}

        report = asyncio.run(
            diagnose_plan(
                {"message_excerpt": "napraw crash"},
                {"logs": "x"},
                core=Core(),
            )
        )
        self.assertIn("fakt", report.lower())
        self.assertNotIn("TypeError", report)

    def test_diagnose_plan_uses_quality_kwarg(self):
        from nexus_ghost.patch_generator import diagnose_plan

        called = {}

        class Core:
            async def answer(self, question, **kwargs):
                called.update(kwargs)
                if "preferred_model" in kwargs:
                    raise TypeError("preferred_model")
                return {"answer": "ok"}

        report = asyncio.run(diagnose_plan({"message_excerpt": "x"}, {}, core=Core()))
        self.assertEqual(report, "ok")
        self.assertIn("quality", called)
        self.assertNotIn("preferred_model", called)

    def test_gateway_ask_uses_quality_not_preferred_model(self):
        from nexus_dev.gateway import ModelGateway

        called = {}

        class Core:
            async def answer(self, question, **kwargs):
                called.update(kwargs)
                if "preferred_model" in kwargs:
                    raise TypeError("preferred_model")
                return {"answer": "patch ok", "models_used": ["m"]}

        gateway = ModelGateway(Core())
        result = asyncio.run(gateway.ask("prompt"))
        self.assertEqual(result.status, "ok")
        self.assertNotIn("preferred_model", called)
        self.assertEqual(called.get("quality"), "fast")


if __name__ == "__main__":
    unittest.main()
