from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

REPLAY_DETAIL_CSV = "trade_replay_detail.csv"
REPLAY_SUMMARY_CSV = "trade_replay_summary.csv"
REPLAY_EXAMPLES_CSV = "trade_replay_examples.csv"

st.set_page_config(page_title="Betfair Trade Replay Intelligence", page_icon="🐎", layout="wide")
st.title("🐎 Trade Replay Intelligence v11.7")
st.caption("Visual replay of paper-trade paths: price movement, spread behaviour, liquidity changes, MFE/MAE, and drift-trap examples. No strategy logic is changed here. Calm down, capitalism.")

if st.button("Run replay analysis now"):
    with st.spinner("Running trade_replay_engine.py..."):
        result = subprocess.run([sys.executable, "trade_replay_engine.py"], capture_output=True, text=True)
    if result.returncode == 0:
        st.success("Replay analysis complete.")
        if result.stdout:
            st.code(result.stdout)
        st.cache_data.clear()
    else:
        st.error("Replay analysis failed.")
        st.code(result.stderr or result.stdout)

if not Path(REPLAY_SUMMARY_CSV).exists() or not Path(REPLAY_DETAIL_CSV).exists():
    st.warning("Replay files not found. Run: python trade_replay_engine.py")
    st.stop()

@st.cache_data(ttl=10)
def load_csv(path: str) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()

summary = load_csv(REPLAY_SUMMARY_CSV)
detail = load_csv(REPLAY_DETAIL_CSV)
examples = load_csv(REPLAY_EXAMPLES_CSV) if Path(REPLAY_EXAMPLES_CSV).exists() else pd.DataFrame()

if summary.empty:
    st.info("No replay summary rows yet. Create paper trades first, then run the replay engine.")
    st.stop()

for col in ["opened_time_utc", "closed_time_utc"]:
    if col in summary.columns:
        summary[col] = pd.to_datetime(summary[col], utc=True, errors="coerce")
if not detail.empty and "scan_time_utc" in detail.columns:
    detail["scan_time_utc"] = pd.to_datetime(detail["scan_time_utc"], utc=True, errors="coerce")

valid = summary[~summary["path_type"].isin(["NO_HISTORY", "NO_FUTURE_DATA"])].copy() if "path_type" in summary else summary.copy()

a, b, c, d, e = st.columns(5)
a.metric("Trades replayed", len(summary))
b.metric("Analysed paths", len(valid))
c.metric("Target-first", int(valid["target_first"].sum()) if "target_first" in valid else 0)
d.metric("Avg MFE ticks", round(valid["mfe_ticks"].mean(), 2) if "mfe_ticks" in valid and not valid.empty else 0)
e.metric("Avg MAE ticks", round(valid["mae_ticks"].mean(), 2) if "mae_ticks" in valid and not valid.empty else 0)

tabs = st.tabs([
    "Path summary",
    "Trade replay viewer",
    "Longest surviving trades",
    "Fastest target hits",
    "Biggest adverse excursions",
    "Cleanest momentum paths",
    "Drift-trap examples",
    "Raw replay data",
])

with tabs[0]:
    st.subheader("Path type summary")
    if "path_type" in valid.columns:
        grouped = valid.groupby("path_type").agg(
            trades=("trade_id", "count"),
            target_first_rate=("target_first", "mean"),
            avg_duration_minutes=("duration_minutes", "mean"),
            avg_mfe_ticks=("mfe_ticks", "mean"),
            avg_mae_ticks=("mae_ticks", "mean"),
            avg_final_ticks=("final_ticks", "mean"),
            avg_spread_change=("spread_change", "mean"),
            avg_liquidity_change_pct=("liquidity_change_pct", "mean"),
        ).reset_index()
        grouped["target_first_rate"] = (grouped["target_first_rate"] * 100).round(1)
        for col in ["avg_duration_minutes", "avg_mfe_ticks", "avg_mae_ticks", "avg_final_ticks", "avg_spread_change", "avg_liquidity_change_pct"]:
            grouped[col] = grouped[col].round(2)
        grouped = grouped.sort_values(["trades", "target_first_rate"], ascending=[False, False])
        st.dataframe(grouped, width="stretch", hide_index=True)
        st.bar_chart(grouped.set_index("path_type")["trades"], width="stretch")
    st.subheader("All replay summaries")
    st.dataframe(summary, width="stretch", hide_index=True)

