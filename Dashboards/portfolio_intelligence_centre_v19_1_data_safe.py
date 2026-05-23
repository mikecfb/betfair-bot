"""
Data-safe companion wrapper for Portfolio Intelligence v19.1.
This dashboard does not replace the original Portfolio Intelligence file. It surfaces the
Longitudinal Data Governance outputs so portfolio comparisons can avoid raw NaN display.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import streamlit as st

st.set_page_config(page_title="Portfolio Intelligence Data-Safe View", layout="wide")
st.title("Portfolio Intelligence: Data-Safe View")
st.caption("Companion view that blocks raw NaN comparisons and explains missing baselines.")

OUT = Path("Exports") / "LongitudinalDataGovernance_v19_1"
status = OUT / "longitudinal_data_governance_status_v19_1.json"

if st.button("Run Data Governance Audit"):
    with st.spinner("Running data governance audit..."):
        result = subprocess.run([sys.executable, "run_longitudinal_data_governance_v19_1.py", "--once"], capture_output=True, text=True, timeout=300)
        if result.returncode == 0:
            st.success("Data governance audit complete.")
        else:
            st.error("Data governance audit failed.")
            st.code(result.stderr or result.stdout)

if not status.exists():
    st.warning("No data governance outputs found yet. Run the audit first.")
else:
    st.info("Open the dedicated Longitudinal Data Governance dashboard for the full report:")
    st.code("streamlit run Dashboards/longitudinal_data_governance_dashboard_v19_1.py --server.port 8527")
    plain = OUT / "plain_english_data_governance_report_v19_1.md"
    if plain.exists():
        st.markdown(plain.read_text(encoding="utf-8"))
