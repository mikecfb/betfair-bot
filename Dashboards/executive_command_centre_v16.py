from __future__ import annotations

import json
from pathlib import Path
import sys

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from Engines.engine_process_manager_v16 import (  # noqa: E402
    clear_stale_scanner_lock,
    engine_catalog,
    engine_status,
    start_engine,
    stop_engine,
)
from Engines.paper_trade_monitor_v16 import build_monitor_outputs  # noqa: E402

EXPORTS = ROOT / "Exports"

st.set_page_config(page_title="Betfair Executive Command Centre v16", layout="wide", page_icon="🐎")

st.markdown(
    """
<style>
.status-pill {padding: 0.18rem 0.55rem; border-radius: 999px; font-weight: 700; font-size: 0.82rem; display:inline-block;}
.running {background:#0b6b24; color:white;}
.stopped {background:#9b1c1c; color:white;}
.warning {background:#a16207; color:white;}
.locked {background:#1d4ed8; color:white;}
.card {border:1px solid #263442; border-radius:14px; padding:18px; background:rgba(15,23,42,0.45); margin-bottom:12px;}
.metric-good {color:#22c55e; font-weight:800;}
.metric-bad {color:#ef4444; font-weight:800;}
.metric-warn {color:#f59e0b; font-weight:800;}
.small-muted {color:#94a3b8; font-size:0.9rem;}
</style>
""",
    unsafe_allow_html=True,
)


def read_csv(name: str) -> pd.DataFrame:
    path = EXPORTS / name
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def read_json(name: str) -> dict:
    path = EXPORTS / name
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def pill(status: str) -> str:
    s = str(status or "STOPPED").upper()
    cls = "running" if s == "RUNNING" else "locked" if s == "LOCKED" else "warning" if s in ("WARNING", "WARN") else "stopped"
    return f'<span class="status-pill {cls}">{s}</span>'


def action_row(key: str, meta: dict, stat: dict):
    st.markdown(f"**{meta['name']}**", help=meta.get("description"))
    st.markdown(pill(stat.get("status")), unsafe_allow_html=True)
    c1, c2 = st.columns(2)
    if meta.get("kind") == "service":
        if c1.button("START", key=f"start_{key}", disabled=stat.get("running") or not stat.get("available")):
            ok, msg = start_engine(key)
            st.toast(msg, icon="✅" if ok else "⚠️")
            st.rerun()
        if c2.button("STOP", key=f"stop_{key}", disabled=not stat.get("running")):
            ok, msg = stop_engine(key)
            st.toast(msg, icon="✅" if ok else "⚠️")
            st.rerun()
    else:
        if c1.button("RUN", key=f"run_{key}", disabled=not stat.get("available")):
            ok, msg = start_engine(key)
            st.toast(msg, icon="✅" if ok else "⚠️")
            st.rerun()
        if c2.button("REFRESH", key=f"refresh_{key}"):
            st.rerun()
    if stat.get("last_error"):
        st.caption(f"Last error: {stat.get('last_error')}")
    st.divider()


def rebuild_paper_outputs():
    try:
        return build_monitor_outputs()
    except Exception as exc:
        st.error(f"Paper monitor rebuild failed: {exc}")
        return {}


with st.sidebar:
    st.title("🐎 Betfair Command")
    st.caption("Research-only platform control. No live betting.")
    statuses = engine_status()
    catalog = engine_catalog()

    st.subheader("Engine Controls")
    for key in ["scanner", "paper_dashboard", "regional_dashboard", "health_check", "trade_replay", "market_summary", "paper_visibility_rebuild", "structure_guard"]:
        if key in catalog:
            action_row(key, catalog[key], statuses.get(key, {}))

    st.subheader("Safety")
    if st.button("Clear stale scanner lock"):
        ok, msg = clear_stale_scanner_lock()
        st.toast(msg, icon="✅" if ok else "⚠️")
        st.rerun()
    st.caption("Only clears lock if scanner PID is not running.")

st.title("Executive Command Centre v16")
st.caption("One interface for engine control, intelligence summaries, paper trade visibility and operational health. Still research-only, because we enjoy not angering Betfair.")

statuses = engine_status()
active = sum(1 for s in statuses.values() if s.get("running"))
stopped = sum(1 for s in statuses.values() if s.get("status") == "STOPPED")
locked = sum(1 for s in statuses.values() if s.get("status") == "LOCKED")

m1, m2, m3, m4 = st.columns(4)
m1.metric("Running engines", active)
m2.metric("Stopped", stopped)
m3.metric("Locked/warning", locked)
m4.metric("Mode", "RESEARCH ONLY")

if st.button("🔄 Refresh all status"):
    st.rerun()

# Keep paper outputs fresh enough for this UI.
if st.button("Rebuild paper-trade monitor outputs"):
    rebuild_paper_outputs()
    st.rerun()

open_df = read_csv("paper_trades_open_v16.csv")
closed_df = read_csv("paper_trades_closed_v16.csv")
summary_df = read_csv("paper_trades_summary_v16.csv")
trade_status = read_json("paper_trades_status_v16.json")

if open_df.empty and closed_df.empty:
    rebuild_paper_outputs()
    open_df = read_csv("paper_trades_open_v16.csv")
    closed_df = read_csv("paper_trades_closed_v16.csv")
    summary_df = read_csv("paper_trades_summary_v16.csv")
    trade_status = read_json("paper_trades_status_v16.json")

