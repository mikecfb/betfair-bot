from __future__ import annotations

from pathlib import Path
import json
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "Exports"

SUMMARY = "adaptive_survival_management_summary.csv"
DETAIL = "adaptive_survival_management_detail.csv"
RULES = "adaptive_survival_management_rules.csv"
RECS = "adaptive_survival_management_recommendations.json"

st.set_page_config(page_title="Adaptive Survival Management v12.8", page_icon="🐎", layout="wide")
st.title("🐎 Adaptive Survival Management Simulation v12.8")
st.caption("Research-only: tests early survival exits and profit protection without touching scanner or paper execution. Humanity may observe before meddling.")


def find_file(name: str) -> Path | None:
    for p in [ROOT / name, EXPORTS / name]:
        if p.exists():
            return p
    return None

summary_path = find_file(SUMMARY)
detail_path = find_file(DETAIL)
rules_path = find_file(RULES)
recs_path = find_file(RECS)

if not summary_path or not detail_path:
    st.warning("v12.8 outputs not found. Run: .\\run_v12_8_adaptive_survival_management.bat")
    st.stop()

summary = pd.read_csv(summary_path)
detail = pd.read_csv(detail_path)
rules = pd.read_csv(rules_path) if rules_path else pd.DataFrame()
recs = json.loads(recs_path.read_text(encoding="utf-8")) if recs_path else {}

baseline = summary[summary["scenario"] == "baseline_actual"].copy()
best = summary[summary["scenario"] != "baseline_actual"].sort_values("pnl_change_vs_baseline", ascending=False).head(1)

c1, c2, c3, c4 = st.columns(4)
base_pnl = float(baseline["total_pnl"].iloc[0]) if not baseline.empty else 0.0
best_name = best["scenario"].iloc[0] if not best.empty else "none"
best_delta = float(best["pnl_change_vs_baseline"].iloc[0]) if not best.empty else 0.0
trades = int(summary["trades"].max()) if not summary.empty else 0
changed = int(best["changed_trades"].iloc[0]) if not best.empty else 0
c1.metric("Trades analysed", trades)
c2.metric("Baseline P/L", f"£{base_pnl:.2f}")
c3.metric("Best scenario", best_name)
c4.metric("Best P/L change", f"£{best_delta:.2f}", f"changed {changed} trades")

tabs = st.tabs(["Scenario comparison", "Rule diagnostics", "Changed trades", "Trade detail", "Recommendations"])

with tabs[0]:
    st.subheader("Scenario comparison")
    st.dataframe(summary, width="stretch", hide_index=True)
    if {"scenario", "pnl_change_vs_baseline"}.issubset(summary.columns):
        chart = summary[summary["scenario"] != "baseline_actual"].set_index("scenario")["pnl_change_vs_baseline"]
        st.bar_chart(chart, width="stretch")
    st.info("Positive P/L change means the survival-management simulation improved on the recorded paper-trade result. Tiny samples remain tiny. Annoying, but true.")

with tabs[1]:
    st.subheader("Early behaviour rule diagnostics")
    if rules.empty:
        st.info("No rule diagnostics available.")
    else:
        st.dataframe(rules, width="stretch", hide_index=True)
        if {"rule", "actual_avg_pnl"}.issubset(rules.columns):
            st.bar_chart(rules.set_index("rule")["actual_avg_pnl"], width="stretch")

with tabs[2]:
    st.subheader("Trades changed by selected scenario")
    scenarios = sorted(detail["scenario"].dropna().unique().tolist())
    default_index = scenarios.index(best_name) if best_name in scenarios else 0
    selected = st.selectbox("Scenario", scenarios, index=default_index)
    changed_view = detail[(detail["scenario"] == selected) & (detail["changed_from_baseline"] == True)].copy()
    cols = [
        "trade_id", "scenario", "scenario_reason", "scenario_pnl", "actual_net_profit", "pnl_delta_vs_actual",
        "actual_result", "early_monitor_profile", "early_behaviour_risk_score", "max_favourable_ticks_90s",
        "max_adverse_ticks_90s", "spread_widened_by_90s", "depth_fade_percent_90s",
        "event_name", "market_name", "runner_name", "entry_price"
    ]
    present = [c for c in cols if c in changed_view.columns]
    st.dataframe(changed_view[present].sort_values("pnl_delta_vs_actual", ascending=False), width="stretch", hide_index=True)

with tabs[3]:
    st.subheader("Full simulation detail")
    scenario_filter = st.multiselect("Scenario filter", sorted(detail["scenario"].unique().tolist()), default=["baseline_actual", best_name] if best_name != "none" else [])
    view = detail[detail["scenario"].isin(scenario_filter)] if scenario_filter else detail
    st.dataframe(view.head(2000), width="stretch", hide_index=True)

with tabs[4]:
    st.subheader("Research recommendations")
    st.json(recs if recs else {"status": "No recommendations JSON found"})
    st.warning("Do not apply these rules to live or paper execution yet. Use this to decide what to test next, not to let the bot start improvising like a caffeinated intern.")
