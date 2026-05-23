from __future__ import annotations

import json
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

OUT = Path("Exports/ProspectiveGovernedShadowValidation_v19_2")
STATUS = OUT / "prospective_governed_shadow_status_v19_2.json"
SUMMARY = OUT / "prospective_governed_profile_summary_v19_2.csv"
COMPARE = OUT / "prospective_vs_retrospective_comparison_v19_2.csv"
LEDGER = OUT / "prospective_governed_trade_ledger_v19_2.csv"
REJECT = OUT / "prospective_governed_rejections_v19_2.csv"
REPORT = OUT / "prospective_governed_plain_english_report_v19_2.md"

st.set_page_config(page_title="Governed Shadow Validation v19.2", layout="wide")
st.title("Prospective Governed Shadow Validation v19.2")
st.caption("Research-only. UK/IE BALANCED and STRICT governed tracks. No live betting. No scanner mutation. Because apparently evidence likes boundaries.")


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.warning(f"Could not read {path}: {exc}")
        return pd.DataFrame()


def read_json(path: Path) -> dict:
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}

status = read_json(STATUS)
summary = read_csv(SUMMARY)
compare = read_csv(COMPARE)
ledger = read_csv(LEDGER)
reject = read_csv(REJECT)

if not status:
    st.error("No v19.2 prospective status found. Run: python run_prospective_governed_shadow_validation_v19_2.py --once")
    st.stop()

col1, col2, col3, col4 = st.columns(4)
col1.metric("New input rows this run", status.get("new_input_rows_this_run", 0))
col2.metric("Profiles tracked", len(summary) if not summary.empty else 0)
col3.metric("Mode", status.get("mode", "UNKNOWN"))
col4.metric("Generated UTC", str(status.get("generated_utc", ""))[:19])

st.subheader("Plain-English verdict")
if REPORT.exists():
    st.markdown(REPORT.read_text(encoding="utf-8"))
else:
    st.info("Plain-English report is not available yet.")

st.subheader("Governed profile performance")
if summary.empty:
    st.warning("No governed profile summary yet.")
else:
    display_cols = [c for c in ["profile", "evidence_mode", "trades_allowed", "closed_trades", "combined_pnl", "resolved_only_pnl", "unresolved_conservative_pnl", "worst_drawdown", "confidence_label", "plain_english_verdict"] if c in summary.columns]
    st.dataframe(summary[display_cols], use_container_width=True, hide_index=True)

    chart_df = summary.copy()
    if "combined_pnl" in chart_df.columns:
        st.bar_chart(chart_df.set_index("profile")[["combined_pnl"]])

st.subheader("Prospective vs retrospective separation")
if compare.empty:
    st.info("No retrospective/prospective comparison available.")
else:
    st.dataframe(compare, use_container_width=True, hide_index=True)

st.subheader("Accepted governed trade ledger")
if ledger.empty:
    st.info("No accepted governed trades yet. That is allowed. Evidence beats noise, irritatingly.")
else:
    st.dataframe(ledger.head(500), use_container_width=True, hide_index=True)

with st.expander("Rejected candidates / trades"):
    if reject.empty:
        st.info("No rejection rows available.")
    else:
        st.dataframe(reject.head(500), use_container_width=True, hide_index=True)

st.subheader("Safety")
st.json(status.get("safety", {}))
