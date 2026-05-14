from __future__ import annotations
import py_compile
from pathlib import Path
ROOT = Path(__file__).resolve().parent
files = [
    ROOT / "Dashboards" / "executive_command_centre_v16_0.py",
]
print("v16.0.2 verification starting...")
for p in files:
    if not p.exists():
        raise SystemExit(f"Missing required file: {p}")
    py_compile.compile(str(p), doraise=True)
    print(f"OK syntax: {p.relative_to(ROOT)}")
print("v16.0.2 verification complete. Command Centre dashboard file is present and valid.")
