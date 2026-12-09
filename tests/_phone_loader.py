"""Load main's previous phone client (phone/main.py) without clashing with root main.py.

Root main.py is the shipped app (nexus_ui) since 0.4.1; phone/ stays in the repo
and its tests keep guarding that code. A plain ``import main`` would pick up
whichever ``main`` was imported first, so load phone/main.py by path.
"""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PHONE = ROOT / "phone"
_NAME = "nexus_phone_main"


def load_phone_main():
    if _NAME in sys.modules:
        return sys.modules[_NAME]
    if str(PHONE) not in sys.path:
        sys.path.insert(0, str(PHONE))
    spec = importlib.util.spec_from_file_location(_NAME, PHONE / "main.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[_NAME] = module
    try:
        spec.loader.exec_module(module)
    except Exception:
        sys.modules.pop(_NAME, None)
        raise
    return module
