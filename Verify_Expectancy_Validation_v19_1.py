from __future__ import annotations

import json
import shutil
from pathlib import Path
import pandas as pd

from Engines.expectancy_validation_engine_v19_1 import run_expectancy_validation

ROOT = Path(__file__).resolve().parent
FIXTURE_DIR = ROOT / "Core" / "State" / "v19_1_expectancy_verify"

REQUIRED_OUTPUTS = [
    "expectancy_validation_status_v19_1.json",
    "expectancy_validation_events_v19_1.csv",
    "expectancy_archetype_summary_v19_1.csv",
    "expectancy_excursion_analysis_v19_1.csv",
    "expectancy_execution_quality_v19_1.csv",
    "expectancy_continuation_profiles_v19_1.csv",
    "expectancy_replay_survivability_v19_1.csv",
    "expectancy_model_summary_v19_1.json",
]


def copy_if_exists(name: str, dest_root: Path) -> None:
    # The verifier can run either in the real project or in the packaged sample tree.
    candidates = [
        ROOT / name,
        FIXTURE_DIR / name,
        ROOT / "Exports" / "CandidateSurvivability_v19_1" / name,
        ROOT / "Exports" / "SignalMaturation_v19_1" / name,
        ROOT / "Exports" / "RegionalCollection_v14_2" / name,
    ]
    for src in candidates:
        if src.exists() and src.stat().st_size > 0:
            shutil.copy2(src, dest_root / name)
            return


def main() -> None:
    test_root = ROOT / "Core" / "State" / "v19_1_expectancy_verify_run"
    if test_root.exists():
        shutil.rmtree(test_root)
    test_root.mkdir(parents=True)
    (test_root / "Engines").mkdir(exist_ok=True)

    # Build a deterministic isolated fixture from bundled sample files where available.
    for name in [
        "strategy_config.json",
        "candidate_survivability_states_v19_1.csv",
        "regional_research_candidates.csv",
        "quality_outcome_validation_detail.csv",
        "trade_lifecycle_detail.csv",
        "trade_replay_detail.csv",
        "signal_maturation_transition_events_v19_1.csv",
    ]:
        copy_if_exists(name, test_root)

    # If no large project files were bundled, create a tiny fixture so verification remains deterministic.
    if not (test_root / "candidate_survivability_states_v19_1.csv").exists():
        pd.DataFrame([
            {
                "scan_time_utc": "2026-05-18T10:00:00+00:00", "market_id": "1.1", "selection_id": 101,
                "event_name": "Fixture", "market_name": "R1", "runner_name": "Calm Runner",
                "minutes_to_start": 8, "best_back": 4.0, "best_lay": 4.1, "spread_ticks": 1,
                "back_size": 120, "lay_size": 140, "total_matched": 25000, "liquidity_growth": 4000,
                "memory_momentum_ticks": 3, "spread_compression_ticks": 2, "pressure_ratio": 1.4,
                "progressive_score": 78, "progressive_state": "EXECUTION_READY_SHADOW",
                "hard_blockers": "", "soft_warnings": "", "positive_reasons": "spread_compressing;usable_liquidity"
            },
            {
                "scan_time_utc": "2026-05-18T10:00:00+00:00", "market_id": "1.2", "selection_id": 202,
                "event_name": "Fixture", "market_name": "R2", "runner_name": "Chaos Runner",
                "minutes_to_start": 30, "best_back": 8.0, "best_lay": 30.0, "spread_ticks": 20,
                "back_size": 15, "lay_size": 8, "total_matched": 300, "liquidity_growth": 50,
                "memory_momentum_ticks": 5, "spread_compression_ticks": 0, "pressure_ratio": 5.2,
                "progressive_score": 35, "progressive_state": "QUALITY_BLOCKED",
                "hard_blockers": "spread_extreme;liquidity_extreme_low", "soft_warnings": "", "positive_reasons": ""
            }
        ]).to_csv(test_root / "candidate_survivability_states_v19_1.csv", index=False)
        pd.DataFrame([
            {"scan_time_utc": "2026-05-18T10:00:00+00:00", "market_id": "1.1", "selection_id": 101, "event_name": "Fixture", "market_name": "R1", "runner_name": "Calm Runner", "entry_price": 4.0, "spread_ticks": 1, "max_favourable_ticks": 3, "max_adverse_ticks": 0, "final_ticks": 2, "first_hit": "TARGET_FIRST", "outcome_status": "TARGET_HIT"},
            {"scan_time_utc": "2026-05-18T10:00:00+00:00", "market_id": "1.2", "selection_id": 202, "event_name": "Fixture", "market_name": "R2", "runner_name": "Chaos Runner", "entry_price": 8.0, "spread_ticks": 20, "max_favourable_ticks": 0, "max_adverse_ticks": -3, "final_ticks": -3, "first_hit": "STOP_FIRST", "outcome_status": "STOP_HIT"},
        ]).to_csv(test_root / "quality_outcome_validation_detail.csv", index=False)

    status1 = run_expectancy_validation(test_root, write_outputs=True)
    status2 = run_expectancy_validation(test_root, write_outputs=True)

    out_dir = test_root / "Exports" / "ExpectancyValidation_v19_1"
    missing = [name for name in REQUIRED_OUTPUTS if not (out_dir / name).exists()]
    if missing:
        raise AssertionError(f"Missing required outputs: {missing}")
    if status1.get("safety", {}).get("calls_betfair_api") is not False:
        raise AssertionError("Safety violation: engine claims API calls")
    if status1.get("safety", {}).get("places_orders") is not False:
        raise AssertionError("Safety violation: engine claims order placement")
    if int(status1.get("rows_scored", 0)) <= 0:
        raise AssertionError("No rows scored")
    if status1.get("archetype_counts") != status2.get("archetype_counts"):
        raise AssertionError("Non-deterministic archetype counts between repeated runs")

    events = pd.read_csv(out_dir / "expectancy_validation_events_v19_1.csv")
    required_cols = {"state_key", "archetype", "execution_quality_score", "behaviour_quality_score", "expectancy_classification", "uses_future_for_scoring"}
    missing_cols = required_cols - set(events.columns)
    if missing_cols:
        raise AssertionError(f"Missing required event columns: {missing_cols}")
    if events["uses_future_for_scoring"].astype(str).str.lower().eq("true").any():
        raise AssertionError("Look-ahead contamination flag detected")

    print("Verification PASS: v19.1 Phase 1 Expectancy Validation Engine generated deterministic, research-only expectancy outputs.")


if __name__ == "__main__":
    main()
