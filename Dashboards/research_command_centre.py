from __future__ import annotations

import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd
import streamlit as st

# -----------------------------------------------------------------------------
# Betfair Research Command Centre v13
# Unified dashboard. Research/diagnostics only. Does not alter scanner logic.
# -----------------------------------------------------------------------------

APP_VERSION = "v13.6.1 Unified Research Command Centre"

THIS_FILE = Path(__file__).resolve()
ROOT_DIR = THIS_FILE.parent.parent if THIS_FILE.parent.name.lower() == "dashboards" else THIS_FILE.parent
ENGINES_DIR = ROOT_DIR / "Engines"
DASHBOARDS_DIR = ROOT_DIR / "Dashboards"
EXPORTS_DIR = ROOT_DIR / "Exports"
DB_PATH = ROOT_DIR / "betfair_trading_lab.db"

st.set_page_config(page_title="Betfair Research Command Centre v13.6.1", page_icon="🐎", layout="wide")

# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------

def first_existing(*names: str) -> Optional[Path]:
    """Prefer root generated files, then Exports mirror."""
    for name in names:
        p = ROOT_DIR / name
        if p.exists():
            return p
        p2 = EXPORTS_DIR / name
        if p2.exists():
            return p2
    return None


@st.cache_data(ttl=20)
def read_csv_cached(path_str: str) -> pd.DataFrame:
    path = Path(path_str)
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def load_csv(name: str) -> pd.DataFrame:
    p = first_existing(name)
    return read_csv_cached(str(p)) if p else pd.DataFrame()


def load_json(name: str) -> Dict[str, Any]:
    p = first_existing(name)
    if not p:
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(v):
            return default
        return float(v)
    except Exception:
        return default


def money(v: Any) -> str:
    return f"£{safe_float(v):,.2f}"


def pct(v: Any) -> str:
    return f"{safe_float(v):.1f}%"


def file_age_text(path: Path) -> str:
    try:
        modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
        age = datetime.now(timezone.utc) - modified
        mins = int(age.total_seconds() // 60)
        if mins < 60:
            return f"{mins}m ago"
        hours = mins // 60
        return f"{hours}h {mins % 60}m ago"
    except Exception:
        return "unknown"


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row is not None


@st.cache_data(ttl=10)
def db_table(name: str, limit: int = 5000) -> pd.DataFrame:
    if not DB_PATH.exists():
        return pd.DataFrame()
    try:
        with sqlite3.connect(DB_PATH, timeout=10) as conn:
            if not table_exists(conn, name):
                return pd.DataFrame()
            return pd.read_sql_query(f"SELECT * FROM {name} ORDER BY id DESC LIMIT ?", conn, params=(limit,))
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=10)
def db_count(name: str) -> int:
    if not DB_PATH.exists():
        return 0
    try:
        with sqlite3.connect(DB_PATH, timeout=10) as conn:
            if not table_exists(conn, name):
                return 0
            return int(conn.execute(f"SELECT COUNT(*) FROM {name}").fetchone()[0] or 0)
    except Exception:
        return 0


def run_command(label: str, command: List[str]) -> None:
    st.info(f"Running: {label}")
    try:
        result = subprocess.run(
            command,
            cwd=str(ROOT_DIR),
            text=True,
            capture_output=True,
            timeout=1800,
            shell=False,
        )
        if result.stdout:
            st.code(result.stdout[-6000:])
        if result.stderr:
            st.error(result.stderr[-6000:])
        if result.returncode == 0:
            st.success(f"{label} completed.")
            st.cache_data.clear()
        else:
            st.warning(f"{label} finished with return code {result.returncode}.")
    except Exception as exc:
        st.error(f"Failed to run {label}: {exc}")


def engine_cmd(script: str) -> List[str]:
    return [sys.executable, str(ENGINES_DIR / script)]


# -----------------------------------------------------------------------------
# Sidebar controls
# -----------------------------------------------------------------------------

st.title("🐎 Betfair Research Command Centre v13.6.1")
st.caption("One dashboard for scanner status, paper trading, behaviour intelligence, adaptive survival research and stability validation. Fewer tabs in Windows, fewer ways for reality to hide.")

