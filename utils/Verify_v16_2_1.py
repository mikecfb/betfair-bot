from __future__ import annotations

import json
import py_compile
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    ROOT / "Dashboards" / "executive_command_centre_v16_1.py",
    ROOT / "Engines" / "scanner_telemetry_v16_2_1.py",
    ROOT / "Engines" / "scanner_supervisor_v16_2.py",
]


def main() -> None:
    print("v16.2.1 verification starting...")
    for path in FILES:
        if not path.exists():
            raise SystemExit(f"Missing required file: {path}")
        py_compile.compile(str(path), doraise=True)
        print(f"OK syntax: {path.relative_to(ROOT)}")
    result = subprocess.run([sys.executable, str(ROOT / "Engines" / "scanner_telemetry_v16_2_1.py")], cwd=str(ROOT), capture_output=True, text=True, timeout=20)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        raise SystemExit("Scanner telemetry engine failed.")
    data = json.loads(result.stdout or "{}")
    print("OK scanner telemetry generated:")
    print(json.dumps({
        "scanner_running": data.get("scanner_running"),
        "scanner_health": data.get("scanner_health"),
        "markets_found": data.get("markets_found"),
        "runners_seen": data.get("runners_seen"),
        "candidates_found": data.get("candidates_found"),
        "last_scan_age_text": data.get("last_scan_age_text"),
    }, indent=2))
    print("v16.2.1 verification complete.")


if __name__ == "__main__":
    main()
