
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "Engines" / "adaptive_paper_strategy_backtest_v14_5.py"

REQUIRED_INPUT = ROOT / "behavioural_confidence_detail_v14_4.csv"
OUTPUTS = [
    ROOT / "adaptive_paper_strategy_backtest_detail_v14_5.csv",
    ROOT / "adaptive_paper_strategy_backtest_summary_v14_5.csv",
    ROOT / "adaptive_paper_strategy_policy_v14_5.csv",
    ROOT / "adaptive_paper_strategy_recommendations_v14_5.json",
]

def fail(msg: str) -> None:
    print(f"[FAIL] {msg}")
    raise SystemExit(1)

def ok(msg: str) -> None:
    print(f"[OK] {msg}")

def main() -> None:
    print("Betfair Research Platform v14.5 verifier")
    print(f"Root: {ROOT}")

    if not ENGINE.exists():
        fail(f"Missing engine: {ENGINE}")
    ok("Engine file present")

    if not REQUIRED_INPUT.exists():
        fail(f"Missing required input: {REQUIRED_INPUT.name}. Run v14.4 first or copy the v14.4 detail CSV into the project root.")
    ok(f"Input present: {REQUIRED_INPUT.name}")

    result = subprocess.run([sys.executable, str(ENGINE)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    if result.returncode != 0:
        print(result.stdout)
        print(result.stderr)
        fail("Engine returned an error")
    ok("Engine ran without crashing")
    print(result.stdout)

    for p in OUTPUTS:
        if not p.exists():
            fail(f"Missing expected output: {p.name}")
        ok(f"Output present: {p.name}")

    summary = pd.read_csv(ROOT / "adaptive_paper_strategy_backtest_summary_v14_5.csv")
    detail = pd.read_csv(ROOT / "adaptive_paper_strategy_backtest_detail_v14_5.csv")

    if summary.empty:
        fail("Summary CSV is empty")
    if detail.empty:
        fail("Detail CSV is empty")
    if "strategy_policy" not in summary.columns:
        fail("Summary missing strategy_policy column")
    if "sim_pnl" not in detail.columns:
        fail("Detail missing sim_pnl column")
    if "execution_enabled" not in detail.columns:
        fail("Detail missing execution_enabled safety column")
    if detail["execution_enabled"].astype(str).str.lower().eq("true").any():
        fail("Execution safety violation: execution_enabled True detected")
    if "aus_paper_trading_enabled" in detail.columns and detail["aus_paper_trading_enabled"].astype(str).str.lower().eq("true").any():
        fail("AUS safety violation: aus_paper_trading_enabled True detected")

    ok(f"Summary rows: {len(summary)}")
    ok(f"Detail rows: {len(detail)}")
    ok("Safety flags confirm research-only mode")
    print("\nBest policies by simulated P/L:")
    print(summary.sort_values("total_pnl", ascending=False).head(10).to_string(index=False))
    print("\nVERIFICATION PASSED")

if __name__ == "__main__":
    main()