with st.sidebar:
    st.header("Platform status")
    st.write(f"Root: `{ROOT_DIR}`")
    st.write(f"DB: {'✅' if DB_PATH.exists() else '❌'} `{DB_PATH.name}`")
    if DB_PATH.exists():
        st.write(f"DB size: `{DB_PATH.stat().st_size / (1024*1024):.1f} MB`")

    trades_count = db_count("paper_trades")
    candidates_count = db_count("candidates")
    snapshots_count = db_count("price_snapshots")
    st.metric("Snapshots", snapshots_count)
    st.metric("Candidates", candidates_count)
    st.metric("Paper trades", trades_count)

    st.divider()
    st.header("Actions")
    if st.button("🔄 Refresh dashboard data", width="stretch"):
        st.cache_data.clear()
        st.rerun()

    if st.button("▶ Run full research cycle", width="stretch"):
        bat = ROOT_DIR / "run_full_research_cycle.bat"
        if bat.exists():
            run_command("Full research cycle", ["cmd", "/c", str(bat)])
        else:
            run_command("Full research cycle", engine_cmd("research_orchestrator.py"))

    if st.button("🧠 Run behaviour diagnostics", width="stretch"):
        run_command("Behaviour candidate diagnostics", engine_cmd("behaviour_candidate_diagnostics_engine.py"))

    if st.button("🛡 Run adaptive survival simulation", width="stretch"):
        run_command("Adaptive survival simulation", engine_cmd("adaptive_survival_management_engine.py"))

    if st.button("📊 Run stability validation", width="stretch"):
        run_command("Behaviour stability validation", engine_cmd("behaviour_stability_validation_engine.py"))

    if st.button("🧾 Build daily confidence report", width="stretch"):
        run_command("Research confidence daily report", engine_cmd("research_confidence_engine.py"))

    if st.button("🧭 Run v13.6 session integrity", width="stretch"):
        run_command("Session integrity audit v13.6", engine_cmd("session_integrity_audit_v13_6.py"))

    if st.button("🧠 Run v13.6 behavioural response review", width="stretch"):
        run_command("Behavioural response review v13.6", engine_cmd("behavioural_response_review_v13_6.py"))

    if st.button("🚦 Run v13.6.1 status check", width="stretch"):
        run_command("Unified research status v13.6.1", engine_cmd("research_status_engine.py"))

    st.caption("Buttons run research scripts only. Scanner/live logic remains untouched, because apparently we like not destroying working systems.")

# -----------------------------------------------------------------------------
# Data loading
# -----------------------------------------------------------------------------

trades = db_table("paper_trades", 10000)
candidates = db_table("candidates", 5000)
scan_runs = db_table("scan_runs", 500)
snapshots = db_table("price_snapshots", 20000)

scorecard = load_csv("v12_latest_research_scorecard.csv")
research_summary = load_json("v12_latest_research_summary.json")
behaviour_summary = load_csv("composite_behaviour_summary.csv")
false_pos = load_csv("composite_false_positive_signatures.csv")
early_summary = load_csv("early_behaviour_monitor_summary.csv")
early_rules = load_csv("early_behaviour_rule_diagnostics.csv")
survival_summary = load_csv("adaptive_survival_management_summary.csv")
survival_rules = load_csv("adaptive_survival_management_rules.csv")
stability_summary = load_csv("behaviour_stability_summary.csv")
stability_rules = load_csv("behaviour_stability_rule_validation.csv")
replay_summary = load_csv("trade_replay_summary.csv")
replay_detail = load_csv("trade_replay_detail.csv")
regional_behaviour = load_csv("regional_behaviour_summary.csv")
regional_false_pos = load_csv("regional_false_positive_summary.csv")
regional_market = load_csv("regional_market_summary.csv")
risk_gate_summary = load_csv("candidate_risk_gate_simulation_summary.csv")
candidate_diag_summary = load_csv("behaviour_candidate_diagnostics_summary.csv")
risk_factors = load_csv("behaviour_candidate_risk_factors.csv")
confidence_summary = load_csv("research_confidence_summary.csv")
sample_targets = load_csv("research_sample_targets.csv")
daily_report = load_json("daily_research_report.json")
session_integrity_summary = load_csv("session_integrity_summary_v13_6.csv")
session_trade_distribution = load_csv("session_trade_distribution_v13_6.csv")
behavioural_response_review = load_csv("behavioural_response_review_v13_6.csv")
behavioural_response_by_session = load_csv("behavioural_response_by_session_v13_6.csv")
research_status_summary = load_csv("research_status_summary.csv")
research_status_alerts = load_csv("research_status_alerts.csv")

# -----------------------------------------------------------------------------
# Headline metrics
# -----------------------------------------------------------------------------

closed = pd.DataFrame()
open_trades = pd.DataFrame()
if not trades.empty and "actual_result" in trades.columns:
    open_trades = trades[trades["actual_result"].astype(str).str.upper() == "OPEN"].copy()
    closed = trades[trades["actual_result"].astype(str).str.upper() != "OPEN"].copy()

