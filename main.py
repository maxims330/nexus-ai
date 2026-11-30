"""NEXUS AI entry point — loads split implementation modules."""
from pathlib import Path

_base = Path(__file__).resolve().parent
_names = (
    "nexus_app_p1.py",
    "n2_1.py",
    "n2_2.py",
    "n3_1.py",
    "n3_2.py",
)
_src = "".join((_base / name).read_text(encoding="utf-8") for name in _names)
exec(compile(_src, "nexus_app_impl.py", "exec"))
