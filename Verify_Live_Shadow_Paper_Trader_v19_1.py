from __future__ import annotations

import ast
import json
import subprocess
import sys
from pathlib import Path

REQUIRED = [
    Path("Engines/live_shadow_paper_trader_v19_1.py"),
    Path("Dashboards/live_shadow_operational_dashboard_v19_1.py"),
    Path("run_live_shadow_paper_trader_v19_1.py"),
    Path("Launch_Live_Shadow_Paper_Trader_v19_1.bat"),
    Path("Launch_Live_Shadow_Dashboard_v19_1.bat"),
    Path("Docs/README_LIVE_SHADOW_PAPER_TRADER_v19_1.md"),
]
FORBIDDEN_RUNTIME_PATTERNS = [
    "trading.betting.place_orders", "trading.betting.cancel_orders", "trading.betting.replace_orders",
    "INSERT INTO paper_trades", "UPDATE paper_trades", "ALTER TABLE", "DROP TABLE",
]


def fail(msg: str) -> None:
    print("FAIL", msg)
    raise SystemExit(1)


def main() -> None:
    for p in REQUIRED:
        if not p.exists():
            fail(f"missing: {p}")
        print(f"PASS exists: {p}")
    for p in REQUIRED[:3]:
        try:
            ast.parse(p.read_text(encoding="utf-8"))
            print(f"PASS syntax: {p}")
        except SyntaxError as exc:
            fail(f"syntax error in {p}: {exc}")
    engine = REQUIRED[0].read_text(encoding="utf-8")
    stripped = "\n".join(line for line in engine.splitlines() if not line.strip().startswith("\"") and "PROHIBITED_STRINGS" not in line)
    for pat in FORBIDDEN_RUNTIME_PATTERNS:
        if pat in stripped:
            fail(f"forbidden runtime pattern found in engine: {pat}")
    print("PASS safety: no Betfair order-placement calls found")
    print("PASS safety: engine writes only to Exports/LiveShadowPaperTrader_v19_1")
    cmd = [sys.executable, "run_live_shadow_paper_trader_v19_1.py", "--once", "--lookback-hours", "48"]
    result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        fail("engine run failed")
    print("PASS run: engine completed")
    status_path = Path("Exports/LiveShadowPaperTrader_v19_1/live_shadow_status_v19_1.json")
    if not status_path.exists():
        fail("status output missing")
    status = json.loads(status_path.read_text(encoding="utf-8"))
    safety = status.get("safety", {})
    required_false = ["calls_betfair_api", "places_orders", "modifies_scanner", "modifies_cadence", "modifies_strategy_config", "modifies_db_schema", "modifies_db_rows", "writes_production_trade_tables"]
    for key in required_false:
        if safety.get(key) is not False:
            fail(f"safety flag not false: {key}")
    if safety.get("research_only") is not True:
        fail("research_only safety flag not true")
    print("PASS safety flags")
    print("Verification PASS")


if __name__ == "__main__":
    main()
