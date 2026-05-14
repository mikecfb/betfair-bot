from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Betfair Research Command Centre v12.5", page_icon="🐎", layout="wide")

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name.lower() == "dashboards" else HERE
SUMMARY_JSON = ROOT / "v12_latest_research_summary.json"
SCORECARD_CSV = ROOT / "v12_latest_research_scorecard.csv"
RUNS_DIR = ROOT / "research_runs"


def read_csv(name: str) -> pd.DataFrame:
    path = ROOT / name
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.warning(f"Could not read {name}: {exc}")
        return pd.DataFrame()


def read_json(path: Path) -> Dict[str, Any]:
    if not path.exists() or path.stat().st_size == 0:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        st.warning(f"Could not read {path.name}: {exc}")
        return {}


def metric_value(df: pd.DataFrame, column: str, default=0):
    if df.empty or column not in df.columns:
        return default
    return df[column].iloc[0]


def latest_run_dirs():
    if not RUNS_DIR.exists():
        return []
    return sorted([p for p in RUNS_DIR.iterdir() if p.is_dir()], reverse=True)


summary = read_json(SUMMARY_JSON)
scorecard = read_csv("v12_latest_research_scorecard.csv")

st.title("🐎 Betfair Research Command Centre v12.5")
st.caption("Consolidated research command centre. Legacy path calibration retired. Behaviour-aware candidate diagnostics added. No live-money logic. No heroic nonsense. Just evidence.")

if not summary:
    st.warning("No v12 research summary found yet. Run: python research_orchestrator.py")
else:
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Run ID", summary.get("run_id", "unknown"))
    counts = summary.get("status_counts", {}) or {}
    c2.metric("OK steps", counts.get("ok", 0))
    c3.metric("Skipped/missing", counts.get("missing_script", 0))
    c4.metric("Errors", counts.get("error", 0))

# Main operational figures from current files
trades_summary = read_csv("dynamic_trade_management_summary.csv")
exit_summary = read_csv("adaptive_exit_research_summary.csv")
behaviour_summary = read_csv("composite_behaviour_summary.csv")
behaviour_detail = read_csv("composite_behaviour_detail.csv")
candidate_diag_summary = read_csv("behaviour_candidate_diagnostics_summary.csv")
candidate_diag_factors = read_csv("behaviour_candidate_risk_factors.csv")
regional_summary = read_csv("regional_market_summary.csv")
regional_behaviour = read_csv("regional_behaviour_summary.csv")
quality_summary = read_csv("quality_score_summary.csv")
validation_summary = read_csv("quality_outcome_validation_summary.csv")
replay_summary = read_csv("trade_replay_summary.csv")
lifecycle_summary = read_csv("trade_lifecycle_summary.csv")
temporal_summary = read_csv("temporal_edge_summary.csv")

st.subheader("Current research health")
h1, h2, h3, h4, h5, h6 = st.columns(6)
if not quality_summary.empty and "count" in quality_summary.columns:
    h1.metric("Quality rows", int(pd.to_numeric(quality_summary["count"], errors="coerce").fillna(0).sum()))
else:
    h1.metric("Quality rows", 0)

if not validation_summary.empty and {"validated"}.issubset(validation_summary.columns):
    h2.metric("Validated signals", int(pd.to_numeric(validation_summary["validated"], errors="coerce").fillna(0).sum()))
else:
    h2.metric("Validated signals", 0)

if not lifecycle_summary.empty:
    h3.metric("Lifecycle types", len(lifecycle_summary))
elif not replay_summary.empty:
    h3.metric("Replay path types", len(replay_summary))
else:
    h3.metric("Path types", 0)

if not trades_summary.empty:
    h4.metric("Management scenarios", len(trades_summary))
else:
    h4.metric("Management scenarios", 0)

if not exit_summary.empty:
    h5.metric("Adaptive exit scenarios", len(exit_summary))
else:
    h5.metric("Adaptive exit scenarios", 0)

if not behaviour_summary.empty:
    h6.metric("Behaviour types", len(behaviour_summary))
else:
    h6.metric("Behaviour types", 0)

st.subheader("Behaviour-aware candidate diagnostics")
d1, d2, d3 = st.columns(3)
if not candidate_diag_summary.empty:
    d1.metric("Candidate diagnostic profiles", len(candidate_diag_summary))
    if "signals" in candidate_diag_summary.columns:
        d2.metric("Diagnostic rows summarised", int(pd.to_numeric(candidate_diag_summary["signals"], errors="coerce").fillna(0).sum()))
    else:
        d2.metric("Diagnostic rows summarised", 0)
    if "stop_first_no_relief_proxy_rate" in candidate_diag_summary.columns:
        d3.metric("Worst no-relief risk", f"{pd.to_numeric(candidate_diag_summary['stop_first_no_relief_proxy_rate'], errors='coerce').max():.1f}%")
    else:
        d3.metric("Worst no-relief risk", "0%")
