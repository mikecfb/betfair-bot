from pathlib import Path
import json
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
DETAIL = ROOT / "behavioural_state_detail.csv"
SUMMARY = ROOT / "behavioural_state_summary.csv"
RULES = ROOT / "behavioural_state_rule_map.csv"
RECS = ROOT / "behavioural_state_recommendations.json"

st.set_page_config(page_title="Behavioural State Engine", page_icon="🧠", layout="wide")
st.title("🧠 Behavioural State Engine v13.4")
st.caption("One unified research vocabulary for clean continuations, no-relief traps, spread shocks and unstable market states.")

if not SUMMARY.exists() or not DETAIL.exists():
    st.warning("Behavioural state outputs not found. Run: .\\run_v13_4_behavioural_state_engine.bat")
    st.stop()

summary = pd.read_csv(SUMMARY)
detail = pd.read_csv(DETAIL)
rules = pd.read_csv(RULES) if RULES.exists() else pd.DataFrame()
recs = json.loads(RECS.read_text(encoding="utf-8")) if RECS.exists() else {}

c1, c2, c3, c4 = st.columns(4)
c1.metric("Trades classified", len(detail))
c2.metric("States found", summary["behavioural_state"].nunique() if "behavioural_state" in summary else 0)

if not summary.empty:
    best = summary.sort_values("avg_pnl", ascending=False).iloc[0]
    worst = summary.sort_values("avg_pnl", ascending=True).iloc[0]
    c3.metric("Best state", best["behavioural_state"], f"£{best['avg_pnl']}")
    c4.metric("Worst state", worst["behavioural_state"], f"£{worst['avg_pnl']}")

tabs = st.tabs(["State summary", "Positive states", "Danger states", "State rule map", "Trade detail", "Recommendations"])

with tabs[0]:
    st.subheader("Behavioural state summary")
    st.dataframe(summary, use_container_width=True, hide_index=True)
    if {"behavioural_state", "avg_pnl"}.issubset(summary.columns):
        st.bar_chart(summary.set_index("behavioural_state")["avg_pnl"])

with tabs[1]:
    st.subheader("Positive behavioural states")
    st.dataframe(summary.sort_values(["avg_pnl", "strike_rate"], ascending=[False, False]).head(10), use_container_width=True, hide_index=True)

with tabs[2]:
    st.subheader("Danger behavioural states")
    st.dataframe(summary.sort_values(["avg_pnl", "loss_rate"], ascending=[True, False]).head(10), use_container_width=True, hide_index=True)
    if "state_risk_score" in detail.columns:
        st.write("Risk score distribution")
        st.bar_chart(detail["state_risk_score"].value_counts().sort_index())

with tabs[3]:
    st.subheader("State rule map")
    if rules.empty:
        st.info("No rule map available.")
    else:
        st.dataframe(rules, use_container_width=True, hide_index=True)

with tabs[4]:
    st.subheader("Trade-level state detail")
    states = sorted(detail["behavioural_state"].dropna().unique().tolist()) if "behavioural_state" in detail else []
    selected = st.multiselect("Filter states", states, default=states)
    view = detail[detail["behavioural_state"].isin(selected)] if selected and "behavioural_state" in detail else detail
    preferred = [
        "paper_trade_id", "behavioural_state", "state_confidence", "state_risk_score",
        "event_name", "market_name", "runner_name", "opened_time_utc",
        "entry_price", "actual_result", "actual_net_profit",
        "composite_composite_behaviour_type", "early_early_monitor_profile", "replay_path_type",
    ]
    cols = [c for c in preferred if c in view.columns]
    st.dataframe(view[cols if cols else view.columns.tolist()[:30]].head(1000), use_container_width=True, hide_index=True)

with tabs[5]:
    st.subheader("Recommendations")
    for r in recs.get("recommendations", []):
        st.write(f"- {r}")
    with st.expander("Raw recommendation JSON"):
        st.json(recs)
