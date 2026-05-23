"""Live Shadow Paper Trader Operational Dashboard v19.1."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import streamlit as st

EXPORT_DIR = Path("Exports") / "LiveShadowPaperTrader_v19_1"
STATUS = EXPORT_DIR / "live_shadow_status_v19_1.json"
DAILY = EXPORT_DIR / "daily_operational_report_v19_1.csv"
LEDGER = EXPORT_DIR / "live_shadow_trade_ledger_v19_1.csv"
OPEN = EXPORT_DIR / "live_shadow_open_trades_v19_1.csv"
CLOSED = EXPORT_DIR / "live_shadow_closed_trades_v19_1.csv"
FAMILY = EXPORT_DIR / "family_performance_v19_1.csv"
GOV = EXPORT_DIR / "governance_effectiveness_v19_1.csv"
LONG = EXPORT_DIR / "longitudinal_daily_progression_v19_1.csv"
PLAIN = EXPORT_DIR / "daily_plain_english_report_v19_1.md"

st.set_page_config(page_title="Live Shadow Paper Trader v19.1", layout="wide")


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path, low_memory=False)
    except Exception as exc:
        st.warning(f"Could not read {path}: {exc}")
        return pd.DataFrame()


def read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def money(v: Any) -> str:
    try:
        return f"£{float(v):,.2f}"
    except Exception:
        return "£0.00"


def status_colour(verdict: str) -> str:
    verdict = str(verdict).upper()
    if "POSITIVE" in verdict and "WARNING" not in verdict:
        return "🟢"
    if "WARNING" in verdict or "OPEN" in verdict:
        return "🟠"
    if "NEGATIVE" in verdict:
        return "🔴"
    return "⚪"


st.title("Live Shadow Paper Trader & Daily Operational Intelligence v19.1")
st.caption("Research-only mission-control view. No live betting. No order placement. No scanner mutation. Calm down, capitalism.")

status = read_json(STATUS)
daily = read_csv(DAILY)
ledger = read_csv(LEDGER)
open_df = read_csv(OPEN)
closed = read_csv(CLOSED)
family = read_csv(FAMILY)
gov = read_csv(GOV)
long = read_csv(LONG)

if not STATUS.exists():
    st.error("No live shadow outputs found yet. Run: python run_live_shadow_paper_trader_v19_1.py --once")
    st.stop()

latest = daily.tail(1).iloc[0].to_dict() if not daily.empty else {}
verdict = latest.get("operational_verdict", "NO_DATA_YET")

st.subheader("Today, in plain English")
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Status", f"{status_colour(verdict)} {verdict}")
col2.metric("Candidates", int(latest.get("candidates_identified", status.get("candidates_loaded", 0)) or 0))
col3.metric("Shadow trades", int(latest.get("shadow_trades_taken", 0) or 0))
col4.metric("Realistic P&L", money(latest.get("realistic_pnl", 0)))
col5.metric("Worst drawdown", money(latest.get("worst_drawdown", 0)))

if PLAIN.exists():
    with st.expander("Plain English Report", expanded=True):
        st.markdown(PLAIN.read_text(encoding="utf-8"))

st.divider()

st.subheader("Operational Health")
h1, h2, h3, h4 = st.columns(4)
h1.metric("Ledger rows", status.get("ledger_rows", len(ledger)))
h2.metric("Open shadow trades", status.get("open_shadow_trades", len(open_df)))
h3.metric("Closed trades", len(closed))
h4.metric("Winner feed", "Available" if latest.get("winner_feed_available", False) else "Not yet")

if not daily.empty:
    st.subheader("Daily progression")
    plot = daily.copy()
    if "date" in plot.columns and "realistic_pnl" in plot.columns:
        plot["realistic_pnl"] = pd.to_numeric(plot["realistic_pnl"], errors="coerce").fillna(0)
        st.line_chart(plot.set_index("date")[["realistic_pnl"]])
    st.dataframe(daily.tail(14), use_container_width=True, hide_index=True)

c1, c2 = st.columns(2)
with c1:
    st.subheader("Behavioural family performance")
    if family.empty:
        st.info("No family performance yet.")
    else:
        st.dataframe(family.sort_values("total_pnl", ascending=False) if "total_pnl" in family.columns else family, use_container_width=True, hide_index=True)
with c2:
    st.subheader("Governance / execution states")
    if gov.empty:
        st.info("No governance state data yet.")
    else:
        st.dataframe(gov, use_container_width=True, hide_index=True)

st.subheader("Open shadow trades")
if open_df.empty:
    st.success("No open shadow trades at the moment.")
else:
    keep = [c for c in ["opened_time_utc", "event_name", "market_name", "runner_name", "behavioural_family", "entry_price", "stake", "shadow_state", "execution_quality_score"] if c in open_df.columns]
    st.dataframe(open_df[keep].tail(50), use_container_width=True, hide_index=True)

st.subheader("Recently closed shadow trades")
if closed.empty:
    st.info("No closed shadow trades yet.")
else:
    keep = [c for c in ["settled_time_utc", "event_name", "market_name", "runner_name", "behavioural_family", "result_class", "realistic_pnl", "backed_runner_won"] if c in closed.columns]
    st.dataframe(closed[keep].tail(100), use_container_width=True, hide_index=True)

with st.expander("Known limitations and safety statement"):
    st.write("Winner tracking remains UNKNOWN unless a reliable result feed/export is present. Trade profitability is not the same as backing the race winner.")
    st.json(status.get("safety", {}))
    st.write(status.get("known_limitations", []))
