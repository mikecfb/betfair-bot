from __future__ import annotations

from pathlib import Path
import json
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
REPORTS = ROOT / "Reports" / "Structure"
AUDIT = REPORTS / "project_structure_audit_v15_0.csv"
STATUS = REPORTS / "project_structure_status_v15_0.json"

st.set_page_config(page_title="Betfair v15.0 Structure Guard", layout="wide")
st.title("🧹 Betfair Research Platform v15.0 Structure Guard")
st.caption("A dashboard for stopping the root folder from becoming a landfill with Python imports.")

if STATUS.exists():
    status = json.loads(STATUS.read_text(encoding="utf-8"))
    st.success("Structure guard installed and reporting.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Moved by safe tidy", status.get("moved_count", 0))
    c2.metric("Safe tidy applied", str(status.get("safe_tidy_applied", False)))
    c3.metric("Audit available", "YES" if AUDIT.exists() else "NO")
else:
    st.warning("No v15.0 structure status found yet. Run Apply_v15_0_Structure_Foundation.bat or Verify_v15_0.bat.")

if AUDIT.exists():
    df = pd.read_csv(AUDIT)
    st.subheader("Plain-English conclusion")
    review = int((df["recommended_action"].astype(str).str.contains("REVIEW", na=False)).sum())
    move = int((df["recommended_action"] == "MOVE").sum())
    keep = int((df["recommended_action"].astype(str).str.contains("KEEP", na=False)).sum())
    st.write(f"The root folder currently has **{len(df)} classified items**. **{keep}** are safe to keep, **{move}** are safe low-risk moves, and **{review}** should be reviewed before moving because dashboards or launchers may still depend on them.")
    st.info("The guard deliberately avoids moving CSV/JSON/MD outputs automatically. Annoying, yes. Safer than breaking the platform because a dashboard expected a legacy path.")
    st.subheader("Root folder classification")
    st.dataframe(df, use_container_width=True)
else:
    st.error("Audit CSV missing.")
