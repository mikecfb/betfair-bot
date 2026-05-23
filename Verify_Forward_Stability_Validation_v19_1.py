
"""
Verifier for Forward Stability Validation v19.1.

Checks:
- all required outputs exist
- all CSVs are populated
- forward holdout outputs are populated
- family stability outputs are populated
- region/regime robustness outputs are populated
- promotion retention outputs are populated
- shadow candidate logs are populated
- go/no-go JSON exists
- repeated runs stable
- safety flags prove research-only behaviour
"""

from pathlib import Path
import json
import sys
import pandas as pd

from Engines.forward_stability_validation_v19_1 import run, REQUIRED_EXPORTS, EXPORT_DIR


REQUIRED_CSV_COLUMNS = {
    "forward_holdout_summary_v19_1.csv": ["split", "rows", "expectancy"],
    "forward_holdout_detail_v19_1.csv": ["event_id", "family", "split"],
    "forward_expectancy_decay_report_v19_1.csv": ["discovery_expectancy", "forward_expectancy", "expectancy_decay"],
    "forward_sample_confidence_report_v19_1.csv": ["forward_rows", "forward_validation_confidence"],
    "family_forward_stability_summary_v19_1.csv": ["family", "discovery_rows", "forward_rows", "forward_expectancy", "stability_rating"],
    "family_forward_stability_detail_v19_1.csv": ["event_id", "family", "split"],
    "family_drift_warning_report_v19_1.csv": ["family", "expectancy_decay", "stability_rating"],
    "family_stability_rankings_v19_1.csv": ["family", "forward_expectancy", "stability_rating"],
    "region_stability_summary_v19_1.csv": ["region", "rows", "expectancy"],
    "market_regime_stability_summary_v19_1.csv": ["combined_regime", "rows", "expectancy"],
    "family_by_region_matrix_v19_1.csv": ["family", "region", "rows"],
    "family_by_regime_matrix_v19_1.csv": ["family", "combined_regime", "rows"],
    "regime_failure_warning_report_v19_1.csv": ["warning"],
    "family_promotion_retention_recommendations_v19_1.csv": ["family", "retention_recommendation", "recommended_next_action"],
    "family_demotion_warning_report_v19_1.csv": ["family", "retention_recommendation"],
    "forward_shadow_candidate_log_v19_1.csv": ["event_id", "family", "forward_shadow_state"],
    "forward_shadow_candidate_summary_v19_1.csv": ["forward_shadow_state", "family", "rows"],
    "forward_shadow_near_miss_report_v19_1.csv": ["event_id", "family"],
}


def fail(msg: str) -> None:
    print("Verification FAIL")
    print(msg)
    sys.exit(1)


def read_json(path: Path):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception as exc:
        fail(f"Could not read JSON {path}: {exc}")


def main() -> None:
    first = run()
    second = run()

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

    family = pd.read_csv(EXPORT_DIR / "family_forward_stability_summary_v19_1.csv", low_memory=False)
    if family["family"].nunique() < 1:
        fail("family stability output has no families")

    shadow = pd.read_csv(EXPORT_DIR / "forward_shadow_candidate_log_v19_1.csv", low_memory=False)
    if "forward_shadow_state" not in shadow.columns:
        fail("shadow log missing state")

    status = read_json(EXPORT_DIR / "forward_stability_status_v19_1.json")
    model = read_json(EXPORT_DIR / "forward_stability_model_summary_v19_1.json")
    decision = read_json(EXPORT_DIR / "forward_validation_go_no_go_v19_1.json")

    safety = status.get("safety", {})
    if not safety.get("research_only", False):
        fail("research_only safety flag missing")
    if not safety.get("forward_classifications_are_research_only", False):
        fail("forward research-only classification flag missing")
    if safety.get("calls_betfair_api", True):
        fail("API safety flag failed")
    if safety.get("places_orders", True):
        fail("Order placement safety flag failed")
    if safety.get("modifies_database_rows", True):
        fail("Database modification safety flag failed")

    if int(status.get("rows_scored", 0)) <= 0:
        fail("rows_scored must be > 0")
    if model.get("rows_scored") != status.get("rows_scored"):
        fail("model rows_scored does not match status rows_scored")
    if decision.get("decision") not in {"RESEARCH_CONTINUE_FORWARD_STABLE", "RESEARCH_CONTINUE_NEEDS_MORE_FORWARD_DATA"}:
        fail("Unexpected go/no-go decision")

    if first.get("rows_scored") != second.get("rows_scored"):
        fail("Repeated runs produced different rows_scored")

    print("Verification PASS")


if __name__ == "__main__":
    main()