pnl = safe_float(closed.get("actual_net_profit", pd.Series(dtype=float)).fillna(0).sum()) if not closed.empty and "actual_net_profit" in closed.columns else 0.0
wins = int((closed["actual_result"].astype(str).str.upper() == "TARGET_HIT").sum()) if not closed.empty and "actual_result" in closed.columns else 0
losses = int((closed["actual_result"].astype(str).str.upper() == "STOP_HIT").sum()) if not closed.empty and "actual_result" in closed.columns else 0
strike = (wins / len(closed) * 100) if len(closed) else 0.0

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Paper balance", money(100 + pnl), delta=money(pnl))
m2.metric("Closed trades", len(closed))
m3.metric("Open trades", len(open_trades))
m4.metric("Strike rate", pct(strike))
m5.metric("Candidates", len(candidates))

# -----------------------------------------------------------------------------
# Tabs
# -----------------------------------------------------------------------------

tabs = st.tabs([
    "Live monitor",
    "Behaviour intelligence",
    "Early behaviour",
    "Adaptive survival",
    "Stability validation",
    "Research confidence",
    "Trade replay",
    "Regional intelligence",
    "v13.6 Control",
    "Research health",
])

# -----------------------------------------------------------------------------
# Live monitor
# -----------------------------------------------------------------------------

with tabs[0]:
    st.subheader("Live scanner and paper-trading monitor")
    c1, c2, c3, c4 = st.columns(4)
    latest_scan = scan_runs.iloc[0] if not scan_runs.empty else None
    c1.metric("Latest scan", latest_scan.get("scan_time_utc", "none") if latest_scan is not None else "none")
    c2.metric("Markets found", int(latest_scan.get("markets_found", 0)) if latest_scan is not None else 0)
    c3.metric("Runners seen", int(latest_scan.get("runners_seen", 0)) if latest_scan is not None else 0)
    c4.metric("Trades opened", int(latest_scan.get("paper_trades_opened", 0)) if latest_scan is not None else 0)

    if latest_scan is not None and "rejection_json" in scan_runs.columns:
        st.write("Latest rejection breakdown")
        try:
            rej = json.loads(str(latest_scan.get("rejection_json", "{}")))
            rej_df = pd.DataFrame(sorted(rej.items(), key=lambda x: x[1], reverse=True), columns=["reason", "count"])
            if not rej_df.empty:
                st.bar_chart(rej_df.set_index("reason"), width="stretch")
                st.dataframe(rej_df, width="stretch", hide_index=True)
        except Exception:
            st.info("No parseable rejection data.")

    st.subheader("Paper trades")
    if trades.empty:
        st.info("No paper trades found yet.")
    else:
        cols = [
            "opened_time_utc", "closed_time_utc", "strategy_name", "edge_score", "actual_result",
            "event_name", "market_name", "runner_name", "entry_price", "target_exit_price",
            "stop_loss_price", "exit_price", "actual_net_profit", "notes"
        ]
        present = [c for c in cols if c in trades.columns]
        st.dataframe(trades[present].head(1000), width="stretch", hide_index=True)

    st.subheader("Recent candidates")
    if candidates.empty:
        st.info("No live candidate rows found.")
    else:
        cols = ["scan_time_utc", "strategy_name", "status", "edge_score", "event_name", "runner_name", "minutes_to_start", "best_back", "spread_ticks", "momentum_ticks", "fill_score", "notes"]
        present = [c for c in cols if c in candidates.columns]
        st.dataframe(candidates[present].head(500), width="stretch", hide_index=True)

# -----------------------------------------------------------------------------
# Behaviour intelligence
# -----------------------------------------------------------------------------

with tabs[1]:
    st.subheader("Composite behaviour intelligence")
    if behaviour_summary.empty:
        st.warning("No composite_behaviour_summary.csv found. Run composite behaviour engine or full research cycle.")
    else:
        st.dataframe(behaviour_summary, width="stretch", hide_index=True)
        if {"composite_behaviour_type", "avg_actual_pnl"}.issubset(behaviour_summary.columns):
            chart = behaviour_summary.set_index("composite_behaviour_type")["avg_actual_pnl"]
            st.bar_chart(chart, width="stretch")

    st.subheader("False-positive signatures")
    if false_pos.empty:
        st.info("No false-positive signature file found.")
    else:
        st.dataframe(false_pos, width="stretch", hide_index=True)

    st.subheader("Candidate diagnostic profiles")
    if candidate_diag_summary.empty:
        st.info("No behaviour candidate diagnostics summary found.")
    else:
        st.dataframe(candidate_diag_summary, width="stretch", hide_index=True)

    st.subheader("Candidate risk factors")
    if risk_factors.empty:
        st.info("No behaviour candidate risk factor file found.")
    else:
        st.dataframe(risk_factors, width="stretch", hide_index=True)

