from __future__ import annotations

import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent

print("Applying v15.0 Platform Structure Foundation...")

files = [
    ROOT / "Engines" / "schema_registry_v15_0.py",
    ROOT / "Engines" / "project_structure_guard_v15_0.py",
    ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py",
    ROOT / "Dashboards" / "structure_guard_dashboard_v15_0.py",
]
for f in files:
    if not f.exists():
        raise FileNotFoundError(f"Missing required file: {f}")
    py_compile.compile(str(f), doraise=True)
    print("OK syntax:", f.relative_to(ROOT))

print("Installing structure policy and creating safe folders...")
subprocess.run([sys.executable, str(ROOT / "Engines" / "project_structure_guard_v15_0.py"), "--apply-safe-tidy"], cwd=str(ROOT), check=True)

print("Testing repaired paper visibility bridge...")
subprocess.run([sys.executable, str(ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py")], cwd=str(ROOT), check=True)

print("v15.0 structure foundation applied successfully.")
print("No core scanner files were moved. No live betting was added.")
