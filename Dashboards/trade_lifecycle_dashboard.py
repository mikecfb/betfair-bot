from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import pandas as pd
import streamlit as st

DETAIL_CSV = "trade_lifecycle_detail.csv"
SUMMARY_CSV = "trade_lifecycle_summary.csv"
EXAMPLES_CSV = "trade_lifecycle_examples.csv"

st.set_page_config(page_title="Betfair Trade Lifecycle", page_icon="🐎", layout="wide")

st.title("🐎 Betfair Trade Lifecycle Dashboard v11.6")
st.caption("Shows how paper trades behaved after entry. No strategy logic is changed here, because restraint has briefly defeated chaos.")


def load_csv(path: str) -> pd.DataFrame:
    if not Path(path).exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.error(f"Could not read {path}: {exc}")
        return pd.DataFrame()


def ensure_lifecycle_files():
    if Path(DETAIL_CSV).exists() and Path(SUMMARY_CSV).exists():
        return
    st.warning("Lifecycle CSV files not found yet. Run the lifecycle engine first.")
    if st.button("Run lifecycle analysis now", type="primary"):
        try:
            result = subprocess.run([sys.executable, "trade_lifecycle_engine.py"], capture_output=True, text=True, check=False)
            if result.stdout:
                st.code(result.stdout)
            if result.stderr:
                st.error(result.stderr)
            st.cache_data.clear()
            st.rerun()
        except Exception as exc:
            st.error(f"Could not run lifecycle engine: {exc}")


ensure_lifecycle_files()

detail = load_csv(DETAIL_CSV)
summary = load_csv(SUMMARY_CSV)
examples = load_csv(EXAMPLES_CSV)

if detail.empty:
    st.info("No lifecycle rows yet. This usually means there are no paper trades, or the engine has not been run after trades were created.")
    st.stop()

for col in ["opened_time_utc", "closed_time_utc"]:
    if col in detail.columns:
        detail[col] = pd.to_datetime(detail[col], utc=True, errors="coerce")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Trades analysed", len(detail))
c2.metric("Analysed paths", int((detail.get("path_status", "") == "ANALYSED").sum()) if "path_status" in detail else 0)
c3.metric("Avg MFE ticks", round(detail.get("max_favourable_ticks", pd.Series(dtype=float)).mean(), 2))
c4.metric("Avg MAE ticks", round(detail.get("max_adverse_ticks", pd.Series(dtype=float)).mean(), 2))
fast_targets = detail[detail.get("first_hit", pd.Series(dtype=str)).eq("TARGET_FIRST")]
c5.metric("Target-first paths", len(fast_targets))

tabs = st.tabs([
    "Summary",
    "Longest surviving trades",
    "Fastest target hits",
    "Biggest adverse excursions",
    "Cleanest momentum paths",
    "Drift-trap examples",
    "All lifecycle rows",
])

base_cols = [
    "opened_time_utc", "closed_time_utc", "actual_result", "path_type", "first_hit",
    "duration_minutes", "time_to_target_minutes", "time_to_stop_minutes",
    "max_favourable_ticks", "max_adverse_ticks", "final_ticks", "event_name", "market_name",
    "runner_name", "entry_price", "exit_price", "actual_net_profit", "spread_change", "liquidity_change",
]

def show(df: pd.DataFrame, n: int = 500):
    cols = [c for c in base_cols if c in df.columns]
    st.dataframe(df[cols].head(n), width="stretch", hide_index=True)

with tabs[0]:
    st.subheader("Lifecycle path summary")
    if summary.empty:
        st.info("No summary available.")
    else:
        st.dataframe(summary, width="stretch", hide_index=True)
        if {"path_type", "trades"}.issubset(summary.columns):
            st.bar_chart(summary.set_index("path_type")["trades"], width="stretch")

with tabs[1]:
    st.subheader("Longest surviving trades")
    view = detail.sort_values("duration_minutes", ascending=False, na_position="last") if "duration_minutes" in detail else detail
    show(view)

with tabs[2]:
    st.subheader("Fastest target hits")
    view = detail[(detail["first_hit"] == "TARGET_FIRST") & detail["time_to_target_minutes"].notna()].copy() if {"first_hit", "time_to_target_minutes"}.issubset(detail.columns) else pd.DataFrame()
    if view.empty:
        st.info("No target-first paths found yet.")
    else:
        show(view.sort_values("time_to_target_minutes", ascending=True))

with tabs[3]:
    st.subheader("Biggest adverse excursions")
    view = detail.sort_values("max_adverse_ticks", ascending=True, na_position="last") if "max_adverse_ticks" in detail else detail
    show(view)

with tabs[4]:
    st.subheader("Cleanest momentum paths")
    clean_types = ["FAST_CLEAN_TARGET", "CLEAN_TARGET", "OPEN_CLEAN_FAVOURABLE", "TARGET_FIRST"]
    view = detail[detail["path_type"].isin(clean_types)].copy() if "path_type" in detail else pd.DataFrame()
    if view.empty:
        st.info("No clean momentum paths identified yet. Either sample size is small or the market is being irritatingly human.")
    else:
        show(view.sort_values(["max_favourable_ticks", "max_adverse_ticks"], ascending=[False, False]))

with tabs[5]:
    st.subheader("Drift-trap examples")
    if "path_type" in detail:
        mask = detail["path_type"].astype(str).str.contains("DRIFT_TRAP|STOP_FIRST|ADVERSE", regex=True, na=False)
        view = detail[mask].copy()
    else:
        view = pd.DataFrame()
    if view.empty:
        st.success("No obvious drift-trap examples yet.")
    else:
        show(view.sort_values(["max_adverse_ticks", "max_favourable_ticks"], ascending=[True, False]))

with tabs[6]:
    st.subheader("All lifecycle rows")
    path_types = sorted(detail["path_type"].dropna().unique().tolist()) if "path_type" in detail else []
    selected = st.multiselect("Path type filter", path_types, default=path_types)
    view = detail[detail["path_type"].isin(selected)] if selected and "path_type" in detail else detail
    show(view, n=2000)
