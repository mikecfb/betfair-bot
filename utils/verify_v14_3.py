from __future__ import annotations

import importlib.util
import json
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "Engines" / "behavioural_replay_archetype_engine_v14_3.py"
DASH = ROOT / "Dashboards" / "behavioural_archetype_dashboard_v14_3.py"
DB = ROOT / "betfair_trading_lab.db"
EXPECTED = [
    ROOT / "behavioural_archetype_replay_detail_v14_3.csv",
    ROOT / "behavioural_archetype_replay_summary_v14_3.csv",
    ROOT / "behavioural_archetype_time_window_summary_v14_3.csv",
    ROOT / "behavioural_market_regime_summary_v14_3.csv",
    ROOT / "behavioural_archetype_recommendations_v14_3.json",
]


def main() -> int:
    print("Betfair Research Platform v14.3 verification")
    ok = True
    for p in [ENGINE, DASH]:
        if not p.exists():
            print(f"MISSING: {p}")
            ok = False
        else:
            py_compile.compile(str(p), doraise=True)
            print(f"Syntax OK: {p.name}")
    if not DB.exists():
        print(f"MISSING DB: {DB}")
        return 1

    spec = importlib.util.spec_from_file_location("v143_engine", ENGINE)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    result = mod.run(region="UK_IE", limit=75)
    print(json.dumps(result, indent=2))

    for p in EXPECTED:
        if not p.exists() or p.stat().st_size == 0:
            print(f"OUTPUT PROBLEM: {p.name}")
            ok = False
        else:
            print(f"Output OK: {p.name} ({p.stat().st_size} bytes)")
    print("Verification complete." if ok else "Verification found problems.")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
