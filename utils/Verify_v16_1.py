from __future__ import annotations
import py_compile
import subprocess
import sys
from pathlib import Path
ROOT = Path(__file__).resolve().parent
files = [
    ROOT / "Dashboards" / "executive_command_centre_v16_1.py",
]
print("v16.1 verification starting...")
for p in files:
    if not p.exists():
        raise SystemExit(f"Missing required file: {p}")
    py_compile.compile(str(p), doraise=True)
    print(f"OK syntax: {p.relative_to(ROOT)}")
# quick import test through streamlit is not used because it tries to own runtime; py_compile is the safe static test.
print("v16.1 verification complete. Command Centre dashboard is present and syntax-valid.")
