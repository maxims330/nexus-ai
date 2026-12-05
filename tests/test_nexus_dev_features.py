"""Testy Feature Buildera i warstwy modelu (bez sieci)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest

from nexus_dev.feature_builder import FeatureBuilder
from nexus_dev.gateway import ModelGateway, STATUS_REQUIRES_MODEL, extract_code_block
from nexus_dev.repair import RepairEngine
from nexus_dev.sandbox import ControlledWorkspace


class FakeCore:
    """Model atrapa zwracający z góry ustaloną odpowiedź."""

    def __init__(self, answer):
        self.answer_text = answer

    async def answer(self, question, **kwargs):
        return {"answer": self.answer_text, "models_used": ["fake-model"]}


class BrokenCore:
    async def answer(self, question, **kwargs):
        raise RuntimeError("provider down")


def test_extract_code_block_unwraps_fence():
    text = "```python\nx = 1\n```"
    assert extract_code_block(text) == "x = 1"


def test_extract_code_block_passthrough():
    assert extract_code_block("x = 1") == "x = 1"


@pytest.mark.asyncio
async def test_gateway_without_core_reports_requires_model():
    gateway = ModelGateway(None)
    result = await gateway.ask("cokolwiek")
    assert result.status == STATUS_REQUIRES_MODEL
    assert not result.ok


@pytest.mark.asyncio
async def test_gateway_surfaces_model_error():
    gateway = ModelGateway(BrokenCore())
    result = await gateway.ask("cokolwiek")
    assert result.status == "model_error"
    assert not result.ok


@pytest.mark.asyncio
async def test_feature_builder_without_model_never_invents_code(tmp_path):
    builder = FeatureBuilder(ModelGateway(None))
    plan = await builder.build("Dodaj system przypomnień")
    assert plan.status == "requires_model"
    assert plan.files == {}
    assert plan.error


@pytest.mark.asyncio
async def test_feature_builder_accepts_valid_feature():
    import json

    payload = {
        "title": "System przypomnień",
        "summary": "Pozwala ustawiać zadania",
        "dependencies": [],
        "integration_notes": "Podłączyć do nexus_ui/app.py",
        "files": {"nexus_core/reminders.py": "def due(items, now):\n    return [i for i in items if i <= now]\n"},
        "tests": {
            "tests/test_reminders.py": (
                "from nexus_core.reminders import due\n\n"
                "def test_due():\n    assert due([1, 5], 3) == [1]\n"
            )
        },
    }
    builder = FeatureBuilder(ModelGateway(FakeCore(json.dumps(payload))))
    plan = await builder.build("Dodaj przypomnienia")
    assert plan.status == "awaiting_approval"
    assert "nexus_core/reminders.py" in plan.files
    assert "tests/test_reminders.py" in plan.test_files


@pytest.mark.asyncio
async def test_feature_builder_rejects_feature_without_tests():
    import json

    payload = {
        "title": "Bez testów",
        "summary": "x",
        "files": {"nexus_core/x.py": "X = 1\n"},
        "tests": {},
    }
    builder = FeatureBuilder(ModelGateway(FakeCore(json.dumps(payload))))
    plan = await builder.build("Dodaj x")
    assert plan.status == "missing_tests"


@pytest.mark.asyncio
async def test_feature_builder_rejects_traversal_in_path():
    import json

    payload = {
        "title": "Zła ścieżka",
        "summary": "x",
        "files": {"../outside.py": "X = 1\n"},
        "tests": {"tests/test_x.py": "def test_x():\n    assert True\n"},
    }
    builder = FeatureBuilder(ModelGateway(FakeCore(json.dumps(payload))))
    plan = await builder.build("Dodaj x")
    assert plan.status == "invalid_model_output"


@pytest.mark.asyncio
async def test_repair_engine_without_model_reports_requires_model(tmp_path):
    engine = RepairEngine(ControlledWorkspace(tmp_path), ModelGateway(None))
    plan = await engine.propose_fix({"syntax_ok": True}, "mam błąd")
    assert plan.status == "requires_model"
    assert plan.proposed_files == {}


@pytest.mark.asyncio
async def test_repair_engine_produces_valid_plan():
    import json

    payload = {
        "root_cause": "Brak obsługi None",
        "rationale": "Dodano sprawdzenie",
        "files": {"nexus_core/fix.py": "def safe(v):\n    return v or 0\n"},
    }
    engine = RepairEngine(ControlledWorkspace(Path("/tmp/nexus-dev-test")), ModelGateway(FakeCore(json.dumps(payload))))
    plan = await engine.propose_fix({"syntax_ok": True}, "napraw")
    assert plan.status == "awaiting_approval"
    assert plan.validation.get("ok") is True
