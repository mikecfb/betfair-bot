from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "Engines" / "adaptive_live_paper_trader_v14_6.py"

REQUIRED = [
    "adaptive_live_paper_trades_v14_6.csv",
    "adaptive_live_paper_strategy_summary_v14_6.csv",
    "adaptive_live_paper_expectancy_by_archetype_v14_6.csv",
    "adaptive_live_paper_expectancy_by_regime_v14_6.csv",
    "adaptive_live_paper_exit_diagnostics_v14_6.csv",
    "adaptive_live_paper_recommendations_v14_6.json",
]


def fail(msg: str) -> None:
    print("VERIFY FAILED:", msg)
    sys.exit(1)


def load_engine():
    if not ENGINE.exists():
        fail(f"Missing engine: {ENGINE}")
    spec = importlib.util.spec_from_file_location("adaptive_live_paper_trader_v14_6", ENGINE)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def main() -> None:
    if not (ROOT / "behavioural_confidence_detail_v14_4.csv").exists():
        fail("Missing behavioural_confidence_detail_v14_4.csv. Run v14.4 or copy the file into the project root first.")
    mod = load_engine()
    outputs = mod.run(ROOT)
    for name in REQUIRED:
        if not (ROOT / name).exists():
            fail(f"Expected output was not created: {name}")
    summary = pd.read_csv(ROOT / "adaptive_live_paper_strategy_summary_v14_6.csv")
    trades = pd.read_csv(ROOT / "adaptive_live_paper_trades_v14_6.csv")
    if summary.empty:
        fail("Summary is empty")
    if "live_execution_enabled" not in summary.columns:
        fail("Safety column live_execution_enabled missing")
    if bool(summary["live_execution_enabled"].iloc[0]) is not False:
        fail("Live execution flag is not False")
    print("VERIFY PASSED: v14.6 adaptive live paper engine generated research-only paper outputs.")
    print(summary.to_string(index=False))
    print(f"Paper trade rows: {len(trades)}")


if __name__ == "__main__":
    main()
