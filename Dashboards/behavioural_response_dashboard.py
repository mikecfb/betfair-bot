from pathlib import Path
import json
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
SUMMARY = ROOT / "behavioural_response_simulation_summary.csv"
DETAIL = ROOT / "behavioural_response_simulation_detail.csv"
RULES = ROOT / "behavioural_response_rules.csv"
RECS = ROOT / "behavioural_response_recommendations.json"

st.set_page_config(page_title="Behavioural Response Simulator", page_icon="🧪", layout="wide")
st.title("🧪 Behavioural Response Simulator v13.5")
st.caption("Research-only simulations for reacting to behavioural states. No scanner or paper execution changes.")

if not SUMMARY.exists() or not DETAIL.exists():
    st.warning("Simulation outputs not found. Run: .\\run_v13_5_behavioural_response_simulator.bat")
    st.stop()

summary = pd.read_csv(SUMMARY)
detail = pd.read_csv(DETAIL)
rules = pd.read_csv(RULES) if RULES.exists() else pd.DataFrame()
recs = json.loads(RECS.read_text(encoding="utf-8")) if RECS.exists() else {}

best = summary[summary["scenario"] != "baseline_actual"].sort_values(["pnl_change", "simulated_total_pnl"], ascending=[False, False]).iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Best scenario", best["scenario"])
c2.metric("P/L change", f"£{best['pnl_change']}")
c3.metric("Simulated P/L", f"£{best['simulated_total_pnl']}")
c4.metric("Changed trades", f"{best['changed_trades']} ({best['changed_pct']}%)")

tabs = st.tabs(["Scenario summary", "Rules", "Changed trades", "Detail", "Recommendations"])

with tabs[0]:
    st.dataframe(summary, use_container_width=True, hide_index=True)
    st.bar_chart(summary.set_index("scenario")[["simulated_total_pnl", "pnl_change"]])

with tabs[1]:
    st.dataframe(rules, use_container_width=True, hide_index=True)

with tabs[2]:
    scenarios = [s for s in sorted(detail["scenario"].unique()) if s != "baseline_actual"]
    selected = st.selectbox("Scenario", scenarios)
    changed = detail[(detail["scenario"] == selected) & (detail["changed"] == True)].copy()
    st.metric("Changed trades", len(changed))
    cols = [c for c in ["paper_trade_id", "scenario", "response_action", "behavioural_state", "state_confidence", "state_risk_score", "original_pnl", "simulated_pnl", "event_name", "runner_name"] if c in changed.columns]
    st.dataframe(changed[cols].head(1000), use_container_width=True, hide_index=True)

with tabs[3]:
    selected_scenarios = st.multiselect("Filter scenarios", sorted(detail["scenario"].unique()), default=[best["scenario"]])
    view = detail[detail["scenario"].isin(selected_scenarios)] if selected_scenarios else detail
    st.dataframe(view.head(2000), use_container_width=True, hide_index=True)

with tabs[4]:
    for item in recs.get("guardrails", []):
        st.write(f"- {item}")
    with st.expander("Raw JSON"):
        st.json(recs)
