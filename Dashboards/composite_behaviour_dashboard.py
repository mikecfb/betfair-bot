from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Betfair Composite Behaviour v12.1", page_icon="🐎", layout="wide")

DETAIL = Path("composite_behaviour_detail.csv")
SUMMARY = Path("composite_behaviour_summary.csv")
FALSE_POS = Path("composite_false_positive_signatures.csv")
RECS = Path("composite_behaviour_recommendations.json")


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.warning(f"Could not read {path.name}: {exc}")
        return pd.DataFrame()


def read_json(path: Path) -> Dict[str, Any]:
    if not path.exists() or path.stat().st_size == 0:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        st.warning(f"Could not read {path.name}: {exc}")
        return {}


detail = read_csv(DETAIL)
summary = read_csv(SUMMARY)
false_pos = read_csv(FALSE_POS)
recs = read_json(RECS)

st.title("🐎 Composite Behaviour Scoring v12.1")
st.caption("Scores trade paths by speed, heat, spread stability, liquidity stability and momentum persistence. Research only. The bot is still on a leash, thankfully.")

if detail.empty or summary.empty:
    st.warning("Composite behaviour files not found. Run: python composite_behaviour_engine.py")
    st.stop()

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Trades scored", len(detail))
c2.metric("Avg behaviour score", round(pd.to_numeric(detail["composite_behaviour_score"], errors="coerce").mean(), 1))
c3.metric("A behaviour", int((detail["composite_behaviour_grade"] == "A_BEHAVIOUR").sum()) if "composite_behaviour_grade" in detail else 0)
c4.metric("Behaviour types", detail["composite_behaviour_type"].nunique() if "composite_behaviour_type" in detail else 0)
if "actual_net_profit" in detail:
    c5.metric("Actual P/L", f"£{pd.to_numeric(detail['actual_net_profit'], errors='coerce').fillna(0).sum():.2f}")
else:
    c5.metric("Actual P/L", "n/a")

tabs = st.tabs([
    "Behaviour summary",
    "Best path examples",
    "False-positive signatures",
    "Component analysis",
    "Trade detail",
    "Recommendations",
])

with tabs[0]:
    st.subheader("Composite behaviour type performance")
    st.dataframe(summary, width="stretch", hide_index=True)
    if {"composite_behaviour_type", "avg_behaviour_score"}.issubset(summary.columns):
        chart = summary.copy()
        chart["avg_behaviour_score"] = pd.to_numeric(chart["avg_behaviour_score"], errors="coerce")
        st.bar_chart(chart.set_index("composite_behaviour_type")["avg_behaviour_score"], width="stretch")

with tabs[1]:
    st.subheader("Best behaviour examples")
    best_types = ["ELITE_FAST_CLEAN", "CLEAN_CONTINUATION", "OPEN_PROMISING"]
    view = detail[detail["composite_behaviour_type"].isin(best_types)].copy()
    if view.empty:
        view = detail.sort_values("composite_behaviour_score", ascending=False).head(50)
    cols = [
        "trade_id", "composite_behaviour_type", "composite_behaviour_score", "actual_result",
        "event_name", "market_name", "runner_name", "entry_price", "duration_minutes",
        "time_to_target_minutes", "mfe_ticks", "mae_ticks", "spread_widened_by",
        "depth_fade_percent", "actual_net_profit", "positive_behaviour_notes", "risk_behaviour_notes",
    ]
    st.dataframe(view[[c for c in cols if c in view.columns]].head(200), width="stretch", hide_index=True)

with tabs[2]:
    st.subheader("False-positive signatures")
    st.write("These are research clues for future filters or management rules. Do not hard-code them from tiny samples, unless you enjoy losing money with confidence.")
    if false_pos.empty:
        st.info("No false-positive signature summary found.")
    else:
        st.dataframe(false_pos, width="stretch", hide_index=True)
        if {"signature", "total_actual_pnl"}.issubset(false_pos.columns):
            chart = false_pos.copy()
            chart["total_actual_pnl"] = pd.to_numeric(chart["total_actual_pnl"], errors="coerce")
            st.bar_chart(chart.set_index("signature")["total_actual_pnl"], width="stretch")

with tabs[3]:
    st.subheader("Score component averages by behaviour type")
    component_cols = [
        "speed_score", "adverse_pressure_score", "favourable_excursion_score",
        "spread_stability_score", "liquidity_stability_score", "momentum_persistence_score",
    ]
    present = [c for c in component_cols if c in detail.columns]
    if present:
        comp = detail.groupby("composite_behaviour_type")[present + ["composite_behaviour_score"]].mean().round(1).reset_index()
        comp = comp.sort_values("composite_behaviour_score", ascending=False)
        st.dataframe(comp, width="stretch", hide_index=True)
    st.subheader("Grade distribution")
    if "composite_behaviour_grade" in detail:
        grade_counts = detail["composite_behaviour_grade"].value_counts().rename_axis("grade").reset_index(name="count")
        st.dataframe(grade_counts, width="stretch", hide_index=True)
        st.bar_chart(grade_counts.set_index("grade")["count"], width="stretch")

with tabs[4]:
    st.subheader("All scored trades")
    type_filter = st.multiselect(
        "Behaviour type filter",
        sorted(detail["composite_behaviour_type"].dropna().unique().tolist()),
        default=sorted(detail["composite_behaviour_type"].dropna().unique().tolist()),
    )
    view = detail[detail["composite_behaviour_type"].isin(type_filter)] if type_filter else detail
    cols = [
        "trade_id", "composite_behaviour_grade", "composite_behaviour_type", "composite_behaviour_score",
        "actual_result", "event_name", "market_name", "runner_name", "entry_price",
        "duration_minutes", "time_to_target_minutes", "time_to_stop_minutes", "mfe_ticks", "mae_ticks",
        "final_ticks", "spread_widened_by", "liquidity_change", "depth_fade_percent",
        "actual_net_profit", "positive_behaviour_notes", "risk_behaviour_notes",
    ]
    st.dataframe(view[[c for c in cols if c in view.columns]].head(2000), width="stretch", hide_index=True)

with tabs[5]:
    st.subheader("Research recommendations")
    if recs:
        st.json(recs)
    else:
        st.info("No recommendation JSON found.")
    st.warning("Composite behaviour scoring is a research layer. It should influence investigation first, not live automation.")
