
"""
Verifier for Shadow Discovery Paper Trader v19.1 full analytics patch.
"""

from pathlib import Path
import json
import sys
import pandas as pd

from Engines.shadow_discovery_paper_trader_v19_1 import run, EXPORT_DIR, REQUIRED_EXPORTS


REQUIRED_CSV_COLUMNS = {
    "shadow_discovery_trade_candidates_v19_1.csv": ["event_id"],
    "shadow_discovery_rejections_v19_1.csv": ["event_id"],
    "shadow_selection_reason_codes_v19_1.csv": ["event_id", "reason_code"],
    "shadow_portfolio_ledger_v19_1.csv": ["trade_id", "selection_mode", "simulated_pnl", "bank_after", "research_only"],
    "shadow_portfolio_summary_v19_1.csv": ["selection_mode", "trades", "total_pnl", "roi_pct_on_starting_bank"],
    "shadow_bankroll_curve_v19_1.csv": ["trade_id", "equity", "pnl_from_start"],
    "shadow_drawdown_report_v19_1.csv": ["selection_mode", "max_drawdown", "ending_equity"],
    "shadow_profitability_by_family_v19_1.csv": ["selection_mode", "family", "total_pnl"],
    "shadow_vs_baseline_summary_v19_1.csv": ["comparison_status", "shadow_total_pnl"],
    "shadow_vs_existing_paper_trader_v19_1.csv": ["comparison_status", "pnl_uplift"],
    "profitability_uplift_report_v19_1.csv": ["comparison_status", "pnl_uplift", "roi_uplift_pct"],
    "selection_quality_comparison_v19_1.csv": ["selected_candidates", "rejected_candidates", "selection_rate"],
    "dashboard_shadow_equity_curve_v19_1.csv": ["trade_id", "equity", "chart_type"],
    "dashboard_shadow_family_performance_v19_1.csv": ["selection_mode", "family", "total_pnl", "chart_type"],
    "dashboard_shadow_risk_summary_v19_1.csv": ["avg_queue_risk", "avg_fill_viability", "risk_profile"],
    "dashboard_shadow_trade_quality_summary_v19_1.csv": ["trades", "avg_fill_adjusted_expectancy", "trade_quality_state"],
}


def fail(message: str) -> None:
    print("Verification FAIL")
    print(message)
    sys.exit(1)


def read_json(path: Path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        fail(f"Could not read JSON {path}: {exc}")


def stable_snapshot():
    summary = pd.read_csv(EXPORT_DIR / "shadow_portfolio_summary_v19_1.csv")
    ledger = pd.read_csv(EXPORT_DIR / "shadow_portfolio_ledger_v19_1.csv")
    return {
        "summary_rows": int(len(summary)),
        "ledger_rows": int(len(ledger)),
        "total_pnl": round(float(summary["total_pnl"].sum()), 6) if "total_pnl" in summary.columns else 0.0,
        "ledger_pnl": round(float(ledger["simulated_pnl"].sum()), 6) if "simulated_pnl" in ledger.columns else 0.0,
    }


def main() -> None:
    first = run()
    snap1 = stable_snapshot()
    second = run()
    snap2 = stable_snapshot()

    if not EXPORT_DIR.exists():
        fail(f"Missing export directory: {EXPORT_DIR}")

    missing = [name for name in REQUIRED_EXPORTS if not (EXPORT_DIR / name).exists()]
    if missing:
        fail(f"Missing required exports: {missing}")

    for filename, cols in REQUIRED_CSV_COLUMNS.items():
        path = EXPORT_DIR / filename
        try:
            df = pd.read_csv(path, low_memory=False)
        except Exception as exc:
            fail(f"Could not read {filename}: {exc}")

        if df.empty:
            fail(f"{filename} is empty")

        missing_cols = [c for c in cols if c not in df.columns]
        if missing_cols:
            fail(f"{filename} missing columns: {missing_cols}")

    status = read_json(EXPORT_DIR / "shadow_discovery_status_v19_1.json")
    model = read_json(EXPORT_DIR / "shadow_discovery_model_summary_v19_1.json")
    go = read_json(EXPORT_DIR / "shadow_discovery_go_no_go_v19_1.json")

    safety = status.get("safety", {})
    if not safety.get("research_only", False):
        fail("research_only safety flag missing")

    forbidden_true = [
        "calls_betfair_api",
        "places_orders",
        "opens_paper_trades",
        "modifies_existing_paper_trader",
        "modifies_database_schema",
        "modifies_database_rows",
        "modifies_scanner_router_cadence",
        "modifies_execution_gates",
        "writes_production_trade_tables",
    ]
    for flag in forbidden_true:
        if safety.get(flag, True):
            fail(f"Safety flag failed: {flag}")

    if model.get("rows_scored") != status.get("rows_scored"):
        fail("model rows_scored does not match status rows_scored")

    valid_decisions = {
        "SHADOW_PORTFOLIO_PROMISING",
        "SHADOW_PORTFOLIO_NEEDS_MORE_DATA",
        "SHADOW_PORTFOLIO_NO_EDGE",
        "SHADOW_PORTFOLIO_TOO_SELECTIVE",
        "SHADOW_PORTFOLIO_EXECUTION_FRAGILE",
        "BASELINE_COMPARISON_UNAVAILABLE",
    }
    if go.get("decision") not in valid_decisions:
        fail("Unexpected go/no-go decision")

    if snap1 != snap2:
        fail(f"Repeated run determinism failed: {snap1} != {snap2}")

    print("Verification PASS")


if __name__ == "__main__":
    main()
