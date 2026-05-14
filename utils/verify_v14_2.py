from __future__ import annotations

import importlib.util
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REQUIRED = [
    ROOT / "betfair_edge_bot.py",
    ROOT / "Engines" / "regional_collection_mode_v14_2.py",
    ROOT / "Dashboards" / "regional_collection_dashboard_v14_2.py",
    ROOT / "Launchers" / "research" / "run_v14_2_regional_collection_mode.bat",
    ROOT / "Launchers" / "dashboards" / "start_regional_collection_dashboard_v14_2.bat",
]


def ok(msg: str) -> None:
    print(f"[OK] {msg}")


def fail(msg: str) -> None:
    print(f"[FAIL] {msg}")
    raise SystemExit(1)


for path in REQUIRED:
    if not path.exists():
        fail(f"Missing {path}")
    ok(f"Found {path.relative_to(ROOT)}")

for script in [ROOT / "betfair_edge_bot.py", ROOT / "Engines" / "regional_collection_mode_v14_2.py", ROOT / "Dashboards" / "regional_collection_dashboard_v14_2.py"]:
    source = script.read_text(encoding="utf-8")
    try:
        compile(source, str(script), "exec")
    except SyntaxError as exc:
        fail(f"Syntax error in {script.name}: {exc}")
    ok(f"Syntax check passed: {script.name}")

bot_text = (ROOT / "betfair_edge_bot.py").read_text(encoding="utf-8")
if "PAPER_TRADE_ENABLED_REGIONS = {\"UK_IE\"}" not in bot_text:
    fail("AUS paper trading safety line not found or changed")
ok("AUS paper trading remains disabled in scanner")

if "build_regional_collection_outputs" not in bot_text:
    fail("Scanner is not wired to regional collection engine")
ok("Scanner is wired to v14.2 regional collection output builder")

try:
    from Engines.regional_collection_mode_v14_2 import connect, ensure_schema, write_exports
except Exception as exc:
    fail(f"Could not import v14.2 engine: {exc}")
ok("v14.2 engine import passed")

print("\nVerification complete. v14.2 files are installed. Humanity survives another patch.")