# -----------------------------------------------------------------------------
# Early behaviour
# -----------------------------------------------------------------------------

with tabs[2]:
    st.subheader("Early post-entry behaviour monitor")
    if early_summary.empty:
        st.warning("No early behaviour summary found. Run v12.7 early behaviour monitoring.")
    else:
        st.dataframe(early_summary, width="stretch", hide_index=True)
        if {"early_monitor_profile", "avg_actual_pnl"}.issubset(early_summary.columns):
            st.bar_chart(early_summary.set_index("early_monitor_profile")["avg_actual_pnl"], width="stretch")

    st.subheader("Early behaviour rule diagnostics")
    if early_rules.empty:
        st.info("No early behaviour rule diagnostics found.")
    else:
        st.dataframe(early_rules, width="stretch", hide_index=True)

# -----------------------------------------------------------------------------
# Adaptive survival
# -----------------------------------------------------------------------------

with tabs[3]:
    st.subheader("Adaptive survival management simulation")
    if survival_summary.empty:
        st.warning("No adaptive survival summary found. Run v12.8 adaptive survival simulation.")
    else:
        st.dataframe(survival_summary, width="stretch", hide_index=True)
        if {"scenario", "pnl_change_vs_baseline"}.issubset(survival_summary.columns):
            st.bar_chart(survival_summary.set_index("scenario")["pnl_change_vs_baseline"], width="stretch")

    st.subheader("Survival rules")
    if survival_rules.empty:
        st.info("No adaptive survival rules found.")
    else:
        st.dataframe(survival_rules, width="stretch", hide_index=True)

    st.subheader("Risk gate simulation")
    if risk_gate_summary.empty:
        st.info("No candidate risk gate simulation summary found.")
    else:
        st.dataframe(risk_gate_summary, width="stretch", hide_index=True)

# -----------------------------------------------------------------------------
# Stability validation
# -----------------------------------------------------------------------------

with tabs[4]:
    st.subheader("Behaviour stability validation")
    if stability_summary.empty:
        st.warning("No stability summary found. Run v12.9 stability validation.")
    else:
        st.dataframe(stability_summary, width="stretch", hide_index=True)
        if {"dimension", "mean_avg_pnl"}.issubset(stability_summary.columns):
            st.bar_chart(stability_summary.set_index("dimension")["mean_avg_pnl"], width="stretch")

    st.subheader("Rule validation")
    if stability_rules.empty:
        st.info("No stability rule validation found.")
    else:
        st.dataframe(stability_rules, width="stretch", hide_index=True)

# -----------------------------------------------------------------------------
# Trade replay
# -----------------------------------------------------------------------------

with tabs[5]:
    st.subheader("Research confidence & daily report")
    if confidence_summary.empty:
        st.warning("No research confidence summary found. Run v13.1 confidence report.")
    else:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Confidence rows", len(confidence_summary))
        c2.metric("Promising+", int(confidence_summary["confidence"].astype(str).str.contains("PROMISING|STRONG|STABLE", regex=True).sum()) if "confidence" in confidence_summary.columns else 0)
        c3.metric("Too small", int((confidence_summary["confidence"].astype(str) == "TOO_SMALL").sum()) if "confidence" in confidence_summary.columns else 0)
        c4.metric("Emerging", int((confidence_summary["confidence"].astype(str) == "EMERGING").sum()) if "confidence" in confidence_summary.columns else 0)
        st.dataframe(confidence_summary, width="stretch", hide_index=True)
        if {"confidence", "sample_size"}.issubset(confidence_summary.columns):
            st.bar_chart(confidence_summary.groupby("confidence")["sample_size"].sum(), width="stretch")

    st.subheader("Sample-size targets")
    if sample_targets.empty:
        st.info("No sample target file found.")
    else:
        st.dataframe(sample_targets, width="stretch", hide_index=True)

    st.subheader("Daily report")
    if not daily_report:
        st.info("No daily_research_report.json found yet.")
    else:
        stats = daily_report.get("db_stats", {})
        d1, d2, d3, d4 = st.columns(4)
        d1.metric("Closed trades", stats.get("closed_trades", 0))
        d2.metric("Open trades", stats.get("open_trades", 0))
        d3.metric("Paper P/L", money(stats.get("paper_pnl", 0)))
        d4.metric("DB size", f"{safe_float(stats.get('db_size_mb')):.1f} MB")
        st.json(daily_report)

# -----------------------------------------------------------------------------
# Trade replay
# -----------------------------------------------------------------------------

