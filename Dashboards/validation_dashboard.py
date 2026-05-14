
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

DETAIL_CSV = "quality_outcome_validation_detail.csv"
SUMMARY_CSV = "quality_outcome_validation_summary.csv"
COMPONENT_CSV = "quality_component_validation_summary.csv"

st.set_page_config(page_title="Betfair Outcome Validation", page_icon="🐎", layout="wide")

st.title("🐎 Betfair Outcome Validation v8")
st.caption("Checks whether high quality scores actually predict better price movement. Finally, the bot must defend its opinions.")

if not Path(SUMMARY_CSV).exists() or not Path(DETAIL_CSV).exists():
    st.warning("Validation files not found. Run: python outcome_validation_engine.py")
    st.stop()

summary = pd.read_csv(SUMMARY_CSV)
detail = pd.read_csv(DETAIL_CSV)

if Path(COMPONENT_CSV).exists():
    component = pd.read_csv(COMPONENT_CSV)
else:
    component = pd.DataFrame()

c1, c2, c3, c4 = st.columns(4)
validated = detail[detail["outcome_status"] != "NO_FUTURE_DATA"]
c1.metric("Validated rows", len(validated))
a_rows = detail[detail["quality_grade"] == "A"] if "quality_grade" in detail else pd.DataFrame()
c2.metric("A-grade rows", len(a_rows))

if not a_rows.empty:
    c3.metric("A target 1-tick rate", f"{round(a_rows['hit_1_tick_target'].mean() * 100, 1)}%")
    c4.metric("A avg final ticks", round(a_rows["final_ticks"].mean(), 2))
else:
    c3.metric("A target 1-tick rate", "0%")
    c4.metric("A avg final ticks", 0)

tabs = st.tabs(["Grade validation", "Component validation", "Validated candidates", "False positives"])

with tabs[0]:
    st.subheader("Does grade predict outcome?")
    st.dataframe(summary, width="stretch", hide_index=True)

    if {"quality_grade", "target_1_rate"}.issubset(summary.columns):
        st.bar_chart(summary.set_index("quality_grade")["target_1_rate"], width="stretch")

    st.write(
        "Best sign: A-grade should have a higher target rate and better average final ticks than B, C, D, and REJECT. "
        "If not, the scoring model is just wearing a fancy hat."
    )

with tabs[1]:
    st.subheader("Which score components actually matter?")
    if component.empty:
        st.info("No component validation summary available.")
    else:
        st.dataframe(component, width="stretch", hide_index=True)
        if {"component", "target_rate_difference"}.issubset(component.columns):
            st.bar_chart(component.set_index("component")["target_rate_difference"], width="stretch")

with tabs[2]:
    st.subheader("Validated candidate detail")
    cols = [
        "quality_grade", "quality_score", "outcome_status", "first_hit",
        "hit_1_tick_target", "hit_2_tick_target", "hit_1_tick_stop",
        "max_favourable_ticks", "max_adverse_ticks", "final_ticks",
        "time_to_1_tick_target_minutes", "event_name", "market_name",
        "runner_name", "minutes_to_start", "best_back", "spread_ticks",
        "momentum_ticks", "acceleration_ticks", "positive_reasons", "negative_reasons"
    ]
    present = [c for c in cols if c in detail.columns]

    grades = sorted(detail["quality_grade"].dropna().unique().tolist()) if "quality_grade" in detail else []
    selected = st.multiselect("Grade filter", grades, default=grades)

    view = detail[detail["quality_grade"].isin(selected)] if selected and "quality_grade" in detail else detail
    st.dataframe(view[present].head(1000), width="stretch", hide_index=True)

with tabs[3]:
    st.subheader("False positives")
    st.write("These scored well but hit stop or drifted. This is where we learn what the bot is overvaluing.")

    false_pos = detail[
        (detail["quality_grade"].isin(["A", "B"])) &
        (detail["outcome_status"].isin(["STOP_ONLY", "DRIFTED_NOT_STOP"]))
    ].copy()

    cols = [
        "quality_grade", "quality_score", "outcome_status", "event_name",
        "market_name", "runner_name", "minutes_to_start", "best_back",
        "spread_ticks", "momentum_ticks", "acceleration_ticks",
        "max_favourable_ticks", "max_adverse_ticks", "final_ticks",
        "positive_reasons", "negative_reasons"
    ]
    present = [c for c in cols if c in false_pos.columns]
    st.dataframe(false_pos[present].head(500), width="stretch", hide_index=True)
