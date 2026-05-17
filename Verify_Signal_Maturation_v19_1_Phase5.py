from __future__ import annotations

import json
import shutil
from pathlib import Path

import pandas as pd


def make_sample_root(root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    (root / "Exports" / "CandidateSurvivability_v19_1").mkdir(parents=True, exist_ok=True)
    rows = [
        {
            "generated_utc": "2026-05-17T00:00:00+00:00",
            "scan_time_utc": "2026-05-17T00:00:00+00:00",
            "market_id": "1.1",
            "selection_id": 101,
            "market_region": "UK_IE",
            "event_name": "Sample",
            "market_name": "Race",
            "runner_name": "Clean Runner",
            "start_time_utc": "2026-05-17T00:10:00+00:00",
            "minutes_to_start": 8.0,
            "best_back": 3.0,
            "best_lay": 3.05,
            "spread_ticks": 1,
            "back_size": 50.0,
            "lay_size": 80.0,
            "total_matched": 10000.0,
            "liquidity_growth": 800.0,
            "one_scan_momentum_ticks": 2.0,
            "memory_momentum_ticks": 8.0,
            "momentum_velocity_ticks_per_min": 0.4,
            "spread_compression_ticks": 1.0,
            "pressure_ratio": 1.1,
            "memory_points": 8,
            "router_tier": "EXECUTION_WINDOW",
            "router_reason": "interval_due",
            "elastic_action": "CONTRACT",
            "progressive_score": 82.0,
            "progressive_state": "EXECUTION_SHADOW",
            "hard_blockers": "",
            "soft_warnings": "",
            "positive_reasons": "tight_spread;strong_liquidity;positive_momentum",
            "paper_trade_allowed": False,
            "research_only": True,
        },
        {
            "generated_utc": "2026-05-17T00:00:00+00:00",
            "scan_time_utc": "2026-05-17T00:00:00+00:00",
            "market_id": "1.2",
            "selection_id": 102,
            "market_region": "AUS",
            "event_name": "Sample",
            "market_name": "Race",
            "runner_name": "Chaos Runner",
            "start_time_utc": "2026-05-17T06:00:00+00:00",
            "minutes_to_start": 400.0,
            "best_back": 1.02,
            "best_lay": 600.0,
            "spread_ticks": 239,
            "back_size": 22.0,
            "lay_size": 11.0,
            "total_matched": 5.0,
            "liquidity_growth": 0.0,
            "one_scan_momentum_ticks": 210.0,
            "memory_momentum_ticks": 215.0,
            "momentum_velocity_ticks_per_min": 5.7,
            "spread_compression_ticks": 0.0,
            "pressure_ratio": 30.0,
            "memory_points": 6,
            "router_tier": "DISCOVERY",
            "router_reason": "discovery_anti_starvation",
            "elastic_action": "EXPAND",
            "progressive_score": 22.0,
            "progressive_state": "QUALITY_BLOCKED",
            "hard_blockers": "odds_extreme;spread_extreme;liquidity_extreme_low",
            "soft_warnings": "distant_race",
            "positive_reasons": "big_tick_move",
            "paper_trade_allowed": False,
            "research_only": True,
        },
        {
            "generated_utc": "2026-05-17T00:00:00+00:00",
            "scan_time_utc": "2026-05-17T00:00:00+00:00",
            "market_id": "1.3",
            "selection_id": 103,
            "market_region": "UK_IE",
            "event_name": "Sample",
            "market_name": "Race",
            "runner_name": "Forming Runner",
            "start_time_utc": "2026-05-17T01:20:00+00:00",
            "minutes_to_start": 80.0,
            "best_back": 6.0,
            "best_lay": 6.4,
            "spread_ticks": 4,
            "back_size": 15.0,
            "lay_size": 18.0,
            "total_matched": 650.0,
            "liquidity_growth": 120.0,
            "one_scan_momentum_ticks": 1.0,
            "memory_momentum_ticks": 5.0,
            "momentum_velocity_ticks_per_min": 0.3,
            "spread_compression_ticks": 2.0,
            "pressure_ratio": 1.2,
            "memory_points": 5,
            "router_tier": "WATCHLIST",
            "router_reason": "interval_due",
            "elastic_action": "HOLD",
            "progressive_score": 58.0,
            "progressive_state": "VIABLE_WATCH",
            "hard_blockers": "",
            "soft_warnings": "",
            "positive_reasons": "spread_compressing;liquidity_growth",
            "paper_trade_allowed": False,
            "research_only": True,
        },
    ]
    pd.DataFrame(rows).to_csv(root / "Exports" / "CandidateSurvivability_v19_1" / "candidate_survivability_states_v19_1.csv", index=False)
    pd.DataFrame([
        {
            "trade_id": 1,
            "actual_result": "TARGET_HIT",
            "entry_spread_ticks_seen": 1,
            "entry_total_matched_seen": 10000,
            "max_adverse_ticks": 0,
            "path_type": "FAST_CLEAN_TARGET",
        }
    ]).to_csv(root / "trade_lifecycle_detail.csv", index=False)
    pd.DataFrame([
        {
            "trade_id": 1,
            "composite_behaviour_type": "ELITE_FAST_CLEAN",
            "composite_behaviour_score": 98,
            "entry_spread": 1,
            "entry_total_matched": 10000,
        }
    ]).to_csv(root / "paper_trade_entry_behaviour_link.csv", index=False)
    cfg = {"signal_maturation_v19_1": {"enabled": True, "max_rows_per_run": 50}}
    (root / "strategy_config.json").write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def main() -> None:
    project_root = Path(__file__).resolve().parent
    test_root = project_root / "Core" / "State" / "v19_1_phase5_verify"
    make_sample_root(test_root)

    import sys
    sys.path.insert(0, str(project_root))
    from Engines.signal_maturation_v19_1 import run_signal_maturation

    status = run_signal_maturation(root=test_root, scan_time_utc="2026-05-17T00:00:00+00:00")
    export_dir = test_root / "Exports" / "SignalMaturation_v19_1"
    states = pd.read_csv(export_dir / "signal_maturation_states_v19_1.csv")
    stages = set(states["maturation_stage"].astype(str).tolist())
    if status.get("safety", {}).get("calls_betfair_api") is not False:
        raise AssertionError("Safety flag for API calls is not false")
    if status.get("safety", {}).get("places_orders") is not False:
        raise AssertionError("Safety flag for orders is not false")
    if not {"EXECUTION_WINDOW", "FALSE_MATURATION"}.issubset(stages):
        raise AssertionError(f"Expected EXECUTION_WINDOW and FALSE_MATURATION stages, got {stages}")
    required = [
        "signal_maturation_status_v19_1.json",
        "signal_maturation_model_summary_v19_1.json",
        "signal_maturation_transition_events_v19_1.csv",
        "false_maturation_diagnostics_v19_1.csv",
        "execution_readiness_forecast_v19_1.csv",
        "historical_replay_maturation_comparison_v19_1.json",
    ]
    missing = [name for name in required if not (export_dir / name).exists()]
    if missing:
        raise AssertionError(f"Missing outputs: {missing}")
    print("Verification PASS: v19.1 Phase 5 signal maturation generated deterministic research-only transition telemetry and preserved execution safety gates.")


if __name__ == "__main__":
    main()
