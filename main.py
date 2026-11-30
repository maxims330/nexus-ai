"""NEXUS AI entry point — loads split implementation modules."""
from pathlib import Path

_base = Path(__file__).resolve().parent
_names = (
    "nexus_app_p1.py",
    "n_rest_1.py",
    "n_rest_2.py",
    "n_rest_3.py",
    "n_rest_4.py",
    "n_rest_5.py",
    "n_rest_6.py",
    "n_rest_7.py",
    "n_rest_8.py",
    "n_rest_9.py",
)
_src = "".join((_base / name).read_text(encoding="utf-8") for name in _names)
exec(compile(_src, "nexus_app_impl.py", "exec"))
