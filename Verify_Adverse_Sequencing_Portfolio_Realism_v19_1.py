
import json, sys
from pathlib import Path
import pandas as pd
from Engines.adverse_sequencing_portfolio_realism_v19_1 import run, EXPORT_DIR, REQUIRED_EXPORTS

def fail(msg):
    print("Verification FAIL")
    print(msg)
    sys.exit(1)

def snap():
    s=pd.read_csv(EXPORT_DIR/"stress_survivability_summary_v19_1.csv")
    c=pd.read_csv(EXPORT_DIR/"volatility_adjusted_equity_curve_v19_1.csv")
    return (len(s),len(c),round(float(s.total_adverse_pnl.sum()),6),round(float(c.volatility_adjusted_equity.iloc[-1]),6))

run(); a=snap()
run(); b=snap()
if a!=b: fail(f"determinism failed {a}!={b}")

for f in REQUIRED_EXPORTS:
    p=EXPORT_DIR/f
    if not p.exists(): fail(f"missing {f}")
    if f.endswith(".csv"):
        df=pd.read_csv(p)
        if df.empty: fail(f"empty {f}")

status=json.loads((EXPORT_DIR/"portfolio_realism_status_v19_1.json").read_text())
safety=status.get("safety",{})
for flag in ["calls_betfair_api","places_orders","opens_paper_trades","modifies_existing_paper_trader","modifies_database_schema","modifies_database_rows","modifies_scanner_router_cadence","modifies_execution_gates"]:
    if safety.get(flag, True): fail(f"safety flag failed {flag}")
if not safety.get("research_only",False): fail("research_only missing")

go=json.loads((EXPORT_DIR/"portfolio_realism_go_no_go_v19_1.json").read_text())
if go.get("decision") not in {"VOLATILITY_SURVIVABLE","VOLATILITY_FRAGILE","PORTFOLIO_COLLAPSE_RISK","EDGE_DECAYS_UNDER_STRESS","REQUIRES_HIGHER_SELECTIVITY","REQUIRES_RISK_GOVERNANCE","INSUFFICIENT_FORWARD_DATA"}:
    fail("bad go/no-go decision")

print("Verification PASS")
