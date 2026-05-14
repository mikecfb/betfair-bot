from __future__ import annotations

import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PAYLOAD = ROOT / "_v16_3_1_payload"
DASHBOARD_SRC = PAYLOAD / "Dashboards" / "executive_command_centre_v16_1.py"
DASHBOARD_DST = ROOT / "Dashboards" / "executive_command_centre_v16_1.py"


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")


def main() -> None:
    print("Applying v16.3.1 Operator Log UX Repair...")
    if not DASHBOARD_SRC.exists():
        raise SystemExit(f"Missing payload file: {DASHBOARD_SRC}")
    if not (ROOT / "Dashboards").exists():
        raise SystemExit("Dashboards folder not found. Run this from C:\\Users\\mikec\\betfair-bot")

    if DASHBOARD_DST.exists():
        backup = DASHBOARD_DST.with_suffix(DASHBOARD_DST.suffix + f".pre_v16_3_1_log_ux_{stamp()}")
        shutil.copy2(DASHBOARD_DST, backup)
        print(f"Backup created: {backup.name}")

    shutil.copy2(DASHBOARD_SRC, DASHBOARD_DST)
    print("Updated: Dashboards\\executive_command_centre_v16_1.py")

    for folder in [ROOT / "Logs", ROOT / "Core" / "State", ROOT / "Exports"]:
        folder.mkdir(parents=True, exist_ok=True)

    print("v16.3.1 applied. Start the command centre and use the new Logs tab.")


if __name__ == "__main__":
    main()
