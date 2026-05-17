
from __future__ import annotations
import sys
from pathlib import Path
import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from Dashboards.ResearchTerminal_v17.research_terminal_data_v17 import (
    load_edge_survival, load_execution_quality, load_execution_state_summary,
    load_operations_snapshot, load_paper_trade_audit, load_research_integrity,
    strategic_status,
)

st.set_page_config(page_title="Betfair Research Terminal v17", page_icon="📊", layout="wide")
st.title("Betfair Research Terminal v17")
st.caption("Research-only. No live betting. No order placement. No Betfair API calls.")

def badge(x):
    s=str(x or "UNKNOWN")
    u=s.upper()
    if any(w in u for w in ["GOOD","FRESH","FAVOURABLE","PASS","VIABLE"]): return "✅ "+s
    if any(w in u for w in ["STALE","FRAGILE","HIGH","WARNING","HOSTILE"]): return "⚠️ "+s
    if any(w in u for w in ["DEAD","FAIL","ERROR"]): return "🛑 "+s
    return "ℹ️ "+s

tabs=st.tabs(["Strategic Status","Operations","Market Structure","Execution Quality","Edge Survival","Regime Discovery","Research Integrity","Replay & Paper Audit"])

with tabs[0]:
    st.header("Strategic Status")
    s=strategic_status()
    c1,c2,c3=st.columns(3)
    c1.metric("System Status", s["status"])
    c2.metric("Primary Bottleneck", s["primary_bottleneck"])
    c3.metric("Recommended Action", s["recommended_action"])
    st.info(s["main_positive"])
    st.warning(s["main_risk"])
    st.json(s)

with tabs[1]:
    st.header("Operations / System Health")
    o=load_operations_snapshot()
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Scanner", badge(o["scanner_health"]))
    c2.metric("Freshness", badge(o["freshness"]))
    c3.metric("Markets Found", o["markets_found"])
    c4.metric("Runners Seen", o["runners_seen"])
    c5,c6,c7,c8=st.columns(4)
    c5.metric("DB Exists", "YES" if o["db_exists"] else "NO")
    c6.metric("DB Size MB", o["db_size_mb"])
    c7.metric("Regions", o["regions_found"])
    c8.metric("API Compliance", badge(o["api_compliance_status"]))
    st.json(o)

with tabs[2]:
    st.header("Market Structure")
    df=load_execution_state_summary()
    if df.empty: st.warning("No v16.13 execution-state summary found.")
    else: st.dataframe(df.head(200), use_container_width=True)

with tabs[3]:
    st.header("Execution Quality")
    q=load_execution_quality()
    c1,c2,c3=st.columns(3)
    c1.metric("Status", badge(q["status"]))
    c2.metric("Rows", q["rows_processed"])
    c3.metric("Unique Trades", q["unique_trades"])
    st.subheader("State Counts"); st.json(q["state_counts"])
    st.subheader("Favourable Pool"); st.json(q["favourable_pool"])
    st.subheader("Hostile Pool"); st.json(q["hostile_pool"])
    for caution in q.get("cautions",[]): st.warning(caution)

with tabs[4]:
    st.header("Edge Survival Funnel")
    e=load_edge_survival()
    funnel=pd.DataFrame([
        ("Raw signal", e.get("raw_signal_ticks")),
        ("Delayed entry", e.get("delayed_entry_ticks")),
        ("Execution realistic", e.get("execution_realistic_ticks")),
        ("Queue realistic", e.get("queue_realistic_ticks")),
        ("Favourable execution state", e.get("state_favourable_ticks")),
        ("Hostile execution state", e.get("state_hostile_ticks")),
    ], columns=["Stage","Ticks"])
    st.dataframe(funnel, use_container_width=True)
    for w in e.get("warnings",[]): st.warning(w)

with tabs[5]:
    st.header("Regime Discovery")
    df=load_execution_state_summary()
    if df.empty: st.warning("No regime data found.")
    else:
        col="avg_execution_adjusted_expectancy_ticks"
        ranked=df.sort_values(col, ascending=False) if col in df.columns else df
        st.caption("Top rows are research clues unless sample size is adequate.")
        st.dataframe(ranked.head(50), use_container_width=True)

with tabs[6]:
    st.header("Research Integrity / Walk-Forward Validation")
    i=load_research_integrity()
    c1,c2,c3=st.columns(3)
    c1.metric("Overfit Risk", badge(i["overfit_risk"]))
    c2.metric("Largest Segment Trades", i["largest_segment_trades"])
    c3.metric("Walk-Forward", i["walk_forward_status"])
    st.warning(i["warning"])
    st.json(i)

with tabs[7]:
    st.header("Replay & Paper Trade Audit")
    a=load_paper_trade_audit()
    c1,c2,c3=st.columns(3)
    c1.metric("Closed Paper Trades", a["closed_rows"])
    c2.metric("Open Paper Trades", a["open_rows"])
    c3.metric("Summary Rows", a["summary_rows"])
    st.json(a)

st.divider()
st.caption("Labels: OBSERVED = collected, INFERRED = derived, ESTIMATED = modelled, SIMULATED = replay.")
