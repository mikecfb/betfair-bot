from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

DETAIL_CSV = "dynamic_trade_management_detail.csv"
SUMMARY_CSV = "dynamic_trade_management_summary.csv"
RECOVERY_CSV = "dynamic_recovery_analysis.csv"
SHOCK_CSV = "dynamic_spread_liquidity_shocks.csv"
RECOMMENDATION_JSON = "dynamic_trade_management_recommendations.json"

st.set_page_config(page_title="Betfair Dynamic Trade Management", page_icon="🐎", layout="wide")

st.title("🐎 Dynamic Trade Management Research v11.8")
st.caption(
    "Research-only comparison of fixed exits versus alternative management rules. "
    "No live trading logic is changed, because letting an early model improvise with exits would be peak human nonsense."
)

if st.button("Run dynamic management analysis now", type="primary"):
    with st.spinner("Running dynamic_trade_management_engine.py..."):
        result = subprocess.run(
            [sys.executable, "dynamic_trade_management_engine.py"],
            text=True,
            capture_output=True,
        )
    if result.returncode == 0:
        st.success("Dynamic management analysis complete.")
        st.code(result.stdout)
        st.cache_data.clear()
    else:
        st.error("Analysis failed.")
        st.code(result.stderr or result.stdout)

if not Path(SUMMARY_CSV).exists() or not Path(DETAIL_CSV).exists():
    st.warning("Dynamic management files not found. Run: python dynamic_trade_management_engine.py")
    st.stop()

@st.cache_data(ttl=10)
def load_csv(path: str) -> pd.DataFrame:
    return pd.read_csv(path) if Path(path).exists() else pd.DataFrame()

summary = load_csv(SUMMARY_CSV)
detail = load_csv(DETAIL_CSV)
recovery = load_csv(RECOVERY_CSV)
shocks = load_csv(SHOCK_CSV)

if Path(RECOMMENDATION_JSON).exists():
    recommendation = json.loads(Path(RECOMMENDATION_JSON).read_text(encoding="utf-8"))
else:
    recommendation = {}

for col in [
    "duration_minutes", "mfe_ticks", "mae_ticks", "final_ticks", "fixed_pnl", "scratch_pnl",
    "trailing_pnl", "spread_exit_pnl", "first_target_time_minutes", "first_stop_time_minutes",
    "depth_fade_percent", "spread_widened_by",
]:
    if col in detail.columns:
        detail[col] = pd.to_numeric(detail[col], errors="coerce")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Trades analysed", len(detail))
if not summary.empty:
    best = summary.iloc[0]
    c2.metric("Best scenario", str(best.get("scenario", "unknown")))
    c3.metric("Best scenario P/L", f"£{float(best.get('total_pnl', 0)):,.2f}")
    baseline = summary[summary["scenario"] == "fixed_1_target_2_stop"]
    baseline_pnl = float(baseline.iloc[0]["total_pnl"]) if not baseline.empty else 0.0
    c4.metric("Fixed baseline P/L", f"£{baseline_pnl:,.2f}")
    c5.metric("Best ROI", f"{float(best.get('roi_percent', 0)):,.2f}%")
else:
    c2.metric("Best scenario", "unknown")
    c3.metric("Best scenario P/L", "£0.00")
    c4.metric("Fixed baseline P/L", "£0.00")
    c5.metric("Best ROI", "0%")

tabs = st.tabs([
    "Scenario comparison",
    "Recovery after heat",
    "Spread/liquidity shocks",
    "Trade detail",
    "Best/worst examples",
    "Recommendations",
])

with tabs[0]:
    st.subheader("Exit scenario comparison")
    st.write(
        "This compares the existing fixed +1/-2 approach against research-only alternatives. "
        "It is not an instruction to change the bot yet. Apparently we are doing science now."
    )
    st.dataframe(summary, width="stretch", hide_index=True)
    if {"scenario", "total_pnl"}.issubset(summary.columns):
        st.bar_chart(summary.set_index("scenario")["total_pnl"], width="stretch")
    if {"scenario", "strike_rate"}.issubset(summary.columns):
        st.bar_chart(summary.set_index("scenario")["strike_rate"], width="stretch")