else:
    d1.metric("Candidate diagnostic profiles", 0)
    d2.metric("Diagnostic rows summarised", 0)
    d3.metric("Worst no-relief risk", "0%")

st.subheader("Regional segmentation")
r1, r2, r3 = st.columns(3)
if not regional_summary.empty:
    r1.metric("Regional buckets", len(regional_summary))
    r2.metric("Regional paper trades", int(pd.to_numeric(regional_summary.get("paper_trades", 0), errors="coerce").fillna(0).sum()))
    r3.metric("Regional closed trades", int(pd.to_numeric(regional_summary.get("closed_trades", 0), errors="coerce").fillna(0).sum()))
else:
    r1.metric("Regional buckets", 0)
    r2.metric("Regional paper trades", 0)
    r3.metric("Regional closed trades", 0)


tabs = st.tabs([
    "Scorecard",
    "Pipeline run",
    "Entry validation",
    "Path behaviour",
    "Trade management",
    "Adaptive exits",
    "Composite behaviour",
    "Candidate diagnostics",
    "Regional intelligence",
    "Recommendations",
    "Archived runs",
])

with tabs[0]:
    st.subheader("Unified v12 scorecard")
    if scorecard.empty:
        st.info("No scorecard yet. Run: python research_orchestrator.py")
    else:
        st.dataframe(scorecard, width="stretch", hide_index=True)

with tabs[1]:
    st.subheader("Pipeline steps")
    steps = pd.DataFrame(summary.get("steps", [])) if summary else pd.DataFrame()
    if steps.empty:
        st.info("No pipeline run recorded.")
    else:
        show = steps[[c for c in ["name", "script", "status", "returncode", "seconds", "message"] if c in steps.columns]].copy()
        st.dataframe(show, width="stretch", hide_index=True)
        bad = show[show["status"].isin(["error", "missing_script"])] if "status" in show else pd.DataFrame()
        if not bad.empty:
            st.warning("Some scripts errored or were missing. Path calibration is now retired; any remaining errors are worth checking.")

with tabs[2]:
    st.subheader("Entry scoring and outcome validation")
    c1, c2 = st.columns(2)
    with c1:
        st.write("Quality score summary")
        st.dataframe(quality_summary, width="stretch", hide_index=True)
    with c2:
        st.write("Outcome validation summary")
        st.dataframe(validation_summary, width="stretch", hide_index=True)
    if not validation_summary.empty and {"quality_grade", "target_1_rate"}.issubset(validation_summary.columns):
        st.bar_chart(validation_summary.set_index("quality_grade")["target_1_rate"], width="stretch")

with tabs[3]:
    st.subheader("Path and lifecycle behaviour")
    if not replay_summary.empty:
        st.write("Trade replay summary")
        st.dataframe(replay_summary, width="stretch", hide_index=True)
        numeric_cols = [c for c in ["trades", "count", "strike_rate", "target_first_rate"] if c in replay_summary.columns]
        if "path_type" in replay_summary.columns and numeric_cols:
            st.bar_chart(replay_summary.set_index("path_type")[numeric_cols[0]], width="stretch")
    elif not lifecycle_summary.empty:
        st.write("Trade lifecycle summary")
        st.dataframe(lifecycle_summary, width="stretch", hide_index=True)
    else:
        st.info("No replay/lifecycle summaries found yet.")

with tabs[4]:
    st.subheader("Dynamic trade management research")
    if trades_summary.empty:
        st.info("No dynamic trade management summary found. Run: python dynamic_trade_management_engine.py")
    else:
        st.dataframe(trades_summary, width="stretch", hide_index=True)
        pnl_col = "pnl" if "pnl" in trades_summary.columns else "pnl_total" if "pnl_total" in trades_summary.columns else None
        scenario_col = "scenario" if "scenario" in trades_summary.columns else None
        if pnl_col and scenario_col:
            chart = trades_summary.copy()
            chart[pnl_col] = pd.to_numeric(chart[pnl_col], errors="coerce")
            st.bar_chart(chart.set_index(scenario_col)[pnl_col], width="stretch")

with tabs[5]:
    st.subheader("Adaptive exit research")
    if exit_summary.empty:
        st.info("No adaptive exit summary found. Run: python adaptive_exit_research_engine.py")
    else:
        st.dataframe(exit_summary, width="stretch", hide_index=True)
        pnl_col = "pnl_total" if "pnl_total" in exit_summary.columns else "pnl" if "pnl" in exit_summary.columns else None
        scenario_col = "scenario" if "scenario" in exit_summary.columns else None
        if pnl_col and scenario_col:
            chart = exit_summary.copy()
            chart[pnl_col] = pd.to_numeric(chart[pnl_col], errors="coerce")
            st.bar_chart(chart.set_index(scenario_col)[pnl_col], width="stretch")
    diag = read_csv("adaptive_exit_rule_diagnostics.csv")
    if not diag.empty:
        st.write("Rule diagnostics")
        st.dataframe(diag, width="stretch", hide_index=True)

