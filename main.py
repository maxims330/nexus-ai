"""NEXUS AI entry point — loads split implementation modules."""
from pathlib import Path

_base = Path(__file__).resolve().parent
_src = "".join(
    (_base / name).read_text(encoding="utf-8")
    for name in ("nexus_app_p1.py", "nexus_app_p2.py", "nexus_app_p3.py")
)
exec(compile(_src, "nexus_app_impl.py", "exec"))