with tabs[1]:
    st.subheader("Recovery after -1 tick adverse movement")
    if recovery.empty:
        st.info("No recovery summary available yet.")
    else:
        st.dataframe(recovery, width="stretch", hide_index=True)
    adverse_cols = [
        "trade_id", "runner_name", "event_name", "actual_result", "path_type", "went_minus_1",
        "minus_1_time", "recovered_to_entry_after_minus_1", "recovered_to_target_after_minus_1",
        "minutes_to_recover_to_entry", "minutes_to_recover_to_target", "fixed_pnl", "scratch_pnl",
        "mfe_ticks", "mae_ticks", "duration_minutes",
    ]
    adverse = detail[detail.get("went_minus_1", False) == True].copy() if "went_minus_1" in detail.columns else pd.DataFrame()
    present = [c for c in adverse_cols if c in adverse.columns]
    st.write("Trades that went at least -1 tick against entry")
    st.dataframe(adverse[present].sort_values(["recovered_to_target_after_minus_1", "fixed_pnl"], ascending=[False, False]).head(500), width="stretch", hide_index=True) if not adverse.empty else st.info("No adverse trades found.")

with tabs[2]:
    st.subheader("Spread shock and liquidity fade")
    if shocks.empty:
        st.info("No shock summary available yet.")
    else:
        st.dataframe(shocks, width="stretch", hide_index=True)
    shock_cols = [
        "trade_id", "runner_name", "event_name", "path_type", "actual_result", "entry_spread", "max_spread",
        "spread_widened_by", "spread_shock", "entry_depth", "min_depth", "depth_fade_percent",
        "liquidity_fade", "fixed_pnl", "spread_exit_pnl", "mfe_ticks", "mae_ticks",
    ]
    present = [c for c in shock_cols if c in detail.columns]
    shock_view = detail.copy()
    if "spread_shock" in shock_view.columns or "liquidity_fade" in shock_view.columns:
        mask = pd.Series(False, index=shock_view.index)
        if "spread_shock" in shock_view.columns:
            mask = mask | (shock_view["spread_shock"] == True)
        if "liquidity_fade" in shock_view.columns:
            mask = mask | (shock_view["liquidity_fade"] == True)
        shock_view = shock_view[mask]
    st.write("Trades with spread shock or liquidity fade")
    st.dataframe(shock_view[present].head(500), width="stretch", hide_index=True) if not shock_view.empty else st.info("No shock examples found.")

with tabs[3]:
    st.subheader("Dynamic management trade detail")
    path_types = sorted(detail["path_type"].dropna().unique().tolist()) if "path_type" in detail.columns else []
    selected = st.multiselect("Path type filter", path_types, default=path_types[:8])
    view = detail[detail["path_type"].isin(selected)].copy() if selected and "path_type" in detail.columns else detail.copy()
    cols = [
        "trade_id", "opened_time_utc", "actual_result", "path_type", "event_name", "market_name", "runner_name",
        "entry_price", "duration_minutes", "mfe_ticks", "mae_ticks", "final_ticks",
        "fixed_result", "fixed_pnl", "scratch_result", "scratch_pnl", "trailing_result", "trailing_pnl",
        "spread_exit_result", "spread_exit_pnl", "first_target_time_minutes", "first_stop_time_minutes",
    ]
    present = [c for c in cols if c in view.columns]
    st.dataframe(view[present].head(1000), width="stretch", hide_index=True)

with tabs[4]:
    st.subheader("Best and worst examples")
    c1, c2 = st.columns(2)
    cols = [
        "trade_id", "runner_name", "event_name", "path_type", "actual_result", "duration_minutes",
        "mfe_ticks", "mae_ticks", "fixed_pnl", "scratch_pnl", "trailing_pnl", "spread_exit_pnl",
        "spread_widened_by", "depth_fade_percent",
    ]
    present = [c for c in cols if c in detail.columns]
    with c1:
        st.write("Best fixed-outcome examples")
        st.dataframe(detail.sort_values("fixed_pnl", ascending=False)[present].head(25), width="stretch", hide_index=True)
        st.write("Fastest targets")
        fast = detail.dropna(subset=["first_target_time_minutes"]).sort_values("first_target_time_minutes") if "first_target_time_minutes" in detail.columns else pd.DataFrame()
        st.dataframe(fast[present].head(25), width="stretch", hide_index=True) if not fast.empty else st.info("No target examples yet.")
    with c2:
        st.write("Worst fixed-outcome examples")
        st.dataframe(detail.sort_values("fixed_pnl", ascending=True)[present].head(25), width="stretch", hide_index=True)
        st.write("Biggest adverse excursions")
        st.dataframe(detail.sort_values("mae_ticks", ascending=True)[present].head(25), width="stretch", hide_index=True)

with tabs[5]:
    st.subheader("Generated research recommendation")
    st.json(recommendation if recommendation else {"status": "No recommendation JSON found"})
    st.warning(
        "These are research results only. The next safe step is to keep collecting paper trades and compare stability over a much larger sample. "
        "Do not wire this into live exit decisions yet. The machine has not earned scissors privileges."
    )
