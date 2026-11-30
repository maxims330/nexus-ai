"""NEXUS AI entry point — assembles the packaged text fragments into one module."""
from pathlib import Path

_base = Path(__file__).resolve().parent
_names = (
    "nexus_app_p1.txt",
    "n_rest_1.txt",
    "n_rest_2.txt",
    "n_rest_3.txt",
    "n_rest_4.txt",
    "n_rest_5.txt",
    "n_rest_6.txt",
    "n_rest_7.txt",
    "n_rest_8.txt",
    "n_rest_9.txt",
)
_missing = [name for name in _names if not (_base / name).is_file()]
if _missing:
    raise RuntimeError("Brak plików NEXUS: " + ", ".join(_missing))
_src = "".join((_base / name).read_text(encoding="utf-8") for name in _names)
exec(compile(_src, "nexus_app_impl.py", "exec"))