with tabs[6]:
    st.subheader("Composite behaviour scoring")
    if behaviour_summary.empty:
        st.info("No composite behaviour summary found. Run: python composite_behaviour_engine.py")
    else:
        st.dataframe(behaviour_summary, width="stretch", hide_index=True)
        if {"composite_behaviour_type", "avg_behaviour_score"}.issubset(behaviour_summary.columns):
            chart = behaviour_summary.copy()
            chart["avg_behaviour_score"] = pd.to_numeric(chart["avg_behaviour_score"], errors="coerce")
            st.bar_chart(chart.set_index("composite_behaviour_type")["avg_behaviour_score"], width="stretch")
    false_pos = read_csv("composite_false_positive_signatures.csv")
    if not false_pos.empty:
        st.write("False-positive signatures")
        st.dataframe(false_pos, width="stretch", hide_index=True)
    if not behaviour_detail.empty:
        with st.expander("Top scored behaviour examples"):
            cols = [
                "trade_id", "composite_behaviour_type", "composite_behaviour_score",
                "actual_result", "event_name", "market_name", "runner_name",
                "mfe_ticks", "mae_ticks", "spread_widened_by", "depth_fade_percent",
                "positive_behaviour_notes", "risk_behaviour_notes",
            ]
            st.dataframe(behaviour_detail[[c for c in cols if c in behaviour_detail.columns]].head(100), width="stretch", hide_index=True)


with tabs[7]:
    st.subheader("Behaviour-aware candidate diagnostics")
    if candidate_diag_summary.empty:
        st.info("No candidate diagnostics found. Run: python Engines/behaviour_candidate_diagnostics_engine.py")
    else:
        st.dataframe(candidate_diag_summary, width="stretch", hide_index=True)
        if {"behaviour_candidate_profile", "stop_first_no_relief_proxy_rate"}.issubset(candidate_diag_summary.columns):
            chart = candidate_diag_summary.copy()
            chart["label"] = chart["behaviour_candidate_profile"].astype(str) + " | " + chart["behaviour_risk_band"].astype(str)
            chart["stop_first_no_relief_proxy_rate"] = pd.to_numeric(chart["stop_first_no_relief_proxy_rate"], errors="coerce")
            st.bar_chart(chart.set_index("label")["stop_first_no_relief_proxy_rate"], width="stretch")
    if not candidate_diag_factors.empty:
        st.write("Candidate risk factors")
        st.dataframe(candidate_diag_factors, width="stretch", hide_index=True)
    diag_json = read_json(ROOT / "behaviour_candidate_diagnostics_recommendations.json")
    if diag_json:
        with st.expander("Candidate diagnostic recommendations"):
            st.json(diag_json)

with tabs[8]:
    st.subheader("Regional market intelligence")
    if regional_summary.empty:
        st.info("No regional summary found. Run: python market_region_engine.py")
    else:
        st.dataframe(regional_summary, width="stretch", hide_index=True)
        if {"market_region", "paper_trades"}.issubset(regional_summary.columns):
            chart = regional_summary.copy()
            chart["paper_trades"] = pd.to_numeric(chart["paper_trades"], errors="coerce")
            st.bar_chart(chart.set_index("market_region")["paper_trades"], width="stretch")
    if not regional_behaviour.empty:
        st.write("Behaviour by region")
        st.dataframe(regional_behaviour, width="stretch", hide_index=True)
    reg_json = read_json(ROOT / "regional_market_recommendations.json")
    if reg_json:
        with st.expander("Regional recommendations"):
            st.json(reg_json)

with tabs[9]:
    st.subheader("Current recommendations")
    recs = summary.get("recommendations", []) if summary else []
    if recs:
        for rec in recs:
            st.write(f"• {rec}")
    else:
        st.info("No recommendations generated yet.")
    rec_jsons = [
        "adaptive_exit_recommendations.json",
        "dynamic_trade_management_recommendations.json",
        "strategy_recommendation.json",
        "composite_behaviour_recommendations.json",
        "behaviour_candidate_diagnostics_recommendations.json",
        "regional_market_recommendations.json",
    ]
    for name in rec_jsons:
        data = read_json(ROOT / name)
        if data:
            with st.expander(name):
                st.json(data)

with tabs[10]:
    st.subheader("Archived research runs")
    runs = latest_run_dirs()
    if not runs:
        st.info("No archived runs yet.")
    else:
        run_rows = []
        for p in runs[:50]:
            js = read_json(p / "v12_research_summary.json")
            run_rows.append({
                "run_id": p.name,
                "created_utc": js.get("created_utc", ""),
                "ok": (js.get("status_counts", {}) or {}).get("ok", 0),
                "errors": (js.get("status_counts", {}) or {}).get("error", 0),
                "missing": (js.get("status_counts", {}) or {}).get("missing_script", 0),
                "folder": str(p),
            })
        st.dataframe(pd.DataFrame(run_rows), width="stretch", hide_index=True)

st.warning("Research outputs are evidence, not permission to go live. Paper mode remains the grown-up setting.")
