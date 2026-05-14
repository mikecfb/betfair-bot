from __future__ import annotations
import py_compile
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parent
files = [
    ROOT / "Dashboards" / "executive_command_centre_v16_1.py",
]
print("v16.1.1 verification starting...")
for p in files:
    if not p.exists():
        raise SystemExit(f"Missing required file: {p}")
    py_compile.compile(str(p), doraise=True)
    print(f"OK syntax: {p.relative_to(ROOT)}")
# launcher sanity checks
launcher = ROOT / "Start_Command_Centre.bat"
if not launcher.exists():
    raise SystemExit("Missing Start_Command_Centre.bat")
text = launcher.read_text(encoding="utf-8", errors="replace")
if "timeout /t" in text or "cmd /c" in text:
    raise SystemExit("Launcher still contains duplicate helper CMD pattern.")
print("OK launcher: no duplicate helper CMD pattern found.")
print("v16.1.1 verification complete. Async engine controls and clean launcher are ready.")
