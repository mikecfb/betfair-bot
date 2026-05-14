from __future__ import annotations

import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py",
    ROOT / "Engines" / "platform_orchestrator_v14_9.py",
    ROOT / "Dashboards" / "platform_control_dashboard_v14_9.py",
    ROOT / "Dashboards" / "paper_sessions_dashboard.py",
]


def main() -> None:
    print("v14.9 verification starting...")
    for path in FILES:
        if not path.exists():
            raise SystemExit(f"Missing required file: {path}")
        py_compile.compile(str(path), doraise=True)
        print(f"OK syntax: {path.relative_to(ROOT)}")

    bridge = ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py"
    result = subprocess.run([sys.executable, str(bridge)], cwd=str(ROOT), capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise SystemExit("Paper visibility bridge failed.")
    print("OK paper visibility bridge generated outputs.")

    orch = ROOT / "Engines" / "platform_orchestrator_v14_9.py"
    result = subprocess.run([sys.executable, str(orch)], cwd=str(ROOT), capture_output=True, text=True)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise SystemExit("Platform orchestrator status failed.")
    print("OK platform orchestrator status generated.")
    print("v14.9 verification complete. Research-only platform control and paper visibility repair are ready.")


if __name__ == "__main__":
    main()
