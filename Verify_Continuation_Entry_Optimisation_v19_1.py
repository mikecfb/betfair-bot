
"""
Verifier for Continuation Quality & Entry Optimisation v19.1.

It runs the engine twice and verifies:
- required files exist
- required CSVs are non-empty
- required columns exist
- JSON status confirms research-only safety
- deterministic summary fields remain stable across repeated runs
"""

from pathlib import Path
import json
import sys
import pandas as pd

from Engines.continuation_entry_optimisation_v19_1 import run, REQUIRED_EXPORTS, EXPORT_DIR


REQUIRED_CSV_COLUMNS = {
    "continuation_quality_scores_v19_1.csv": ["event_id", "archetype", "continuation_quality_score", "entry_readiness_state"],
    "entry_timing_optimisation_summary_v19_1.csv": ["minutes_to_off_band", "rows", "mean_expectancy"],
    "entry_timing_by_archetype_v19_1.csv": ["archetype", "minutes_to_off_band", "rows"],
    "confirmation_delay_cost_analysis_v19_1.csv": ["continuation_quality_band", "minutes_to_off_band", "rows"],
    "mae_reduction_gate_simulation_detail_v19_1.csv": ["gate_name", "event_id", "archetype"],
    "mae_reduction_gate_simulation_summary_v19_1.csv": ["gate_name", "rows_retained", "mean_expectancy"],
    "gate_quality_vs_sample_loss_analysis_v19_1.csv": ["gate_name", "survival_rate", "deletion_warning"],
    "archetype_entry_profiles_v19_1.csv": ["archetype", "rows", "recommended_entry_style"],
    "archetype_entry_risk_map_v19_1.csv": ["archetype", "spread_band", "mae_band", "rows"],
    "entry_readiness_states_v19_1.csv": ["event_id", "entry_readiness_state", "continuation_quality_score"],
    "entry_readiness_transition_events_v19_1.csv": ["archetype", "entry_readiness_state", "rows"],
}


def fail(message: str) -> None:
    print("Verification FAIL")
    print(message)
    sys.exit(1)


def load_json(path: Path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        fail(f"Could not read JSON {path}: {exc}")


def main() -> None:
    first = run()
    second = run()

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

    status = load_json(EXPORT_DIR / "continuation_entry_status_v19_1.json")
    model = load_json(EXPORT_DIR / "continuation_entry_model_summary_v19_1.json")
    decision = load_json(EXPORT_DIR / "continuation_entry_go_no_go_v19_1.json")

    safety = status.get("safety", {})
    if not safety.get("research_only", False):
        fail("Status JSON does not confirm research_only=True")
    if safety.get("calls_betfair_api", True):
        fail("Status JSON claims Betfair API calls occurred")
    if safety.get("places_orders", True):
        fail("Status JSON claims order placement occurred")
    if safety.get("modifies_database_rows", True):
        fail("Status JSON claims DB row modification occurred")

    if int(status.get("rows_scored", 0)) <= 0:
        fail("rows_scored must be greater than zero")

    if model.get("rows_scored") != status.get("rows_scored"):
        fail("Model summary rows_scored does not match status rows_scored")

    if decision.get("decision") not in {"RESEARCH_CONTINUE", "RESEARCH_CONTINUE_PROMISING", "NO_GO"}:
        fail("Unexpected go/no-go decision")

    # Determinism check on stable dimensions. Timestamps may differ, metrics must not.
    if first.get("rows_scored") != second.get("rows_scored"):
        fail("Repeated runs produced different rows_scored")

    print("Verification PASS")


if __name__ == "__main__":
    main()
