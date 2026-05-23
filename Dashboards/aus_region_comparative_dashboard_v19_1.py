from pathlib import Path
import json
import pandas as pd
import streamlit as st

st.set_page_config(page_title="AUS Region Comparative Intelligence v19.1", layout="wide")
ROOT = Path.cwd()
OUT = ROOT / "Exports" / "AUSRegionComparativeIntelligence_v19_1"


def read_csv(name):
    p = OUT / name
    if not p.exists():
        return pd.DataFrame(), f"Missing: {p}"
    try:
        return pd.read_csv(p), None
    except Exception as exc:
        return pd.DataFrame(), f"Could not read {name}: {exc}"


def read_json(name):
    p = OUT / name
    if not p.exists():
        return {}, f"Missing: {p}"
    try:
        return json.loads(p.read_text(encoding="utf-8")), None
    except Exception as exc:
        return {}, f"Could not read {name}: {exc}"

st.title("AUS Region Comparative Intelligence v19.1")
st.caption("Research-only cross-region mission control. AUS is treated as a separate regime, not a magic extra money tap. Humanity copes.")

status, status_err = read_json("aus_region_comparative_status_v19_1.json")
verdicts, verdicts_err = read_json("cross_region_governance_summary_v19_1.json")
profile, profile_err = read_csv("region_selectivity_profile_comparison_v19_1.csv")
trade, trade_err = read_csv("region_trade_performance_v19_1.csv")
cand, cand_err = read_csv("region_candidate_summary_v19_1.csv")
family, family_err = read_csv("region_family_survivability_v19_1.csv")
longi, longi_err = read_csv("longitudinal_region_progression_v19_1.csv")
rejected, rejected_err = read_csv("region_rejected_trade_reasons_v19_1.csv")

errs = [e for e in [status_err, verdicts_err, profile_err, trade_err, cand_err, family_err, longi_err, rejected_err] if e]
if errs:
    st.warning("Some outputs are missing. Run `python run_aus_region_comparative_intelligence_v19_1.py --once` first.")
    with st.expander("Missing/failed inputs"):
        for e in errs:
            st.write(e)

safety = status.get("safety", {}) if isinstance(status, dict) else {}
cols = st.columns(5)
cols[0].metric("Mode", status.get("mode", "UNKNOWN") if isinstance(status, dict) else "UNKNOWN")
cols[1].metric("Calls Betfair API", str(safety.get("calls_betfair_api", False)))
cols[2].metric("Places Orders", str(safety.get("places_orders", False)))
cols[3].metric("Regions", ", ".join(status.get("report_meta", {}).get("regions_seen", [])) if isinstance(status, dict) else "")
cols[4].metric("Output Folder", safety.get("output_dir", ""))

st.subheader("Plain-English Region Verdicts")
region_verdicts = verdicts.get("region_verdicts", {}) if isinstance(verdicts, dict) else {}
if region_verdicts:
    cols = st.columns(max(1, min(3, len(region_verdicts))))
    for i, (region, data) in enumerate(region_verdicts.items()):
        with cols[i % len(cols)]:
            st.markdown(f"### {region}")
            st.metric("Best Profile", data.get("best_profile", "NONE"))
            st.metric("Best Profile P&L", data.get("best_profile_pnl", 0))
            st.metric("Drawdown", data.get("best_profile_drawdown", 0))
            st.write(data.get("readiness_verdict", "UNKNOWN"))
else:
    st.info("No verdicts generated yet.")

st.subheader("UK/IRE vs AUS Trade Performance")
if not trade.empty:
    st.dataframe(trade, use_container_width=True)
    chart_df = trade[[c for c in ["region", "realistic_pnl", "worst_drawdown", "shadow_trades_taken", "hostile_trade_rate_percent", "unclassified_rate_percent"] if c in trade.columns]].set_index("region")
    st.bar_chart(chart_df[[c for c in ["realistic_pnl", "worst_drawdown"] if c in chart_df.columns]])
else:
    st.info("No trade performance data yet.")

st.subheader("Selectivity Profile Transfer Test")
if not profile.empty:
    best = profile.sort_values(["region", "realistic_pnl", "worst_drawdown"], ascending=[True, False, False])
    st.dataframe(best, use_container_width=True)
    pivot = profile.pivot_table(index="profile", columns="region", values="realistic_pnl", aggfunc="sum")
    st.bar_chart(pivot)
else:
    st.info("No profile comparison generated yet.")

st.subheader("Behavioural Family Survivability")
if not family.empty:
    region_filter = st.multiselect("Filter regions", sorted(family["region"].astype(str).unique()), default=sorted(family["region"].astype(str).unique()))
    f2 = family[family["region"].astype(str).isin(region_filter)] if region_filter else family
    st.dataframe(f2, use_container_width=True)
    top = f2.sort_values("total_pnl", ascending=False).head(20)
    if not top.empty:
        st.bar_chart(top.set_index("behavioural_family")["total_pnl"])
else:
    st.info("No family data yet.")

st.subheader("Candidate Supply by Region")
if not cand.empty:
    st.dataframe(cand, use_container_width=True)
else:
    st.info("No candidate summary generated yet.")

st.subheader("Longitudinal Region Progression")
if not longi.empty:
    st.dataframe(longi, use_container_width=True)
    if {"date", "region", "profile", "rolling_region_profile_pnl"}.issubset(longi.columns):
        chosen_profile = st.selectbox("Profile trend", sorted(longi["profile"].astype(str).unique()))
        trend = longi[longi["profile"].astype(str) == chosen_profile]
        if not trend.empty:
            st.line_chart(trend.pivot_table(index="date", columns="region", values="rolling_region_profile_pnl", aggfunc="last"))
else:
    st.info("No longitudinal data yet.")

st.subheader("Rejected Trade Reasons")
if not rejected.empty:
    reason_counts = rejected.groupby(["region", "selectivity_profile", "rejection_reason"]).size().reset_index(name="count").sort_values("count", ascending=False)
    st.dataframe(reason_counts.head(100), use_container_width=True)
else:
    st.info("No rejected trade reason data yet.")

with st.expander("Raw status JSON"):
    st.json(status)
