from pathlib import Path
import json
import pandas as pd
import streamlit as st

ROOT = Path(".")
OUT = ROOT / "Exports" / "ObservationControlCentre_v19_1"

st.set_page_config(
    page_title="Observation Control Centre v19.1",
    page_icon="📡",
    layout="wide",
)

st.title("📡 Observation Control Centre v19.1")
st.caption("Research-only monitoring for freshness, data quality, sample confidence and governance stability.")


def read_csv(name: str) -> pd.DataFrame:
    p = OUT / name
    if not p.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(p)
    except Exception as exc:
        st.warning(f"Could not read {name}: {exc}")
        return pd.DataFrame()


def read_json(name: str) -> dict:
    p = OUT / name
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        st.warning(f"Could not read {name}: {exc}")
        return {}


summary = read_json("observation_control_summary_v19_1.json")
fresh = read_csv("observation_system_freshness_v19_1.csv")
daily = read_csv("observation_daily_performance_v19_1.csv")
confidence = read_csv("observation_sample_confidence_v19_1.csv")
warnings = read_csv("observation_data_quality_warnings_v19_1.csv")
gov = read_csv("observation_governance_stability_v19_1.csv")
region = read_csv("observation_region_integrity_v19_1.csv")
longitudinal = read_csv("longitudinal_observation_progression_v19_1.csv")
plain_path = OUT / "observation_plain_english_report_v19_1.md"

if not summary:
    st.error("No observation summary found. Run: python run_observation_control_centre_v19_1.py --once")
    st.stop()

posture = summary.get("recommended_posture", "UNKNOWN")
freshness = summary.get("freshness", {})
dq = summary.get("data_quality", {})
sample = summary.get("sample_confidence", {})
governance = summary.get("governance", {})

cols = st.columns(5)
cols[0].metric("Posture", posture)
cols[1].metric("Fresh files", freshness.get("fresh_files", 0))
cols[2].metric("Problem files", freshness.get("problem_files", 0))
cols[3].metric("Data warnings", dq.get("warning_rows", 0))
cols[4].metric("Best confidence", sample.get("best_label", "UNKNOWN"))

cols = st.columns(3)
cols[0].metric("Best profile", governance.get("current_best_profile", "UNKNOWN"))
cols[1].metric("Balanced still best?", "YES" if governance.get("balanced_still_best") else "NO")
cols[2].metric("Observed layers", len(summary.get("performance", {}).get("layers_seen", [])))

if plain_path.exists():
    with st.expander("Plain-English Report", expanded=True):
        st.markdown(plain_path.read_text(encoding="utf-8"))

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "Freshness",
    "Daily Performance",
    "Sample Confidence",
    "Data Quality",
    "Governance Stability",
    "Region Integrity",
])

with tab1:
    st.subheader("Is the system alive?")
    if not fresh.empty:
        st.dataframe(fresh, use_container_width=True)
    else:
        st.info("No freshness export available.")

with tab2:
    st.subheader("Performance over time")
    if not daily.empty:
        chart_df = daily.copy()
        if "date" in chart_df.columns and "realistic_pnl" in chart_df.columns:
            chart_df["date"] = chart_df["date"].astype(str)
            st.line_chart(chart_df, x="date", y="realistic_pnl")
        st.dataframe(daily, use_container_width=True)
    else:
        st.info("No daily performance export available.")

with tab3:
    st.subheader("Is the sample big enough to trust?")
    if not confidence.empty:
        st.dataframe(confidence, use_container_width=True)
    else:
        st.info("No sample confidence export available.")

with tab4:
    st.subheader("What might contaminate the research?")
    if not warnings.empty:
        st.dataframe(warnings, use_container_width=True)
    else:
        st.success("No data quality warnings available.")

with tab5:
    st.subheader("Is governance stable or drifting?")
    if not gov.empty:
        st.dataframe(gov, use_container_width=True)
    else:
        st.info("No governance stability export available.")

with tab6:
    st.subheader("Are AUS and UK/IRE still separated?")
    if not region.empty:
        st.dataframe(region, use_container_width=True)
    else:
        st.info("No region integrity export available.")

st.divider()
st.subheader("Longitudinal Observation Progression")
if not longitudinal.empty:
    st.dataframe(longitudinal, use_container_width=True)
else:
    st.info("Longitudinal observation has not accumulated yet.")
