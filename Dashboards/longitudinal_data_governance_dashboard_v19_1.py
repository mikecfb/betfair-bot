from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd
import streamlit as st

try:
    from zoneinfo import ZoneInfo
    from datetime import datetime, timezone
except Exception:
    ZoneInfo = None

ROOT = Path.cwd()
OUT = ROOT / "Exports" / "LongitudinalDataGovernance_v19_1"

st.set_page_config(page_title="Longitudinal Data Governance v19.1", layout="wide")


def read_csv(name: str) -> pd.DataFrame:
    p = OUT / name
    if not p.exists() or p.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(p)
    except Exception as exc:
        st.warning(f"Could not read {name}: {exc}")
        return pd.DataFrame()


def read_json(name: str) -> dict:
    p = OUT / name
    if not p.exists() or p.stat().st_size == 0:
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        st.warning(f"Could not read {name}: {exc}")
        return {}


def safe_float(v):
    try:
        if v is None or str(v).strip() == "":
            return None
        f = float(v)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except Exception:
        return None


def money(v) -> str:
    f = safe_float(v)
    if f is None:
        return "Not available"
    sign = "-" if f < 0 else ""
    return f"{sign}£{abs(f):,.2f}"


def pct(v) -> str:
    f = safe_float(v)
    if f is None:
        return "Not available"
    return f"{f:.2f}%"


def bool_label(v) -> str:
    return "Yes" if str(v).lower() in {"true", "1", "yes"} else "No"


def badge(label: str) -> str:
    label = str(label or "UNKNOWN")
    if label in {"STRONG", "USEFUL"}:
        return "🟢 " + label
    if label in {"USEFUL_WITH_WARNINGS", "EMERGING", "WATCH"}:
        return "🟠 " + label
    return "🔴 " + label

status = read_json("longitudinal_data_governance_status_v19_1.json")
summary = read_json("baseline_confidence_summary_v19_1.json")
baselines = read_csv("baseline_inventory_v19_1.csv")
comparisons = read_csv("comparison_validity_report_v19_1.csv")
findings = read_csv("data_governance_findings_v19_1.csv")
missing = read_csv("missing_value_audit_v19_1.csv")
continuity = read_csv("longitudinal_continuity_report_v19_1.csv")

st.title("Longitudinal Data Governance & Baseline Intelligence v19.1")
st.caption("Truth layer for performance reporting. Stops missing data pretending to be money, which is rude even by software standards.")

if not status:
    st.error("No governance status found. Run: python run_longitudinal_data_governance_v19_1.py --once")
    st.stop()

s = status.get("summary", {})
col1, col2, col3, col4 = st.columns(4)
col1.metric("Baselines", s.get("baseline_count", "Not available"))
col2.metric("Valid comparisons", s.get("valid_comparisons", "Not available"))
col3.metric("Invalid comparisons", s.get("invalid_comparisons", "Not available"))
col4.metric("High severity findings", s.get("high_severity_findings", "Not available"))

st.subheader("Plain-English verdict")
plain_path = OUT / "plain_english_data_governance_report_v19_1.md"
if plain_path.exists():
    st.markdown(plain_path.read_text(encoding="utf-8"))
else:
    st.info("Plain-English report not available yet.")

st.subheader("Baseline confidence")
if baselines.empty:
    st.warning("No baseline inventory available.")
else:
    display = baselines.copy()
    if "profit_loss" in display.columns:
        display["profit_loss_display"] = display["profit_loss"].apply(money)
    if "confidence_label" in display.columns:
        display["confidence"] = display["confidence_label"].apply(badge)
    cols = [c for c in ["baseline_label", "profit_loss_display", "trades_or_candidates", "days_observed", "confidence", "valid_for_comparison", "plain_english", "source_file"] if c in display.columns]
    st.dataframe(display[cols], use_container_width=True, hide_index=True)

st.subheader("Comparison validity")
if comparisons.empty:
    st.warning("No comparison report available.")
else:
    display = comparisons.copy()
    for c in ["left_profit_loss", "right_profit_loss", "change_profit_loss"]:
        if c in display.columns:
            display[c + "_display"] = display[c].apply(money)
    cols = [c for c in ["comparison_label", "valid_comparison", "left_profit_loss_display", "right_profit_loss_display", "change_display", "reason", "what_data_is_needed"] if c in display.columns]
    st.dataframe(display[cols], use_container_width=True, hide_index=True)

st.subheader("Continuity monitor")
if continuity.empty:
    st.info("No continuity report yet.")
else:
    c = continuity.iloc[0].to_dict()
    a,b,c3,d = st.columns(4)
    a.metric("Observed days", c.get("observed_days", "Not available"))
    b.metric("Valid baselines", c.get("valid_baselines", "Not available"))
    c3.metric("High severity findings", c.get("high_severity_findings", "Not available"))
    d.metric("Continuity", c.get("continuity_label", "Not available"))
    st.write(c.get("plain_english", ""))

st.subheader("Data quality findings")
if findings.empty:
    st.success("No findings recorded. Either everything is tidy, or the goblins are hiding better.")
else:
    sev = st.multiselect("Filter severity", sorted(findings["severity"].dropna().unique().tolist()) if "severity" in findings.columns else [], default=sorted(findings["severity"].dropna().unique().tolist()) if "severity" in findings.columns else [])
    f = findings
    if sev and "severity" in f.columns:
        f = f[f["severity"].isin(sev)]
    cols = [c for c in ["severity", "finding_type", "source_key", "column", "affected_count", "plain_english"] if c in f.columns]
    st.dataframe(f[cols], use_container_width=True, hide_index=True)

st.subheader("Missing value audit")
if missing.empty:
    st.success("No configured missing-value audit warnings.")
else:
    cols = [c for c in ["severity", "finding_type", "source_key", "column", "affected_count", "plain_english"] if c in missing.columns]
    st.dataframe(missing[cols], use_container_width=True, hide_index=True)

st.divider()
st.caption("Research-only dashboard. No Betfair API calls. No scanner/config/DB mutations. It just refuses to lie about missing data, revolutionary stuff apparently.")
