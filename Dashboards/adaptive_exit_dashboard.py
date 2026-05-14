from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

SUMMARY_CSV = "adaptive_exit_research_summary.csv"
DETAIL_CSV = "adaptive_exit_research_detail.csv"
RULES_CSV = "adaptive_exit_rule_diagnostics.csv"
RECOMMENDATIONS_JSON = "adaptive_exit_recommendations.json"

st.set_page_config(page_title="Betfair Adaptive Exit Research v11.9", page_icon="🐎", layout="wide")

st.title("🐎 Betfair Adaptive Exit Research v11.9")
st.caption("Research-only comparison of fixed exits against context-aware exit ideas. No live strategy changes, because the bot is still on probation.")

if not Path(SUMMARY_CSV).exists() or not Path(DETAIL_CSV).exists():
    st.warning("Adaptive exit files not found. Run: python adaptive_exit_research_engine.py")
    st.stop()

summary = pd.read_csv(SUMMARY_CSV)
detail = pd.read_csv(DETAIL_CSV)
rules = pd.read_csv(RULES_CSV) if Path(RULES_CSV).exists() else pd.DataFrame()
recommendations = {}
if Path(RECOMMENDATIONS_JSON).exists():
    try:
        recommendations = json.loads(Path(RECOMMENDATIONS_JSON).read_text(encoding="utf-8"))
    except Exception:
        recommendations = {}

best = summary.iloc[0] if not summary.empty else None
baseline = summary[summary["scenario"] == "baseline_fixed_1_target_2_stop"]
baseline_row = baseline.iloc[0] if not baseline.empty else None

c1, c2, c3, c4 = st.columns(4)
c1.metric("Scenarios tested", len(summary))
c2.metric("Trades analysed", int(summary["trades"].max()) if not summary.empty and "trades" in summary else 0)
c3.metric("Best scenario", best["scenario"] if best is not None else "none")
if best is not None and baseline_row is not None:
    improvement = round(float(best["total_pnl"]) - float(baseline_row["total_pnl"]), 2)
    c4.metric("Best vs baseline", f"£{improvement}")
else:
    c4.metric("Best vs baseline", "n/a")

tabs = st.tabs([
    "Scenario comparison",
    "Rule diagnostics",
    "Trade-level detail",
    "Path type comparison",
    "Recommendations",
])

with tabs[0]:
    st.subheader("Exit scenario comparison")
    st.write("This compares alternative exit-management ideas against the current fixed +1 target / -2 stop baseline.")
    st.dataframe(summary, width="stretch", hide_index=True)

    if {"scenario", "total_pnl"}.issubset(summary.columns):
        chart = summary.set_index("scenario")[["total_pnl"]]
        st.bar_chart(chart, width="stretch")

    if {"scenario", "strike_rate"}.issubset(summary.columns):
        st.subheader("Strike rate by scenario")
        st.bar_chart(summary.set_index("scenario")[["strike_rate"]], width="stretch")

with tabs[1]:
    st.subheader("Rule diagnostics")
    st.write("These are not rules to activate yet. They identify recurring situations that deserve attention, because apparently evidence is useful after all.")
    if rules.empty:
        st.info("No rule diagnostics available.")
    else:
        st.dataframe(rules, width="stretch", hide_index=True)
        if {"rule", "baseline_avg_pnl"}.issubset(rules.columns):
            st.bar_chart(rules.set_index("rule")[["baseline_avg_pnl"]], width="stretch")

with tabs[2]:
    st.subheader("Trade-level scenario detail")
    scenarios = sorted(detail["scenario"].dropna().unique().tolist()) if "scenario" in detail else []
    selected = st.multiselect("Scenario filter", scenarios, default=scenarios[:1] if scenarios else [])
    view = detail.copy()
    if selected:
        view = view[view["scenario"].isin(selected)]

    path_types = sorted(view["path_type"].dropna().unique().tolist()) if "path_type" in view else []
    selected_paths = st.multiselect("Path type filter", path_types, default=[])
    if selected_paths:
        view = view[view["path_type"].isin(selected_paths)]

    cols = [
        "trade_id", "scenario", "scenario_result", "scenario_pnl", "outcome_class",
        "path_type", "event_name", "market_name", "runner_name", "entry_price",
        "duration_minutes", "mfe_ticks", "mae_ticks", "first_target_time_minutes",
        "first_stop_time_minutes", "spread_shock", "liquidity_fade",
        "spread_widened_by", "depth_fade_percent", "went_minus_1",
        "recovered_to_entry_after_minus_1", "recovered_to_target_after_minus_1",
        "scenario_reason",
    ]
    present = [c for c in cols if c in view.columns]
    st.dataframe(view[present].head(2000), width="stretch", hide_index=True)

with tabs[3]:
    st.subheader("Path type behaviour by scenario")
    if detail.empty:
        st.info("No detail rows available.")
    else:
        grouped = detail.groupby(["scenario", "path_type"]).agg(
            trades=("trade_id", "count"),
            total_pnl=("scenario_pnl", "sum"),
            avg_pnl=("scenario_pnl", "mean"),
            avg_mfe=("mfe_ticks", "mean"),
            avg_mae=("mae_ticks", "mean"),
        ).reset_index()
        for col in ["total_pnl", "avg_pnl", "avg_mfe", "avg_mae"]:
            grouped[col] = grouped[col].round(3)
        st.dataframe(grouped.sort_values(["scenario", "total_pnl"], ascending=[True, False]), width="stretch", hide_index=True)

with tabs[4]:
    st.subheader("Generated recommendations")
    if recommendations:
        st.json(recommendations)
    else:
        st.info("No recommendation JSON found.")

    st.warning(
        "Research-only. Do not apply adaptive exits to live or paper execution until the rule beats baseline over a much larger sample. "
        "One good batch is not intelligence; it is sometimes just luck wearing a tie."
    )
