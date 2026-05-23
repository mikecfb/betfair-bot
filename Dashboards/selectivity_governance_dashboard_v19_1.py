"""Mission-control dashboard for Selectivity & Governance Refinement v19.1."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import streamlit as st

EXPORT_DIR = Path("Exports") / "SelectivityGovernanceRefinement_v19_1"
PROFILE_CSV = EXPORT_DIR / "selectivity_profile_comparison_v19_1.csv"
FILTERED_LEDGER = EXPORT_DIR / "selectivity_filtered_trade_ledger_v19_1.csv"
REJECTED_CSV = EXPORT_DIR / "rejected_trade_reasons_v19_1.csv"
FAMILY_CSV = EXPORT_DIR / "family_selectivity_report_v19_1.csv"
SUMMARY_JSON = EXPORT_DIR / "governance_profile_summary_v19_1.json"
PLAIN_MD = EXPORT_DIR / "daily_selectivity_plain_english_report_v19_1.md"
LONG_CSV = EXPORT_DIR / "longitudinal_selectivity_progression_v19_1.csv"

st.set_page_config(page_title="Selectivity Governance v19.1", layout="wide")


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path, low_memory=False)
    except Exception:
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


def pct(v: Any) -> str:
    try:
        return f"{float(v):,.2f}%"
    except Exception:
        return "0.00%"


def verdict_badge(verdict: str) -> str:
    upper = str(verdict).upper()
    if "PROMISING" in upper or "POSITIVE" in upper or "IMPROVED" in upper:
        return "🟢 " + verdict
    if "LOSS_REDUCED" in upper or "WARNING" in upper or "FLAT" in upper:
        return "🟠 " + verdict
    if "REJECT" in upper or "NEGATIVE" in upper or "TOO_STRICT" in upper:
        return "🔴 " + verdict
    return "⚪ " + verdict


st.title("Selectivity & Governance Refinement v19.1")
st.caption("Research-only mission control. It models tighter selection against live-shadow evidence. It does not place bets, alter scanner cadence, or touch strategy config. Imagine restraint. Rare, but here we are.")

comparison = read_csv(PROFILE_CSV)
ledger = read_csv(FILTERED_LEDGER)
rejected = read_csv(REJECTED_CSV)
family = read_csv(FAMILY_CSV)
longitudinal = read_csv(LONG_CSV)
summary = read_json(SUMMARY_JSON)

if comparison.empty:
    st.warning("No selectivity outputs found yet. Run: python run_selectivity_governance_refinement_v19_1.py --once")
    st.stop()

baseline = comparison[comparison["profile"] == "BASELINE"].iloc[0] if (comparison["profile"] == "BASELINE").any() else comparison.iloc[0]
best_name = summary.get("best_profile") or comparison.sort_values("pnl_vs_baseline", ascending=False).iloc[0].get("profile", "UNKNOWN")
best = comparison[comparison["profile"] == best_name].iloc[0] if best_name in set(comparison["profile"]) else comparison.iloc[0]

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Baseline P&L", money(baseline.get("realistic_pnl", 0)))
c2.metric("Best Profile", str(best.get("profile", "UNKNOWN")))
c3.metric("Best P&L", money(best.get("realistic_pnl", 0)), delta=money(best.get("pnl_vs_baseline", 0)))
c4.metric("Trade Reduction", pct(best.get("trade_reduction_percent", 0)))
c5.metric("Worst Drawdown", money(best.get("worst_drawdown", 0)))

st.subheader("Plain English Verdict")
if PLAIN_MD.exists():
    st.markdown(PLAIN_MD.read_text(encoding="utf-8"))
else:
    st.info(verdict_badge(str(best.get("operational_verdict", "UNKNOWN"))))

st.subheader("Profile Comparison")
show_cols = [c for c in ["profile", "trades_allowed", "trades_rejected", "closed_trades", "profitable_trades", "strike_rate_percent", "realistic_pnl", "pnl_vs_baseline", "worst_drawdown", "trade_reduction_percent", "best_family", "worst_family", "operational_verdict"] if c in comparison.columns]
st.dataframe(comparison[show_cols], use_container_width=True, hide_index=True)

chart_df = comparison[comparison["profile"] != "BASELINE"].copy()
if not chart_df.empty and "profile" in chart_df.columns:
    st.subheader("Would Tighter Selection Have Helped?")
    left, right = st.columns(2)
    with left:
        st.caption("P&L by selectivity profile")
        st.bar_chart(chart_df.set_index("profile")[["realistic_pnl"]])
    with right:
        st.caption("Trades allowed by profile")
        st.bar_chart(chart_df.set_index("profile")[["trades_allowed"]])

st.subheader("Family Quality")
if family.empty:
    st.info("No family report available yet.")
else:
    fam_profile = st.selectbox("Profile", options=sorted(family["selectivity_profile"].dropna().unique().tolist()), index=0)
    fam_view = family[family["selectivity_profile"] == fam_profile].sort_values("realistic_pnl", ascending=False)
    st.dataframe(fam_view, use_container_width=True, hide_index=True)

st.subheader("Rejected Trade Reasons")
if rejected.empty:
    st.info("No rejected trades recorded. Either no data exists or the profile is too loose.")
else:
    rprofile = st.selectbox("Rejected profile", options=sorted(rejected["selectivity_profile"].dropna().unique().tolist()), index=0)
    rview = rejected[rejected["selectivity_profile"] == rprofile].head(50)
    st.dataframe(rview, use_container_width=True, hide_index=True)

st.subheader("Longitudinal Progression")
if longitudinal.empty:
    st.info("No longitudinal progression yet. This becomes useful after several daily runs, because time is cruel but informative.")
else:
    lp = st.multiselect("Profiles to plot", options=sorted(longitudinal["selectivity_profile"].dropna().unique().tolist()), default=sorted(longitudinal["selectivity_profile"].dropna().unique().tolist())[:4])
    lview = longitudinal[longitudinal["selectivity_profile"].isin(lp)].copy()
    if not lview.empty and {"profile_trade_date", "selectivity_profile", "cumulative_pnl"}.issubset(lview.columns):
        pivot = lview.pivot_table(index="profile_trade_date", columns="selectivity_profile", values="cumulative_pnl", aggfunc="last")
        st.line_chart(pivot)
    st.dataframe(lview.tail(100), use_container_width=True, hide_index=True)

with st.expander("Raw filtered ledger"):
    if ledger.empty:
        st.info("Filtered ledger not available.")
    else:
        st.dataframe(ledger.tail(300), use_container_width=True, hide_index=True)

with st.expander("Safety status"):
    st.json(summary.get("safety", {}))
