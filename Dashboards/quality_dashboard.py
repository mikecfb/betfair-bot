
from __future__ import annotations

from pathlib import Path
import pandas as pd
import streamlit as st

QUALITY_CANDIDATES_CSV = "quality_candidates.csv"
QUALITY_SUMMARY_CSV = "quality_score_summary.csv"

st.set_page_config(page_title="Betfair Quality Lab", page_icon="🐎", layout="wide")

st.title("🐎 Betfair Candidate Quality Lab v7")
st.caption("Ranks raw market snapshots by quality so we can see promising near-misses instead of only approved candidates. Less mystical, more useful.")

if not Path(QUALITY_CANDIDATES_CSV).exists():
    st.warning("quality_candidates.csv not found. Run: python candidate_quality_engine.py")
    st.stop()

candidates = pd.read_csv(QUALITY_CANDIDATES_CSV)

if Path(QUALITY_SUMMARY_CSV).exists():
    summary = pd.read_csv(QUALITY_SUMMARY_CSV)
else:
    summary = pd.DataFrame()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Quality rows", len(candidates))
c2.metric("A-grade", int((candidates["quality_grade"] == "A").sum()) if "quality_grade" in candidates else 0)
c3.metric("B-grade", int((candidates["quality_grade"] == "B").sum()) if "quality_grade" in candidates else 0)
c4.metric("Top score", candidates["quality_score"].max() if "quality_score" in candidates else 0)

tabs = st.tabs(["Leaderboard", "Grade summary", "Score components", "Near misses"])

with tabs[0]:
    st.subheader("Top ranked quality candidates")
    grade_filter = st.multiselect(
        "Grade filter",
        sorted(candidates["quality_grade"].dropna().unique().tolist()),
        default=["A", "B", "C"] if set(["A", "B", "C"]).issubset(set(candidates["quality_grade"].unique())) else [],
    )

    view = candidates.copy()
    if grade_filter:
        view = view[view["quality_grade"].isin(grade_filter)]

    cols = [
        "quality_grade", "quality_score", "scan_time_utc", "event_name", "market_name",
        "runner_name", "minutes_to_start", "best_back", "best_lay",
        "spread_ticks", "spread_percent", "total_matched",
        "price_direction", "momentum_ticks", "acceleration_ticks",
        "projected_one_tick_profit", "positive_reasons", "negative_reasons"
    ]
    present = [c for c in cols if c in view.columns]
    st.dataframe(view[present].head(500), width="stretch", hide_index=True)

with tabs[1]:
    st.subheader("Quality grade summary")
    if summary.empty:
        st.info("No summary available.")
    else:
        st.dataframe(summary, width="stretch", hide_index=True)
        if {"quality_grade", "count"}.issubset(summary.columns):
            st.bar_chart(summary.set_index("quality_grade")["count"], width="stretch")

with tabs[2]:
    st.subheader("Score component averages")
    component_cols = [
        "adaptive_time_score", "adaptive_odds_score", "spread_score",
        "liquidity_score", "depth_score", "momentum_score",
        "acceleration_score", "profit_score"
    ]
    present = [c for c in component_cols if c in candidates.columns]
    if present:
        comp = candidates.groupby("quality_grade")[present].mean().round(1).reset_index()
        st.dataframe(comp, width="stretch", hide_index=True)

with tabs[3]:
    st.subheader("Near misses")
    st.write("These are runners scoring 55-64. They are interesting because they nearly qualify but fail one or two components.")
    near = candidates[(candidates["quality_score"] >= 55) & (candidates["quality_score"] < 65)].copy()
    cols = [
        "quality_grade", "quality_score", "event_name", "market_name", "runner_name",
        "minutes_to_start", "best_back", "spread_ticks", "momentum_ticks",
        "positive_reasons", "negative_reasons"
    ]
    present = [c for c in cols if c in near.columns]
    st.dataframe(near[present].head(500), width="stretch", hide_index=True)
