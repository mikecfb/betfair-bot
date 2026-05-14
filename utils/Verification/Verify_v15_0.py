from __future__ import annotations

import json
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    ROOT / "Engines" / "schema_registry_v15_0.py",
    ROOT / "Engines" / "project_structure_guard_v15_0.py",
    ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py",
    ROOT / "Dashboards" / "structure_guard_dashboard_v15_0.py",
]


def run(cmd):
    result = subprocess.run(cmd, cwd=str(ROOT), capture_output=True, text=True)
    if result.stdout:
        print(result.stdout)
    if result.stderr:
        print(result.stderr)
    if result.returncode != 0:
        raise SystemExit(result.returncode)


def main():
    print("v15.0 verification starting...")
    for f in FILES:
        if not f.exists():
            raise SystemExit(f"Missing required file: {f}")
        py_compile.compile(str(f), doraise=True)
        print("OK syntax:", f.relative_to(ROOT))

    print("Running structure guard audit...")
    run([sys.executable, str(ROOT / "Engines" / "project_structure_guard_v15_0.py")])

    print("Running paper visibility bridge with v15 schema normaliser...")
    run([sys.executable, str(ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py")])

    status_path = ROOT / "Exports" / "paper_trade_visibility_status_v14_9.json"
    if status_path.exists():
        status = json.loads(status_path.read_text(encoding="utf-8"))
        print("Paper visibility rows:", status.get("detail_rows"))
        print("Schema registry active:", status.get("schema_registry_active"))
    print("v15.0 verification complete. Structure guard and schema protection are ready.")


if __name__ == "__main__":
    main()
