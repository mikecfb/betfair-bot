from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
ENGINES = ROOT / "Engines"
EXPORTS = ROOT / "Exports"
if str(ENGINES) not in sys.path:
    sys.path.insert(0, str(ENGINES))

try:
    import platform_orchestrator_v14_9 as orch
except Exception as exc:
    orch = None
    ORCH_ERROR = str(exc)
else:
    ORCH_ERROR = ""

st.set_page_config(page_title="Betfair v14.9 Platform Control", page_icon="🧭", layout="wide")
st.title("🧭 Betfair Research Platform v14.9 Control Centre")
st.caption("One place to see what is running, what needs starting, and whether paper-trading visibility is sane. No live betting. No exchange execution. Obviously, because we enjoy not being banned.")

if orch is None:
    st.error(f"Could not load orchestrator: {ORCH_ERROR}")
    st.stop()

status = orch.write_status()
components = status.get("components", {})

st.subheader("Platform status")
cols = st.columns(3)
for idx, (name, meta) in enumerate(components.items()):
    with cols[idx % 3]:
        port = meta.get("port")
        running = meta.get("port_open")
        file_ok = meta.get("key_file_exists")
        if port:
            state = "RUNNING" if running else "NOT RUNNING"
        else:
            state = "CHECK MANUALLY"
        st.metric(name.replace("_", " ").title(), state)
        st.caption(f"File: {'OK' if file_ok else 'MISSING'}" + (f" | Port {port}" if port else ""))

st.divider()

st.subheader("Start controls")
st.info("These buttons open separate command windows on Windows. The dashboard itself displays information; the scanner is the component that collects live market data.")

c1, c2, c3, c4 = st.columns(4)
with c1:
    if st.button("Start scanner", use_container_width=True):
        st.success(orch.launch_component("scanner"))
with c2:
    if st.button("Start executive dashboard", use_container_width=True):
        st.success(orch.launch_component("executive_dashboard"))
with c3:
    if st.button("Start paper sessions dashboard", use_container_width=True):
        st.success(orch.launch_component("paper_sessions_dashboard"))
with c4:
    if st.button("Rebuild paper visibility", use_container_width=True):
        for m in orch.rebuild_research_outputs():
            st.code(m)

st.divider()

st.subheader("What this means")
st.markdown("""
### Current operating model

- **Scanner**: must be running to collect new market snapshots and scanner-driven paper trades.
- **Executive dashboard**: reads and explains research outputs.
- **Paper sessions dashboard**: shows both database paper trades and adaptive replay-simulated paper trades.
- **Compliance guard**: remains research-only. Live execution is still OFF.

### Important conclusion
If the paper sessions dashboard shows no active scanner trades, that does **not** mean the intelligence layer is useless. It means the old scanner-driven paper-trade path has not been producing many live candidates. v14.9 makes the adaptive simulated trade evidence visible so we can compare research expectancy against actual scanner paper activity.
""")

st.divider()

summary_path = EXPORTS / "paper_trade_visibility_summary_v14_9.csv"
detail_path = EXPORTS / "paper_trade_visibility_detail_v14_9.csv"
if summary_path.exists():
    summary = pd.read_csv(summary_path)
    st.subheader("Paper visibility summary")
    if summary.empty:
        st.warning("No paper trade visibility rows yet. Click 'Rebuild paper visibility' after running v14.5/v14.6/v14.8 engines or scanner cycles.")
    else:
        best = summary.sort_values("profit", ascending=False).head(1)
        if not best.empty:
            row = best.iloc[0]
            st.success(f"Best visible paper strategy: {row.get('strategy', 'unknown')} from {row.get('source', 'unknown')} | Profit: £{float(row.get('profit', 0)):,.2f} | Trades: {int(row.get('trades', 0))}")
        st.dataframe(summary, use_container_width=True, hide_index=True)
else:
    st.warning("Paper visibility summary has not been generated yet. Click 'Rebuild paper visibility'.")

with st.expander("Raw orchestrator status"):
    st.json(status)
