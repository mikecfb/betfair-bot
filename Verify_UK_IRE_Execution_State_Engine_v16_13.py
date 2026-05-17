import json
from pathlib import Path
from uk_ire_execution_state_engine_v16_13.uk_ire_execution_state_engine import run

outputs = run(Path("Exports"))
required = ["execution_state_detail", "execution_state_summary", "walk_forward_plan", "dashboard_snapshot", "recommendations", "api_compliance"]
missing = [k for k in required if not Path(outputs[k]).exists()]
if missing:
    raise SystemExit(f"Missing outputs: {missing}")

for k in ["dashboard_snapshot", "recommendations", "api_compliance"]:
    json.load(open(outputs[k], "r", encoding="utf-8"))

compliance = json.load(open(outputs["api_compliance"], "r", encoding="utf-8"))
assert compliance["api_calls"] == 0
assert compliance["places_orders"] is False
assert compliance["compliance_status"] == "PASS_RESEARCH_ONLY"
print("Verification PASS: v16.13 execution state engine generated outputs and API compliance passed.")
