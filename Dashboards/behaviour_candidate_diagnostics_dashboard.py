
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Behaviour-Aware Candidate Diagnostics v12.5", page_icon="🐎", layout="wide")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name.lower() == "dashboards" else HERE
EXPORTS = ROOT / "Exports"

DETAIL_CSV = "behaviour_candidate_diagnostics_detail.csv"
SUMMARY_CSV = "behaviour_candidate_diagnostics_summary.csv"
RISK_FACTORS_CSV = "behaviour_candidate_risk_factors.csv"
TRADE_LINK_CSV = "paper_trade_entry_behaviour_link.csv"
RECOMMENDATIONS_JSON = "behaviour_candidate_diagnostics_recommendations.json"


def load_csv(name: str) -> pd.DataFrame:
    for path in [ROOT / name, EXPORTS / name]:
        if path.exists() and path.stat().st_size > 0:
            try:
                return pd.read_csv(path)
            except Exception as exc:
                st.warning(f"Could not read {name}: {exc}")
                return pd.DataFrame()
    return pd.DataFrame()


def load_json(name: str) -> Dict[str, Any]:
    for path in [ROOT / name, EXPORTS / name]:
        if path.exists() and path.stat().st_size > 0:
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except Exception as exc:
                st.warning(f"Could not read {name}: {exc}")
                return {}
    return {}


def pct_metric(df: pd.DataFrame, col: str) -> str:
    if df.empty or col not in df.columns:
        return "0%"
    return f"{pd.to_numeric(df[col], errors='coerce').mean():.1f}%"


st.title("🐎 Behaviour-Aware Candidate Diagnostics v12.5")
st.caption("Research-only diagnostics linking entry conditions to later path behaviour. No scanner or trading logic is changed, because madness apparently needs paperwork now.")

summary = load_csv(SUMMARY_CSV)
detail = load_csv(DETAIL_CSV)
factors = load_csv(RISK_FACTORS_CSV)
trade_link = load_csv(TRADE_LINK_CSV)
recs = load_json(RECOMMENDATIONS_JSON)

if detail.empty and summary.empty:
    st.warning("Diagnostics files not found. Run: python Engines/behaviour_candidate_diagnostics_engine.py")
    st.stop()

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Candidate rows", len(detail))
m2.metric("Profiles", summary["behaviour_candidate_profile"].nunique() if not summary.empty and "behaviour_candidate_profile" in summary else 0)
m3.metric("Risk factors", len(factors))
m4.metric("Paper-trade links", len(trade_link))
if not detail.empty and "behaviour_false_positive_risk_score" in detail.columns:
    m5.metric("Avg FP risk", round(pd.to_numeric(detail["behaviour_false_positive_risk_score"], errors="coerce").mean(), 1))
else:
    m5.metric("Avg FP risk", 0)

tabs = st.tabs([
    "Profile summary",
    "Risk factors",
    "Candidate detail",
    "Paper-trade links",
    "Recommendations",
    "Interpretation",
])

with tabs[0]:
    st.subheader("Candidate behaviour profile summary")
    if summary.empty:
        st.info("No summary available.")
    else:
        st.dataframe(summary, width="stretch", hide_index=True)
        chart_cols = [c for c in ["target_1_rate", "stop_first_no_relief_proxy_rate", "avg_behaviour_false_positive_risk"] if c in summary.columns]
        if chart_cols and "behaviour_candidate_profile" in summary.columns:
            view = summary.copy()
            view["label"] = view["behaviour_candidate_profile"].astype(str) + " | " + view["behaviour_risk_band"].astype(str)
            st.bar_chart(view.set_index("label")[chart_cols], width="stretch")

with tabs[1]:
    st.subheader("Which entry conditions are associated with risk?")
    if factors.empty:
        st.info("No risk factor summary available.")
    else:
        st.dataframe(factors, width="stretch", hide_index=True)
        chart_cols = [c for c in ["target_rate_lift", "stop_rate_change", "stop_first_no_relief_proxy_rate"] if c in factors.columns]
        if chart_cols and "factor" in factors.columns:
            st.bar_chart(factors.set_index("factor")[chart_cols], width="stretch")

