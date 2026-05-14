from __future__ import annotations

import json
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    ROOT / "Engines" / "engine_process_manager_v16.py",
    ROOT / "Engines" / "paper_trade_monitor_v16.py",
    ROOT / "Dashboards" / "executive_command_centre_v16.py",
]


def main() -> None:
    print("v16.0 Executive Command Centre verification starting...")
    for path in FILES:
        if not path.exists():
            raise SystemExit(f"Missing required file: {path}")
        py_compile.compile(str(path), doraise=True)
        print(f"OK syntax: {path.relative_to(ROOT)}")

    proc = subprocess.run([sys.executable, str(ROOT / "Engines" / "paper_trade_monitor_v16.py")], cwd=str(ROOT), capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit("Paper trade monitor failed.")
    print("OK paper trade monitor generated outputs.")

    proc = subprocess.run([sys.executable, str(ROOT / "Engines" / "engine_process_manager_v16.py")], cwd=str(ROOT), capture_output=True, text=True)
    if proc.returncode != 0:
        print(proc.stdout)
        print(proc.stderr)
        raise SystemExit("Engine process manager failed.")
    print("OK engine process status generated.")

    status_path = ROOT / "Exports" / "paper_trades_status_v16.json"
    if status_path.exists():
        status = json.loads(status_path.read_text(encoding="utf-8"))
        print("Open trade rows:", status.get("open_trade_rows"))
        print("Closed/simulated rows:", status.get("closed_trade_rows"))
    print("v16.0 verification complete. Executive command centre is ready.")


if __name__ == "__main__":
    main()
