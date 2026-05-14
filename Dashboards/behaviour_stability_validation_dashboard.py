from __future__ import annotations
from pathlib import Path
import json
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1] if Path(__file__).resolve().parent.name.lower()=="dashboards" else Path.cwd()
EXPORTS = ROOT/"Exports"

def load_csv(name):
    for p in [ROOT/name, EXPORTS/name]:
        if p.exists():
            return pd.read_csv(p)
    return pd.DataFrame()

def load_json(name):
    for p in [ROOT/name, EXPORTS/name]:
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except Exception:
                return {}
    return {}

st.set_page_config(page_title="Behaviour Stability Validation v12.9", page_icon="🐎", layout="wide")
st.title("🐎 Behaviour Stability Validation v12.9")
st.caption("Checks whether behaviour patterns survive across days, meetings, regions and rule buckets. Research-only.")

detail = load_csv("behaviour_stability_detail.csv")
summary = load_csv("behaviour_stability_summary.csv")
rules = load_csv("behaviour_stability_rule_validation.csv")
recs = load_json("behaviour_stability_recommendations.json")

if detail.empty and summary.empty:
    st.warning("No v12.9 outputs found. Run: .\\run_v12_9_behaviour_stability_validation.bat")
    st.stop()

c1,c2,c3,c4 = st.columns(4)
c1.metric("Bucket rows", len(detail))
c2.metric("Stability dimensions", len(summary))
if not rules.empty and "avg_pnl_lift" in rules:
    best = rules.sort_values("avg_pnl_lift", ascending=False).iloc[0]
    c3.metric("Best rule", best.get("bucket",""))
    c4.metric("Best avg P/L lift", round(float(best.get("avg_pnl_lift",0)),4))
else:
    c3.metric("Rules", len(rules)); c4.metric("Best avg P/L lift", "n/a")

tabs = st.tabs(["Stability summary", "Rule validation", "Bucket detail", "Recommendations", "Interpretation"])
with tabs[0]:
    st.subheader("Stability by dimension")
    st.dataframe(summary, width="stretch", hide_index=True)
    if not summary.empty and {"dimension","avg_pnl_cv"}.issubset(summary.columns):
        st.bar_chart(summary.set_index("dimension")["avg_pnl_cv"], width="stretch")
with tabs[1]:
    st.subheader("Research rule checks")
    st.dataframe(rules, width="stretch", hide_index=True)
    if not rules.empty and {"bucket","avg_pnl_lift"}.issubset(rules.columns):
        st.bar_chart(rules.set_index("bucket")["avg_pnl_lift"], width="stretch")
with tabs[2]:
    st.subheader("All bucket metrics")
    dims = sorted(detail["dimension"].dropna().unique().tolist()) if "dimension" in detail else []
    selected = st.multiselect("Dimension filter", dims, default=dims[:3])
    view = detail[detail["dimension"].isin(selected)] if selected and "dimension" in detail else detail
    st.dataframe(view, width="stretch", hide_index=True)
with tabs[3]:
    st.subheader("Recommendation JSON")
    st.json(recs if recs else {"status":"No recommendation JSON found"})
with tabs[4]:
    st.write("Look for patterns that repeat across buckets. A perfect result on tiny samples is interesting, not law.")
    st.write("The most valuable result is boring: enough trades, reduced loss rate, improved average P/L, and stability across time/meetings/regions.")
