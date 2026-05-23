from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

OUT = Path("Exports") / "SettlementResolution_v19_2"
SUMMARY = OUT / "settlement_resolution_summary_v19_2.json"
QUEUE = OUT / "pending_settlement_queue_v19_2.csv"
AUDIT = OUT / "settlement_identity_audit_v19_2.csv"
FAILURES = OUT / "settlement_failure_reasons_v19_2.csv"
FIELD_AUDIT = OUT / "settlement_chain_field_audit_v19_2.csv"
REPORT = OUT / "settlement_plain_english_report_v19_2.md"

st.set_page_config(page_title="Settlement Resolution v19.2", layout="wide")
st.title("Settlement Resolution Diagnostic v19.2")
st.caption("Research-only diagnostic layer. No orders. No scanner changes. No fake winners. Miracles remain unsupported.")


def read_json(path: Path):
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path, low_memory=False)
    except Exception:
        return pd.DataFrame()

summary = read_json(SUMMARY)
if not summary:
    st.warning("Settlement Resolution outputs not found yet. Run: python run_settlement_resolution_v19_2.py --once")
    st.stop()

col1, col2, col3, col4 = st.columns(4)
col1.metric("Pending / unresolved rows", summary.get("pending_queue_rows", 0))
col2.metric("Result feed available", "YES" if summary.get("result_feed_available") else "NO")
col3.metric("Market ID coverage", f"{summary.get('market_id_population_rate_percent', 0)}%")
col4.metric("Selection ID coverage", f"{summary.get('selection_id_population_rate_percent', 0)}%")

st.subheader("Plain-English verdict")
st.info(summary.get("plain_english_verdict", "No verdict available."))

st.subheader("Why winners are not being resolved")
failures = read_csv(FAILURES)
if failures.empty:
    st.write("No failure reason file found or no failures detected.")
else:
    st.dataframe(failures, use_container_width=True, hide_index=True)
    top = failures.sort_values("rows", ascending=False).head(1).to_dict("records")
    if top:
        r = top[0]
        st.warning(f"Main blocker: {r.get('failure_reason')} affecting {int(r.get('rows', 0))} rows.")

st.subheader("Identity continuity")
c1, c2, c3 = st.columns(3)
c1.metric("Rows audited", summary.get("identity_rows_audited", 0))
c2.metric("Rows with identity failures", summary.get("identity_rows_with_failures", 0))
c3.metric("Blocked by missing IDs", summary.get("blocked_by_missing_identifiers", 0))

audit = read_csv(AUDIT)
if not audit.empty:
    with st.expander("Identity audit sample"):
        st.dataframe(audit.head(200), use_container_width=True, hide_index=True)

st.subheader("Pending settlement queue")
queue = read_csv(QUEUE)
if queue.empty:
    st.write("No pending settlement rows produced.")
else:
    st.dataframe(queue.head(300), use_container_width=True, hide_index=True)

st.subheader("Field coverage by chain stage")
field_audit = read_csv(FIELD_AUDIT)
if not field_audit.empty:
    display = field_audit[field_audit["field"].isin(["market_id", "selection_id", "start_time_utc", "trade_id", "candidate_key", "actual_winner_known", "backed_runner_won"])]
    st.dataframe(display, use_container_width=True, hide_index=True)

if REPORT.exists():
    st.subheader("Report")
    st.markdown(REPORT.read_text(encoding="utf-8"))
