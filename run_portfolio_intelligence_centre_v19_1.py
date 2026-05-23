# run_portfolio_intelligence_centre_v19_1.py
# Launch helper for Portfolio Intelligence Centre v19.1

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
DASHBOARD = ROOT / "Dashboards" / "portfolio_intelligence_centre_v19_1.py"


def main() -> int:
    if not DASHBOARD.exists():
        print(f"Dashboard not found: {DASHBOARD}")
        return 1
    cmd = [
        sys.executable,
        "-m",
        "streamlit",
        "run",
        str(DASHBOARD),
        "--server.port",
        "8521",
        "--server.address",
        "127.0.0.1",
    ]
    print("Launching Portfolio Intelligence Centre v19.1...")
    print("URL: http://localhost:8521")
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
