from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[1]
EXPORTS_DIR = PROJECT_ROOT / "Exports"

st.set_page_config(page_title="v14.7 API Compliance & Impact", layout="wide")
st.title("v14.7 API Compliance & Effectiveness Impact")
st.caption("Research-only safety guard. No live betting. Because keeping the API account alive is apparently desirable.")

status_path = EXPORTS_DIR / "api_compliance_status_v14_7.json"
call_log_path = EXPORTS_DIR / "api_compliance_call_log_v14_7.csv"
impact_summary_path = EXPORTS_DIR / "api_compliance_impact_summary_v14_7.csv"
report_path = EXPORTS_DIR / "api_compliance_impact_report_v14_7.md"

cols = st.columns(4)
if status_path.exists():
    status = json.loads(status_path.read_text(encoding="utf-8"))
else:
    status = {"compliance_status": "NO_RUNTIME_LOG_YET", "recent_logged_calls": 0, "recent_risky_projection_calls": 0}

cols[0].metric("Compliance status", status.get("compliance_status", "UNKNOWN"))
cols[1].metric("Recent API calls", status.get("recent_logged_calls", 0))
cols[2].metric("Risky projection calls", status.get("recent_risky_projection_calls", 0))
cols[3].metric("Min gap seconds", status.get("min_gap_seconds", "n/a"))

st.subheader("Effectiveness impact summary")
if impact_summary_path.exists():
    df = pd.read_csv(impact_summary_path)
    st.dataframe(df, use_container_width=True)
else:
    st.info("Run Verify_v14_7.bat or the impact analysis engine to generate the impact summary.")

st.subheader("API call audit log")
if call_log_path.exists():
    log = pd.read_csv(call_log_path)
    st.dataframe(log.tail(200), use_container_width=True)
else:
    st.info("No API call log yet. It will appear after the scanner runs with v14.7 installed.")

st.subheader("Compliance impact report")
if report_path.exists():
    st.markdown(report_path.read_text(encoding="utf-8"))
else:
    st.info("Report not generated yet.")
