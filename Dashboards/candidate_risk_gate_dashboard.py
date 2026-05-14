from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent if HERE.name.lower() == "dashboards" else HERE
EXPORTS_DIR = PROJECT_ROOT / "Exports"

SUMMARY_CSV = "candidate_risk_gate_simulation_summary.csv"
DETAIL_CSV = "candidate_risk_gate_simulation_detail.csv"
RULES_CSV = "candidate_risk_gate_rules.csv"
PAPER_CSV = "candidate_risk_gate_paper_trade_simulation.csv"
RECOMMENDATIONS_JSON = "candidate_risk_gate_recommendations.json"

st.set_page_config(page_title="Betfair Risk Gate Simulation", page_icon="🐎", layout="wide")


def load_csv(name: str) -> pd.DataFrame:
    for path in [PROJECT_ROOT / name, EXPORTS_DIR / name]:
        if path.exists() and path.stat().st_size > 0:
            try:
                return pd.read_csv(path)
            except Exception:
                return pd.DataFrame()
    return pd.DataFrame()


def load_json(name: str) -> dict:
    for path in [PROJECT_ROOT / name, EXPORTS_DIR / name]:
        if path.exists() and path.stat().st_size > 0:
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception:
                return {}
    return {}


st.title("🐎 Candidate Risk Gate Simulation v12.6")
st.caption("Research-only simulation of behaviour-aware gates. It does not alter the scanner, paper trading, or live logic. Annoying restraint, but useful.")

summary = load_csv(SUMMARY_CSV)
detail = load_csv(DETAIL_CSV)
rules = load_csv(RULES_CSV)
paper = load_csv(PAPER_CSV)
recommendations = load_json(RECOMMENDATIONS_JSON)

if summary.empty:
    st.warning("Simulation files not found. Run: .\\run_v12_6_candidate_risk_gate_simulation.bat")
    st.stop()

best = summary.iloc[0]

c1, c2, c3, c4 = st.columns(4)
c1.metric("Gate scenarios", len(summary))
c2.metric("Best gate", str(best.get("gate_name", "unknown"))[:28])
c3.metric("Target lift", f"{best.get('target_rate_change', 0)}%")
c4.metric("Kept signals", f"{best.get('kept_signals', 0)} / {best.get('base_signals', 0)}")

c5, c6, c7, c8 = st.columns(4)
c5.metric("No-relief change", f"{best.get('stop_no_relief_rate_change', 0)}%")
c6.metric("Avg final tick change", best.get("avg_final_ticks_change", 0))
c7.metric("Simulation score", best.get("simulation_score", 0))
c8.metric("Kept %", f"{best.get('kept_pct', 0)}%")

tabs = st.tabs([
    "Scenario comparison",
    "Blocked vs kept detail",
    "Paper-trade simulation",
    "Candidate gate rules",
    "Recommendations",
])

with tabs[0]:
    st.subheader("Risk gate scenario comparison")
    cols = [
        "gate_name", "kept_signals", "blocked_signals", "kept_pct",
        "target_1_rate_before", "target_1_rate_after", "target_rate_change",
        "stop_first_no_relief_before", "stop_first_no_relief_after", "stop_no_relief_rate_change",
        "avg_final_ticks_before", "avg_final_ticks_after", "avg_final_ticks_change",
        "blocked_target_1_rate", "blocked_stop_first_no_relief_rate", "simulation_score", "description",
    ]
    present = [c for c in cols if c in summary.columns]
    st.dataframe(summary[present], width="stretch", hide_index=True)

    chart_cols = ["target_rate_change", "stop_no_relief_rate_change", "avg_final_ticks_change"]
    present_chart = [c for c in chart_cols if c in summary.columns]
    if present_chart:
        chart = summary.set_index("gate_name")[present_chart].copy()
        st.bar_chart(chart, width="stretch")

with tabs[1]:
    st.subheader("Inspect kept and blocked candidates")
    if detail.empty:
        st.info("No simulation detail available.")
    else:
        gate_names = sorted(detail["gate_name"].dropna().unique().tolist()) if "gate_name" in detail else []
        selected_gate = st.selectbox("Gate", gate_names, index=0 if gate_names else None)
        action = st.radio("Action", ["KEEP", "BLOCK"], horizontal=True)
        view = detail.copy()
        if selected_gate:
            view = view[view["gate_name"] == selected_gate]
        if "gate_action" in view.columns:
            view = view[view["gate_action"] == action]
        cols = [
            "gate_action", "behaviour_candidate_profile", "behaviour_risk_band",
            "behaviour_false_positive_risk_score", "quality_score", "quality_grade",
            "hit_1_tick_target", "hit_1_tick_stop", "observed_behaviour_proxy", "final_ticks",
            "max_favourable_ticks", "max_adverse_ticks", "minutes_to_start", "best_back",
            "spread_ticks", "spread_percent", "momentum_ticks", "acceleration_ticks",
            "total_matched", "risk_behaviour_diagnostic_flags", "positive_behaviour_diagnostic_flags",
            "event_name", "market_name", "runner_name", "scan_time_utc",
        ]
        present = [c for c in cols if c in view.columns]
        st.dataframe(view[present].head(2000), width="stretch", hide_index=True)

with tabs[2]:
    st.subheader("Paper-trade linked simulation")
    st.write("This uses paper-trade-linked diagnostic rows when available. It is usually smaller than the candidate research set.")
    if paper.empty:
        st.info("No paper-trade gate simulation file found. The engine still produced candidate-level simulation.")
    else:
        st.dataframe(paper, width="stretch", hide_index=True)
        if {"gate_name", "target_rate_change"}.issubset(paper.columns):
            st.bar_chart(paper.set_index("gate_name")[["target_rate_change", "avg_final_ticks_change"]], width="stretch")

with tabs[3]:
    st.subheader("Candidate gate rule notes")
    if rules.empty:
        st.info("No rule file available.")
    else:
        st.dataframe(rules, width="stretch", hide_index=True)

with tabs[4]:
    st.subheader("Research recommendations")
    st.json(recommendations if recommendations else {"status": "No recommendations JSON found"})
    st.warning("Do not apply these gates to scanner logic until they remain stable over multiple research runs and regions. Yes, patience again. Horrific.")
