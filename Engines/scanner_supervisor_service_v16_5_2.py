from __future__ import annotations

"""v16.5.2 standalone scanner supervisor service.

Runs scanner supervision outside Streamlit so dashboard reruns do not start/stop
scanner processes. Research/paper-only. No order placement.
"""

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
LOGS = ROOT / "Logs"
EXPORTS = ROOT / "Exports"
STATE_DIR = ROOT / "Core" / "State"
for p in (LOGS, EXPORTS, STATE_DIR):
    p.mkdir(parents=True, exist_ok=True)

SERVICE_STATUS = EXPORTS / "scanner_supervisor_service_v16_5_2.json"
SERVICE_LOG = LOGS / "scanner_supervisor_service_v16_5_2.log"

from Engines.scanner_supervisor_v16_2 import supervise_once, get_status  # noqa: E402
from Engines.scanner_telemetry_v16_2_1 import build_scanner_telemetry  # noqa: E402


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(msg: str) -> None:
    with SERVICE_LOG.open("a", encoding="utf-8") as f:
        f.write(f"{utc_now()} | {msg}\n")


def write_status(data: Dict[str, Any]) -> None:
    data = dict(data)
    data["generated_utc"] = utc_now()
    data["service"] = "scanner_supervisor_service_v16_5_2"
    SERVICE_STATUS.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def main() -> int:
    interval = 15
    log("SERVICE_STARTED")
    print("Betfair scanner supervisor service v16.5.2 running. Ctrl+C to stop.")
    try:
        while True:
            try:
                sup = supervise_once()
                tel = build_scanner_telemetry()
                write_status({"status": "RUNNING", "supervisor": sup, "telemetry": tel})
            except Exception as exc:
                log(f"SERVICE_LOOP_ERROR {exc}")
                write_status({"status": "ERROR", "error": str(exc)})
            time.sleep(interval)
    except KeyboardInterrupt:
        log("SERVICE_STOPPED_BY_KEYBOARD")
        write_status({"status": "STOPPED_BY_KEYBOARD", "supervisor_status": get_status()})
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
