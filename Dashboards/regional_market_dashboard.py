from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Betfair Regional Market Intelligence v12.2", page_icon="🌍", layout="wide")

ROOT = Path(__file__).resolve().parent


def read_csv(name: str) -> pd.DataFrame:
    path = ROOT / name
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.warning(f"Could not read {name}: {exc}")
        return pd.DataFrame()


def read_json(name: str) -> Dict[str, Any]:
    path = ROOT / name
    if not path.exists() or path.stat().st_size == 0:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        st.warning(f"Could not read {name}: {exc}")
        return {}


market_map = read_csv("market_region_map.csv")
summary = read_csv("regional_market_summary.csv")
behaviour = read_csv("regional_behaviour_summary.csv")
false_pos = read_csv("regional_false_positive_summary.csv")
recommendations = read_json("regional_market_recommendations.json")

st.title("🌍 Betfair Regional Market Intelligence v12.2")
st.caption("Separates market behaviour by region so UK/IE, Australia, USA and minor markets do not get blended into statistical soup.")

if summary.empty and market_map.empty:
    st.warning("Regional files not found. Run: python market_region_engine.py")
    st.stop()

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Mapped markets", len(market_map))
if not market_map.empty and "market_region" in market_map.columns:
    c2.metric("Regions", market_map["market_region"].nunique())
    c3.metric("Unknown markets", int((market_map["market_region"].astype(str) == "UNKNOWN").sum()))
else:
    c2.metric("Regions", 0)
    c3.metric("Unknown markets", 0)
if not summary.empty:
    c4.metric("Paper trades", int(pd.to_numeric(summary.get("paper_trades", 0), errors="coerce").fillna(0).sum()))
    c5.metric("Closed trades", int(pd.to_numeric(summary.get("closed_trades", 0), errors="coerce").fillna(0).sum()))
else:
    c4.metric("Paper trades", 0)
    c5.metric("Closed trades", 0)

tabs = st.tabs([
    "Regional summary",
    "Behaviour by region",
    "Market map",
    "Unknown / overrides",
    "False positives",
    "Recommendations",
])

with tabs[0]:
    st.subheader("Regional research summary")
    st.write("This is where we check whether international markets should be separate models. Spoiler: probably yes, because markets have personalities, unfortunately.")
    st.dataframe(summary, width="stretch", hide_index=True)
    if not summary.empty and {"market_region", "paper_trades"}.issubset(summary.columns):
        chart = summary.copy()
        chart["paper_trades"] = pd.to_numeric(chart["paper_trades"], errors="coerce")
        st.bar_chart(chart.set_index("market_region")["paper_trades"], width="stretch")
    if not summary.empty and {"market_region", "strike_rate"}.issubset(summary.columns):
        chart = summary.copy()
        chart["strike_rate"] = pd.to_numeric(chart["strike_rate"], errors="coerce")
        st.bar_chart(chart.set_index("market_region")["strike_rate"], width="stretch")

with tabs[1]:
    st.subheader("Composite behaviour split by region")
    if behaviour.empty:
        st.info("No regional behaviour summary yet. Run composite_behaviour_engine.py first, then market_region_engine.py.")
    else:
        regions = sorted(behaviour["market_region"].dropna().astype(str).unique().tolist()) if "market_region" in behaviour else []
        selected = st.multiselect("Region filter", regions, default=regions)
        view = behaviour[behaviour["market_region"].isin(selected)] if selected and "market_region" in behaviour else behaviour
        st.dataframe(view, width="stretch", hide_index=True)
        if {"composite_behaviour_type", "total_pnl"}.issubset(view.columns):
            chart = view.copy()
            chart["label"] = chart["market_region"].astype(str) + " | " + chart["composite_behaviour_type"].astype(str)
            chart["total_pnl"] = pd.to_numeric(chart["total_pnl"], errors="coerce")
            st.bar_chart(chart.set_index("label")["total_pnl"], width="stretch")

with tabs[2]:
    st.subheader("Market region map")
    st.write("This map is built from event/venue text plus optional manual overrides. Unknown is safer than fake confidence, despite human tradition.")
    st.dataframe(market_map, width="stretch", hide_index=True)
    if not market_map.empty and "market_region" in market_map.columns:
        st.write("Region counts")
        counts = market_map["market_region"].fillna("UNKNOWN").value_counts().reset_index()
        counts.columns = ["market_region", "markets"]
        st.dataframe(counts, width="stretch", hide_index=True)

with tabs[3]:
    st.subheader("Unknown venues and manual overrides")
    unknown = market_map[market_map["market_region"].astype(str) == "UNKNOWN"].copy() if not market_map.empty and "market_region" in market_map else pd.DataFrame()
    if unknown.empty:
        st.success("No unknown markets currently mapped. Suspiciously tidy, but we accept small miracles.")
    else:
        st.warning("These markets could not be confidently mapped. Add recurring ones to market_region_overrides.csv.")
        st.dataframe(unknown, width="stretch", hide_index=True)
        st.code("market_id,market_country,market_region,note\n1.23456789,AU,AUS,manual venue mapping", language="text")

with tabs[4]:
    st.subheader("Regional false-positive signatures")
    if false_pos.empty:
        st.info("No regional false-positive file yet.")
    else:
        st.dataframe(false_pos, width="stretch", hide_index=True)

with tabs[5]:
    st.subheader("Recommendations")
    if recommendations:
        st.json(recommendations)
        for rec in recommendations.get("recommendations", []):
            st.write(f"• {rec}")
    else:
        st.info("No recommendation JSON found yet.")

st.warning("v12.2 is research infrastructure. It does not justify live-money trading. Humanity remains on paper mode until further notice.")