with tabs[2]:
    st.subheader("Candidate diagnostic detail")
    view = detail.copy()
    if not view.empty:
        profile_options = sorted(view["behaviour_candidate_profile"].dropna().unique().tolist()) if "behaviour_candidate_profile" in view else []
        band_options = sorted(view["behaviour_risk_band"].dropna().unique().tolist()) if "behaviour_risk_band" in view else []
        c1, c2, c3 = st.columns(3)
        with c1:
            profiles = st.multiselect("Profile", profile_options, default=profile_options[:]) if profile_options else []
        with c2:
            bands = st.multiselect("Risk band", band_options, default=band_options[:]) if band_options else []
        with c3:
            max_rows = st.slider("Rows", 100, 3000, 1000, step=100)
        if profiles:
            view = view[view["behaviour_candidate_profile"].isin(profiles)]
        if bands:
            view = view[view["behaviour_risk_band"].isin(bands)]
        cols = [
            "behaviour_candidate_profile", "behaviour_risk_band", "behaviour_false_positive_risk_score",
            "behaviour_confidence_score", "observed_behaviour_proxy", "quality_grade", "quality_score",
            "event_name", "market_name", "runner_name", "minutes_to_start", "best_back", "best_lay",
            "spread_ticks", "spread_percent", "momentum_ticks", "acceleration_ticks", "total_matched",
            "hit_1_tick_target", "hit_1_tick_stop", "max_favourable_ticks", "max_adverse_ticks", "final_ticks",
            "positive_behaviour_diagnostic_flags", "risk_behaviour_diagnostic_flags",
        ]
        present = [c for c in cols if c in view.columns]
        if "behaviour_false_positive_risk_score" in view.columns:
            view = view.sort_values("behaviour_false_positive_risk_score", ascending=False)
        st.dataframe(view[present].head(max_rows), width="stretch", hide_index=True)

with tabs[3]:
    st.subheader("Paper trades linked back to entry diagnostics")
    if trade_link.empty:
        st.info("No paper-trade link rows available yet. This usually means no matching candidates were found within 10 minutes of trade entry, or the candidates table is empty.")
    else:
        st.dataframe(trade_link, width="stretch", hide_index=True)
        if {"candidate_profile", "actual_net_profit"}.issubset(trade_link.columns):
            agg = trade_link.copy()
            agg["actual_net_profit"] = pd.to_numeric(agg["actual_net_profit"], errors="coerce").fillna(0)
            grouped = agg.groupby(["candidate_profile", "candidate_risk_band"], dropna=False).agg(
                trades=("trade_id", "count"),
                pnl=("actual_net_profit", "sum"),
                avg_risk=("candidate_false_positive_risk_score", "mean"),
            ).reset_index()
            grouped["pnl"] = grouped["pnl"].round(2)
            grouped["avg_risk"] = grouped["avg_risk"].round(1)
            st.subheader("Linked trade summary")
            st.dataframe(grouped, width="stretch", hide_index=True)

with tabs[4]:
    st.subheader("Generated recommendations")
    st.json(recs if recs else {"status": "No recommendation JSON found"})

with tabs[5]:
    st.subheader("How to use this")
    st.write("This dashboard is for finding entry conditions that later behave like clean continuations or false positives. It is not a live filter yet.")
    st.markdown(
        """
        **What matters most right now:**
        
        - Look for profiles with high `stop_first_no_relief_proxy_rate`.
        - Compare those against the `risk_behaviour_diagnostic_flags` column.
        - If the same flags keep appearing across several days, they become candidates for future *paper-only* entry penalties.
        - Do not use a single run to hard-filter trades. That would be confidence theatre with a spreadsheet hat.
        """
    )