with tabs[1]:
    st.subheader("Trade replay viewer")
    if detail.empty:
        st.info("No replay detail rows.")
    else:
        label_df = summary.copy()
        label_df["label"] = (
            label_df["trade_id"].astype(str) + " | " +
            label_df.get("path_type", "").astype(str) + " | " +
            label_df.get("actual_result", "").astype(str) + " | " +
            label_df.get("runner_name", "").astype(str) + " | " +
            label_df.get("event_name", "").astype(str)
        )
        selected_label = st.selectbox("Select trade", label_df["label"].tolist())
        selected_id = int(label_df[label_df["label"] == selected_label].iloc[0]["trade_id"])
        path = detail[detail["trade_id"] == selected_id].sort_values("minutes_since_entry").copy()
        selected_summary = summary[summary["trade_id"] == selected_id].iloc[0].to_dict()

        c1, c2, c3, c4, c5 = st.columns(5)
        c1.metric("Path type", selected_summary.get("path_type", ""))
        c2.metric("MFE", selected_summary.get("mfe_ticks", 0))
        c3.metric("MAE", selected_summary.get("mae_ticks", 0))
        c4.metric("Duration", selected_summary.get("duration_minutes", 0))
        c5.metric("P/L", f"£{float(selected_summary.get('actual_net_profit') or 0):.2f}")

        if not path.empty:
            chart = path[["minutes_since_entry", "tick_move_from_entry"]].dropna().set_index("minutes_since_entry")
            st.line_chart(chart, width="stretch")
            st.write("Spread over time")
            if "spread_ticks" in path.columns:
                st.line_chart(path[["minutes_since_entry", "spread_ticks"]].dropna().set_index("minutes_since_entry"), width="stretch")
            st.write("Liquidity over time")
            if "total_matched" in path.columns:
                st.line_chart(path[["minutes_since_entry", "total_matched"]].dropna().set_index("minutes_since_entry"), width="stretch")
            st.dataframe(path, width="stretch", hide_index=True)

with tabs[2]:
    st.subheader("Longest surviving trades")
    cols = ["trade_id", "path_type", "actual_result", "duration_minutes", "runner_name", "event_name", "entry_price", "mfe_ticks", "mae_ticks", "final_ticks", "actual_net_profit"]
    present = [c for c in cols if c in summary.columns]
    st.dataframe(summary.sort_values("duration_minutes", ascending=False)[present].head(50), width="stretch", hide_index=True)

with tabs[3]:
    st.subheader("Fastest target hits")
    target = summary[summary["target_first"] == True].copy() if "target_first" in summary else pd.DataFrame()
    if target.empty:
        st.info("No target-first trades yet.")
    else:
        cols = ["trade_id", "path_type", "time_to_target_minutes", "duration_minutes", "runner_name", "event_name", "entry_price", "mfe_ticks", "mae_ticks", "actual_net_profit"]
        present = [c for c in cols if c in target.columns]
        st.dataframe(target.sort_values("time_to_target_minutes", ascending=True)[present].head(50), width="stretch", hide_index=True)

with tabs[4]:
    st.subheader("Biggest adverse excursions")
    cols = ["trade_id", "path_type", "actual_result", "mae_ticks", "mfe_ticks", "runner_name", "event_name", "duration_minutes", "spread_change", "liquidity_change_pct", "actual_net_profit"]
    present = [c for c in cols if c in summary.columns]
    st.dataframe(summary.sort_values("mae_ticks", ascending=True)[present].head(50), width="stretch", hide_index=True)

with tabs[5]:
    st.subheader("Cleanest momentum paths")
    clean = summary.copy()
    if {"mfe_ticks", "mae_ticks", "duration_minutes"}.issubset(clean.columns):
        clean["clean_score"] = clean["mfe_ticks"] - clean["mae_ticks"].abs() - (clean["duration_minutes"].fillna(0) / 10)
        cols = ["trade_id", "path_type", "clean_score", "actual_result", "runner_name", "event_name", "mfe_ticks", "mae_ticks", "duration_minutes", "actual_net_profit"]
        present = [c for c in cols if c in clean.columns]
        st.dataframe(clean.sort_values("clean_score", ascending=False)[present].head(50), width="stretch", hide_index=True)

with tabs[6]:
    st.subheader("Drift-trap examples")
    if "path_type" not in summary.columns:
        st.info("No path_type column.")
    else:
        drift = summary[summary["path_type"].astype(str).str.contains("DRIFT|STOP|FAILED|HEAT", case=False, na=False)].copy()
        if drift.empty:
            st.info("No drift-trap style examples yet.")
        else:
            cols = ["trade_id", "path_type", "actual_result", "runner_name", "event_name", "mae_ticks", "mfe_ticks", "spread_change", "liquidity_change_pct", "duration_minutes", "actual_net_profit"]
            present = [c for c in cols if c in drift.columns]
            st.dataframe(drift.sort_values(["mae_ticks", "spread_change"], ascending=[True, False])[present].head(50), width="stretch", hide_index=True)

with tabs[7]:
    st.subheader("Raw replay detail")
    st.dataframe(detail, width="stretch", hide_index=True)
    if not examples.empty:
        st.subheader("Example buckets")
        st.dataframe(examples, width="stretch", hide_index=True)
