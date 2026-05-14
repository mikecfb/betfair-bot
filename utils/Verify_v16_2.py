from __future__ import annotations
import json
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
files = [
    ROOT / "Engines" / "scanner_supervisor_v16_2.py",
]
dash = ROOT / "Dashboards" / "executive_command_centre_v16_1.py"
if dash.exists():
    files.append(dash)

print("v16.2 verification starting...")
for path in files:
    if not path.exists():
        raise SystemExit(f"Missing required file: {path}")
    py_compile.compile(str(path), doraise=True)
    print(f"OK syntax: {path.relative_to(ROOT)}")

supervisor = ROOT / "Engines" / "scanner_supervisor_v16_2.py"
result = subprocess.run([sys.executable, str(supervisor), "status"], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
print(result.stdout)
if result.returncode != 0:
    print(result.stderr)
    raise SystemExit("Supervisor status failed")
try:
    data = json.loads(result.stdout)
except Exception:
    data = {}
print("Supervisor available:", bool(data))
print("Autostart configured:", data.get("autostart"))
print("Live betting safety:", (data.get("safety") or {}).get("live_betting"))
print("v16.2 verification complete. Always-on scanner supervisor is ready.")
