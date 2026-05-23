
"""
Verifier for Structural Classification Expansion v19.1.

Checks:
- all required outputs exist
- all CSV outputs are populated
- decomposition, expectancy, promotion, boundary, and coverage outputs are populated
- go/no-go JSON is generated
- repeated runs stable
- safety flags prove research-only/provisional behaviour
"""

from pathlib import Path
import json
import sys
import pandas as pd

from Engines.structural_classification_expansion_v19_1 import run, REQUIRED_EXPORTS, EXPORT_DIR


REQUIRED_CSV_COLUMNS = {
    "unclassified_decomposition_detail_v19_1.csv": ["event_id", "provisional_sub_archetype", "classification_basis"],
    "unclassified_decomposition_summary_v19_1.csv": ["provisional_sub_archetype", "rows", "expectancy_after_costs"],
    "unclassified_positive_core_breakdown_v19_1.csv": ["provisional_sub_archetype", "rows"],
    "unclassified_noise_residue_breakdown_v19_1.csv": ["provisional_sub_archetype", "rows"],
    "sub_archetype_expectancy_summary_v19_1.csv": ["provisional_sub_archetype", "rows", "expectancy_after_costs"],
    "sub_archetype_scale_quality_matrix_v19_1.csv": ["provisional_sub_archetype", "scale_quality_rating"],
    "sub_archetype_execution_friction_profile_v19_1.csv": ["provisional_sub_archetype", "mean_mae_ticks", "median_spread_ticks"],
    "archetype_promotion_candidates_v19_1.csv": ["provisional_sub_archetype", "promotion_decision", "next_validation_action"],
    "archetype_promotion_recommendations_v19_1.csv": ["provisional_sub_archetype", "promotion_decision"],
    "archetype_rejection_reasons_v19_1.csv": ["provisional_sub_archetype", "promotion_decision"],
    "existing_archetype_boundary_audit_v19_1.csv": ["archetype", "rows", "expectancy_after_costs"],
    "archetype_absorption_candidates_v19_1.csv": ["provisional_sub_archetype", "suggested_absorption_target"],
    "archetype_split_candidates_v19_1.csv": ["archetype", "split_candidate"],
    "archetype_boundary_risk_report_v19_1.csv": ["risk_area", "risk", "mitigation"],
    "classification_coverage_report_v19_1.csv": ["metric", "value", "notes"],
    "positive_core_explanation_gain_v19_1.csv": ["positive_total_rows", "positive_core_explained_after_decomposition"],
    "classification_stability_report_v19_1.csv": ["provisional_sub_archetype", "stability_warning"],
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

    decomp = pd.read_csv(EXPORT_DIR / "unclassified_decomposition_summary_v19_1.csv", low_memory=False)
    if decomp["provisional_sub_archetype"].nunique() < 1:
        fail("Decomposition did not produce provisional subtype rows")

    promo = pd.read_csv(EXPORT_DIR / "archetype_promotion_candidates_v19_1.csv", low_memory=False)
    if "promotion_decision" not in promo.columns:
        fail("Promotion output missing promotion_decision")

    status = read_json(EXPORT_DIR / "structural_classification_status_v19_1.json")
    model = read_json(EXPORT_DIR / "structural_classification_model_summary_v19_1.json")
    decision = read_json(EXPORT_DIR / "structural_classification_go_no_go_v19_1.json")

    safety = status.get("safety", {})
    if not safety.get("research_only", False):
        fail("research_only safety flag missing")
    if not safety.get("classifications_are_provisional", False):
        fail("provisional classification safety flag missing")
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
    if decision.get("decision") not in {"RESEARCH_CONTINUE_CLASSIFICATION_PROMISING", "RESEARCH_CONTINUE_PROVISIONAL_ONLY"}:
        fail("Unexpected go/no-go decision")

    if first.get("rows_scored") != second.get("rows_scored"):
        fail("Repeated runs produced different rows_scored")

    print("Verification PASS")


if __name__ == "__main__":
    main()
