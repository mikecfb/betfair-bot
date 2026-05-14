from __future__ import annotations

import importlib.util
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    ROOT / "betfair_edge_bot.py",
    ROOT / "Dashboards" / "executive_command_centre_v16_5.py",
    ROOT / "Engines" / "behavioural_watchlist_v16_5.py",
    ROOT / "Engines" / "hotlist_scanner_intelligence_v16_3.py",
    ROOT / "Engines" / "trade_settlement_supervisor_v16_4.py",
    ROOT / "Engines" / "api_compliance_guard_v14_7.py",
    ROOT / "Engines" / "scanner_supervisor_v16_2.py",
    ROOT / "Engines" / "scanner_telemetry_v16_2_1.py",
]

required = [
    ROOT / "strategy_config.json",
    ROOT / "Dashboards" / "executive_command_centre_v16_5.py",
    ROOT / "Engines" / "behavioural_watchlist_v16_5.py",
]

errors = []
print("Betfair v16.5 verification")
print("Root:", ROOT)
for path in required:
    if not path.exists():
        errors.append(f"MISSING required file: {path}")

for path in FILES:
    if not path.exists():
        errors.append(f"MISSING python file: {path}")
        continue
    try:
        py_compile.compile(str(path), doraise=True)
        print("OK syntax:", path.relative_to(ROOT))
    except Exception as exc:
        errors.append(f"SYNTAX ERROR {path}: {exc}")

# Optional runtime smoke test for the new watchlist module. It should handle a missing DB cleanly.
try:
    engines = ROOT / "Engines"
    if str(engines) not in sys.path:
        sys.path.insert(0, str(engines))
    spec = importlib.util.spec_from_file_location("behavioural_watchlist_v16_5", engines / "behavioural_watchlist_v16_5.py")
    if spec and spec.loader:
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        status = mod.run_watchlist()
        print("OK watchlist smoke test:", status.get("status"))
except Exception as exc:
    errors.append(f"WATCHLIST SMOKE TEST ERROR: {exc}")

if errors:
    print("\nFAILED")
    for e in errors:
        print("-", e)
    raise SystemExit(1)
print("\nPASSED v16.5 verification")
