from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

OUT = Path("Exports/RegionHostilityResearch_v19_2")
SUMMARY = OUT / "region_hostility_summary_v19_2.json"
SCORES = OUT / "region_hostility_scores_v19_2.csv"

st.set_page_config(page_title="Region Hostility Research v19.2", layout="wide")
st.title("Region Hostility Research v19.2")
st.caption("AUS remains discovery-only unless the evidence improves. The dashboard is here to explain failure, not bully markets into behaving.")


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)

summary = read_json(SUMMARY)
scores = read_csv(SCORES)

if not summary:
    st.error("No region hostility summary found. Run the v19.2 runner first.")
    st.stop()

st.info(summary.get("aus_posture", "AUS remains research-only."))

if scores.empty:
    st.warning("No region hostility scores available.")
else:
    cols = st.columns(3)
    if "region" in scores.columns:
        for idx, row in scores.iterrows():
            with cols[idx % 3]:
                st.metric(f"{row['region']} hostility", row.get("combined_hostility_score", 0))
                st.caption(row.get("region_research_verdict", "UNKNOWN"))
    st.subheader("Region hostility table")
    st.dataframe(scores, use_container_width=True, hide_index=True)
    if "combined_hostility_score" in scores.columns:
        st.bar_chart(scores.set_index("region")[["combined_hostility_score"]])

st.subheader("Safety")
st.json(summary.get("safety", {}))
