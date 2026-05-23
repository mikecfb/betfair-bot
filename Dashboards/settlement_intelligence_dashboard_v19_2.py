from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

OUT = Path("Exports/SettlementIntelligence_v19_2")
SUMMARY = OUT / "settlement_intelligence_summary_v19_2.json"
QUALITY = OUT / "settlement_resolution_quality_v19_2.csv"
REPORT = OUT / "settlement_plain_english_report_v19_2.md"

st.set_page_config(page_title="Settlement Intelligence v19.2", layout="wide")
st.title("Settlement Intelligence v19.2")
st.caption("Separates resolved outcomes from unresolved conservative losses. No hiding awkward numbers under the carpet like a spreadsheet goblin.")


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
quality = read_csv(QUALITY)

if not summary:
    st.error("No settlement summary found. Run the v19.2 runner first.")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total settlement rows", summary.get("total_rows", 0))
c2.metric("Winner/result resolution", f"{summary.get('winner_feed_resolution_rate_percent', 0)}%")
c3.metric("Unresolved rate", f"{summary.get('unresolved_rate_percent', 0)}%")
c4.metric("Combined P&L", f"£{summary.get('combined_pnl', 0)}")

c5, c6 = st.columns(2)
c5.metric("Resolved-only P&L", f"£{summary.get('resolved_only_pnl', 0)}")
c6.metric("Unresolved conservative P&L", f"£{summary.get('unresolved_conservative_pnl', 0)}")

if REPORT.exists():
    st.markdown(REPORT.read_text(encoding="utf-8"))

st.subheader("Settlement buckets")
if quality.empty:
    st.info("No settlement bucket data available.")
else:
    st.dataframe(quality, use_container_width=True, hide_index=True)
    st.bar_chart(quality.set_index("settlement_bucket")[["trade_count"]])

st.subheader("Safety")
st.json(summary.get("safety", {}))