with tabs[6]:
    st.subheader("Trade replay explorer")
    if replay_summary.empty:
        st.warning("No trade replay summary found. Run trade replay intelligence.")
    else:
        st.dataframe(replay_summary, width="stretch", hide_index=True)

    if replay_detail.empty:
        st.info("No trade replay detail found.")
    else:
        filters = []
        for col in ["path_type", "runner_name", "market_name", "event_name"]:
            if col in replay_detail.columns:
                filters.append(col)

        view = replay_detail.copy()
        if "path_type" in view.columns:
            types = sorted([str(x) for x in view["path_type"].dropna().unique().tolist()])
            selected_types = st.multiselect("Path type filter", types, default=types[: min(5, len(types))])
            if selected_types:
                view = view[view["path_type"].astype(str).isin(selected_types)]

        st.dataframe(view.head(2000), width="stretch", hide_index=True)

        # Best-effort chart for one trade if columns exist.
        id_col = "paper_trade_id" if "paper_trade_id" in view.columns else "trade_id" if "trade_id" in view.columns else None
        if id_col and "best_back" in view.columns:
            ids = view[id_col].dropna().unique().tolist()
            if ids:
                selected_id = st.selectbox("Select trade to chart", ids)
                one = view[view[id_col] == selected_id].copy()
                time_col = "scan_time_utc" if "scan_time_utc" in one.columns else "time_utc" if "time_utc" in one.columns else None
                if time_col:
                    one[time_col] = pd.to_datetime(one[time_col], errors="coerce")
                    one = one.dropna(subset=[time_col]).sort_values(time_col)
                    if not one.empty:
                        cols = [c for c in ["best_back", "best_lay", "spread_ticks"] if c in one.columns]
                        if cols:
                            st.line_chart(one.set_index(time_col)[cols], width="stretch")

# -----------------------------------------------------------------------------
# Regional intelligence
# -----------------------------------------------------------------------------

with tabs[7]:
    st.subheader("Regional market intelligence")
    if regional_market.empty:
        st.info("No regional market summary found.")
    else:
        st.dataframe(regional_market, width="stretch", hide_index=True)

    st.subheader("Regional behaviour summary")
    if regional_behaviour.empty:
        st.info("No regional behaviour summary found.")
    else:
        st.dataframe(regional_behaviour, width="stretch", hide_index=True)

    st.subheader("Regional false-positive summary")
    if regional_false_pos.empty:
        st.info("No regional false-positive summary found.")
    else:
        st.dataframe(regional_false_pos, width="stretch", hide_index=True)

# -----------------------------------------------------------------------------
# Research health
# -----------------------------------------------------------------------------

with tabs[9]:
    st.subheader("Research health and file freshness")

    st.write("Latest orchestrator summary")
    if research_summary:
        status_counts = research_summary.get("status_counts", {})
        h1, h2, h3 = st.columns(3)
        h1.metric("OK steps", status_counts.get("ok", 0))
        h2.metric("Errors", status_counts.get("error", 0))
        h3.metric("Missing", status_counts.get("missing_script", 0))
        st.json(research_summary)
    else:
        st.info("No v12_latest_research_summary.json found.")

    st.subheader("Scorecard")
    if scorecard.empty:
        st.info("No v12 latest scorecard found.")
    else:
        st.dataframe(scorecard, width="stretch", hide_index=True)

    st.subheader("Important output files")
    important_files = [
        "v12_latest_research_summary.json",
        "v12_latest_research_scorecard.csv",
        "composite_behaviour_summary.csv",
        "early_behaviour_monitor_summary.csv",
        "adaptive_survival_management_summary.csv",
        "behaviour_stability_summary.csv",
        "trade_replay_summary.csv",
        "regional_behaviour_summary.csv",
        "behaviour_candidate_diagnostics_summary.csv",
        "candidate_risk_gate_simulation_summary.csv",
        "research_confidence_summary.csv",
        "research_sample_targets.csv",
        "daily_research_report.json",
        "session_integrity_summary_v13_6.csv",
        "session_trade_distribution_v13_6.csv",
        "behavioural_response_review_v13_6.csv",
        "behavioural_response_by_session_v13_6.csv",
        "research_status_summary.csv",
        "research_status_alerts.csv",
    ]
    rows = []
    for name in important_files:
        p = first_existing(name)
        rows.append({
            "file": name,
            "exists": bool(p),
            "location": str(p.relative_to(ROOT_DIR)) if p else "missing",
            "size_kb": round(p.stat().st_size / 1024, 1) if p else 0,
            "age": file_age_text(p) if p else "missing",
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