tab_exec, tab_paper, tab_engines, tab_intel, tab_evidence = st.tabs([
    "Executive Summary", "Paper Trades", "Engine Control", "Market Intelligence", "Evidence Tables"
])

with tab_exec:
    st.subheader("Current operating conclusion")
    if active == 0:
        st.warning("No engines are currently registered as running. Start the Market Scanner Engine when collecting live market data.")
    elif statuses.get("scanner", {}).get("running"):
        st.success("Market scanner is running. Data collection appears active from the command centre registry.")
    elif statuses.get("scanner", {}).get("status") == "LOCKED":
        st.warning("Scanner is not confirmed running but a scanner lock exists. Use 'Clear stale scanner lock' only if the scanner is definitely stopped.")
    else:
        st.info("Scanner is stopped. Dashboards can still analyse existing data, but no new market snapshots are being collected.")

    c1, c2, c3 = st.columns(3)
    c1.metric("Open live paper trades", int(trade_status.get("open_trade_rows", len(open_df))))
    c2.metric("Closed/simulated trade rows", int(trade_status.get("closed_trade_rows", len(closed_df))))
    if not summary_df.empty and "profit" in summary_df.columns:
        c3.metric("Total visible paper/replay P&L", f"£{pd.to_numeric(summary_df['profit'], errors='coerce').fillna(0).sum():,.2f}")
    else:
        c3.metric("Total visible paper/replay P&L", "£0.00")

    st.markdown("### What matters now")
    st.markdown(
        """
- Use **Market Scanner Engine** to collect new live snapshots.
- Use **Paper Trade Visibility Rebuild** to refresh open/closed paper trade views.
- Open live paper trades are separated from replay-simulated evidence so the dashboard stops pretending those are the same thing. Small mercy.
- Green/red engine states are controlled by the process registry, not wishful thinking.
"""
    )

with tab_paper:
    st.subheader("Open paper trades")
    st.caption("Live scanner paper trades only. Replay/backtest rows are shown under closed/simulated evidence.")
    if open_df.empty:
        st.info("No open live scanner paper trades currently visible.")
    else:
        show_cols = [c for c in ["time_left", "event_name", "market_name", "runner_name", "side", "strategy", "entry_price", "current_price", "stake", "unrealised_profit_estimate", "confidence_score", "behavioural_archetype", "market_regime"] if c in open_df.columns]
        st.dataframe(open_df[show_cols], use_container_width=True, hide_index=True)

    st.subheader("Recently closed / replay-simulated paper trades")
    if closed_df.empty:
        st.info("No closed or replay-simulated paper trades visible yet.")
    else:
        recent = closed_df.copy()
        if "closed_time_utc" in recent.columns:
            recent = recent.sort_values("closed_time_utc", ascending=False, na_position="last")
        show_cols = [c for c in ["closed_time_utc", "event_name", "market_name", "runner_name", "side", "strategy", "entry_price", "exit_price", "stake", "profit", "result", "closed_reason", "confidence_score", "behavioural_archetype", "source"] if c in recent.columns]
        st.dataframe(recent[show_cols].head(100), use_container_width=True, hide_index=True)

    st.subheader("P/L by strategy")
    if summary_df.empty:
        st.info("No strategy summary available.")
    else:
        st.dataframe(summary_df.sort_values("profit", ascending=False) if "profit" in summary_df.columns else summary_df, use_container_width=True, hide_index=True)

with tab_engines:
    st.subheader("Engine registry")
    rows = []
    for key, stat in statuses.items():
        rows.append({
            "engine": stat.get("name"),
            "status": stat.get("status"),
            "pid": stat.get("pid"),
            "port": stat.get("port"),
            "available": stat.get("available"),
            "lock_exists": stat.get("lock_exists"),
            "last_action": stat.get("last_action"),
            "last_error": stat.get("last_error"),
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)

with tab_intel:
    st.subheader("Market intelligence summary")
    confidence = read_csv("behavioural_confidence_summary_v14_4.csv")
    execution = read_csv("adaptive_execution_summary_v14_8.csv")
    compliance = read_json("api_compliance_status_v14_7.json")
    if not execution.empty:
        st.markdown("### Adaptive execution")
        st.dataframe(execution.head(20), use_container_width=True, hide_index=True)
    if not confidence.empty:
        st.markdown("### Behavioural confidence")
        st.dataframe(confidence.head(20), use_container_width=True, hide_index=True)
    if compliance:
        st.markdown("### API compliance")
        st.json(compliance)
    if execution.empty and confidence.empty and not compliance:
        st.info("No intelligence summary files found in Exports yet. Existing root-level files may need staged migration or rebuild.")

with tab_evidence:
    st.subheader("Evidence tables")
    st.caption("Raw outputs live here, not on the main dashboard. Because we are not decorating the living room with engine parts.")
    selected = st.selectbox("Select evidence file", [
        "paper_trades_open_v16.csv",
        "paper_trades_closed_v16.csv",
        "paper_trades_summary_v16.csv",
        "engine_status_v16.json",
        "paper_trades_status_v16.json",
    ])
    if selected.endswith(".csv"):
        st.dataframe(read_csv(selected), use_container_width=True, hide_index=True)
    else:
        st.json(read_json(selected))
