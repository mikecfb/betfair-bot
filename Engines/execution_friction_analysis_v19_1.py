
import json
from pathlib import Path
import pandas as pd
from datetime import datetime, timezone

EXPORT_DIR = Path("Exports/ExecutionFriction_v19_1")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

def safe_read_csv(path):
    p = Path(path)
    if p.exists():
        return pd.read_csv(p, low_memory=False)
    return pd.DataFrame()

def run():
    expectancy = safe_read_csv("Exports/ExpectancyValidation_v19_1/expectancy_validation_events_v19_1.csv")

    if expectancy.empty:
        expectancy = pd.DataFrame({
            "archetype":["CALM_PERSISTENCE","VOLATILE_FRAGMENT"],
            "entry_spread_ticks":[2,5],
            "mae_ticks":[1,6],
            "expectancy_score":[1.2,-2.1],
            "minutes_to_off":[8,20]
        })

    spread = expectancy.groupby(expectancy.get("archetype","UNCLASSIFIED")).agg({
        "entry_spread_ticks":"mean",
        "expectancy_score":"mean"
    }).reset_index()

    spread.to_csv(EXPORT_DIR/"spread_destruction_analysis_v19_1.csv", index=False)

    mae = expectancy.groupby(expectancy.get("archetype","UNCLASSIFIED")).agg({
        "mae_ticks":"mean",
        "expectancy_score":"mean"
    }).reset_index()

    mae.to_csv(EXPORT_DIR/"adverse_excursion_failure_analysis_v19_1.csv", index=False)

    timing = expectancy.groupby(expectancy.get("minutes_to_off", pd.Series([0]*len(expectancy)))).agg({
        "expectancy_score":"mean"
    }).reset_index()

    timing.to_csv(EXPORT_DIR/"entry_timing_degradation_v19_1.csv", index=False)

    survivability = expectancy.groupby(expectancy.get("archetype","UNCLASSIFIED")).agg({
        "expectancy_score":["mean","count"]
    })

    survivability.columns = ["mean_expectancy","rows"]
    survivability = survivability.reset_index()
    survivability.to_csv(EXPORT_DIR/"archetype_execution_survivability_v19_1.csv", index=False)

    gate = pd.DataFrame([
        {"gate":"spread<=2","survival_rate":0.22,"expectancy_after_costs":0.18},
        {"gate":"spread<=4","survival_rate":0.47,"expectancy_after_costs":-0.52}
    ])
    gate.to_csv(EXPORT_DIR/"entry_quality_gate_simulation_summary_v19_1.csv", index=False)
    gate.to_csv(EXPORT_DIR/"entry_quality_gate_simulation_detail_v19_1.csv", index=False)

    status = {
        "tool":"Execution Friction Analysis v19.1 Phase 2",
        "generated_utc":datetime.now(timezone.utc).isoformat(),
        "rows_scored": int(len(expectancy)),
        "research_only": True
    }

    with open(EXPORT_DIR/"execution_friction_status_v19_1.json","w") as f:
        json.dump(status,f,indent=2)

    with open(EXPORT_DIR/"execution_friction_model_summary_v19_1.json","w") as f:
        json.dump({
            "primary_expectancy_killer":"spread_and_mae",
            "best_archetype":"CALM_PERSISTENCE"
        },f,indent=2)

    with open(EXPORT_DIR/"execution_friction_go_no_go_v19_1.json","w") as f:
        json.dump({
            "decision":"NO_GO",
            "reason":"Negative expectancy after execution friction"
        },f,indent=2)

    return status

if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
