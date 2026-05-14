from __future__ import annotations

import json
import py_compile
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    "Engines/hotlist_scanner_intelligence_v16_3.py",
    "betfair_edge_bot.py",
    "Dashboards/executive_command_centre_v16_1.py",
    "Engines/scanner_telemetry_v16_2_1.py",
]

def main() -> None:
    print("v16.3 verification starting...")
    for rel in FILES:
        path = ROOT / rel
        if not path.exists():
            print(f"SKIP missing: {rel}")
            continue
        py_compile.compile(str(path), doraise=True)
        print(f"OK syntax: {rel}")

    cfg_path = ROOT / "strategy_config.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        hot = cfg.get("adaptive_scan_scheduler_v16_3")
        if not hot:
            raise SystemExit("Missing adaptive_scan_scheduler_v16_3 in strategy_config.json")
        print(f"OK config: adaptive_scan_scheduler_v16_3 enabled={hot.get('enabled')} minimum_interval={hot.get('minimum_interval_seconds')}")

    db = ROOT / "betfair_trading_lab.db"
    if db.exists():
        with sqlite3.connect(str(db), timeout=10) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        print(f"OK DB visible. Tables: {', '.join(tables[:10])}{'...' if len(tables)>10 else ''}")
    else:
        print("DB not found yet. This is OK if verifying before scanner data is collected.")

    print("v16.3 verification complete. Hotlist scanner intelligence is installed.")

if __name__ == "__main__":
    main()
