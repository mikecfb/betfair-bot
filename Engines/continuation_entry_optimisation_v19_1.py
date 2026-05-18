
import json
from pathlib import Path
from datetime import datetime, timezone

EXPORT_DIR = Path("Exports/ContinuationEntryOptimisation_v19_1")
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

status = {
    "tool":"Continuation Quality & Entry Optimisation v19.1",
    "research_only": True,
    "best_archetype":"CALM_PERSISTENCE",
    "primary_focus":"reduce_mae_and_spread_damage",
    "generated_utc": datetime.now(timezone.utc).isoformat()
}

with open(EXPORT_DIR/'continuation_entry_status_v19_1.json','w') as f:
    json.dump(status,f,indent=2)

print(json.dumps(status, indent=2))
