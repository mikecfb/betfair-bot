from __future__ import annotations

import json
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import pandas as pd
import streamlit as st

APP_VERSION = "v14.2 Regional Collection Mode"
THIS_FILE = Path(__file__).resolve()
ROOT = THIS_FILE.parent.parent if THIS_FILE.parent.name.lower() == "dashboards" else THIS_FILE.parent
ENGINES = ROOT / "Engines"
EXPORTS = ROOT / "Exports"
DB = ROOT / "betfair_trading_lab.db"

st.set_page_config(page_title="Betfair v14.2 Regional Collection", page_icon="🌏", layout="wide")


def first_existing(name: str) -> Optional[Path]:
    for p in (ROOT / name, EXPORTS / name):
        if p.exists():
            return p
    return None


@st.cache_data(ttl=10)
def read_csv(path_str: str) -> pd.DataFrame:
    p = Path(path_str)
    if not p.exists() or p.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(p)
    except Exception:
        return pd.DataFrame()


def load_csv(name: str) -> pd.DataFrame:
    p = first_existing(name)
    return read_csv(str(p)) if p else pd.DataFrame()


def load_json(name: str) -> Dict[str, Any]:
    p = first_existing(name)
    if not p:
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


@st.cache_data(ttl=10)
def db_query(sql: str, params: tuple = ()) -> pd.DataFrame:
    if not DB.exists():
        return pd.DataFrame()
    try:
        with sqlite3.connect(DB, timeout=20) as conn:
            conn.execute("PRAGMA busy_timeout=20000")
            return pd.read_sql_query(sql, conn, params=params)
    except Exception:
        return pd.DataFrame()


def run_engine() -> None:
    script = ENGINES / "regional_collection_mode_v14_2.py"
    if not script.exists():
        st.error("Engine missing: Engines\\regional_collection_mode_v14_2.py")
        return
    result = subprocess.run([sys.executable, str(script)], cwd=str(ROOT), capture_output=True, text=True, timeout=600)
    if result.stdout:
        st.code(result.stdout[-4000:])
    if result.stderr:
        st.error(result.stderr[-4000:])
    if result.returncode == 0:
        st.success("Regional collection outputs rebuilt.")
        st.cache_data.clear()
    else:
        st.warning(f"Engine returned code {result.returncode}")


def safe_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(0)


def age_text(path: Optional[Path]) -> str:
    if not path or not path.exists():
        return "missing"
    modified = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc)
    mins = int((datetime.now(timezone.utc) - modified).total_seconds() // 60)
    return f"{mins}m ago" if mins < 60 else f"{mins // 60}h {mins % 60}m ago"


st.title("🌏 Betfair Research Platform v14.2 Regional Collection Mode")
st.caption("AUS near-miss research collection. No AUS paper trading. No live execution. A dashboard for the bit where the market says 'nearly' and we pretend that is data science, because it is.")

status = load_json("regional_collection_status_v14_2.json")
candidates = load_csv("regional_research_candidates.csv")
rejections = load_csv("regional_rejection_summary.csv")
quality = load_csv("regional_market_quality_summary.csv")

with st.sidebar:
    st.header("Status")
    st.write(f"Root: `{ROOT}`")
    st.write(f"DB: {'✅' if DB.exists() else '❌'} `{DB.name}`")
    st.write(f"Candidates CSV: `{age_text(first_existing('regional_research_candidates.csv'))}`")
    st.write(f"Rejections CSV: `{age_text(first_existing('regional_rejection_summary.csv'))}`")
    st.write(f"Quality CSV: `{age_text(first_existing('regional_market_quality_summary.csv'))}`")
    st.divider()
    if st.button("🔄 Refresh", width="stretch"):
        st.cache_data.clear()
        st.rerun()
    if st.button("🧪 Rebuild regional collection outputs", width="stretch"):
        run_engine()
    st.divider()
    st.warning("AUS paper trading must remain disabled until expectancy is proven.")

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Research rows", len(candidates))
if not candidates.empty and "market_region" in candidates:
    c2.metric("AUS rows", int((candidates["market_region"].astype(str) == "AUS").sum()))
else:
    c2.metric("AUS rows", 0)
if not candidates.empty and "relaxed_pass" in candidates:
    relaxed = int(safe_num(candidates["relaxed_pass"]).sum())
    c3.metric("Relaxed survivors", relaxed)
else:
    c3.metric("Relaxed survivors", 0)
if not candidates.empty and "strict_pass" in candidates:
    strict = int(safe_num(candidates["strict_pass"]).sum())
    c4.metric("Strict survivors", strict)
else:
    c4.metric("Strict survivors", 0)
c5.metric("AUS paper trading", "OFF")

if status:
    st.info(f"Last generated: {status.get('generated_utc', 'unknown')} | Mode: {status.get('mode', 'unknown')}")
else:
    st.warning("No v14.2 status JSON yet. Run the engine button or wait for the scanner to complete another scan.")

tabs = st.tabs([
    "AUS collection status",
    "Near-miss candidates",
    "Regional rejections",
    "Market quality",
    "Latest scanner runs",
    "Diagnostics",
])

with tabs[0]:
    st.subheader("AUS collection mode")
    if candidates.empty:
        st.warning("No regional research candidates collected yet. The scanner needs fresh price_snapshots first.")
    else:
        view = candidates.copy()
        if "market_region" in view:
            regions = sorted(view["market_region"].fillna("UNKNOWN").astype(str).unique())
            selected = st.multiselect("Region filter", regions, default=[r for r in regions if r == "AUS"] or regions)
            if selected:
                view = view[view["market_region"].astype(str).isin(selected)]
        if "quality_band" in view:
            band_counts = view["quality_band"].fillna("UNKNOWN").value_counts().reset_index()
            band_counts.columns = ["quality_band", "rows"]
            st.dataframe(band_counts, width="stretch", hide_index=True)
            st.bar_chart(band_counts.set_index("quality_band")["rows"], width="stretch")
        if {"market_region", "relaxed_pass", "strict_pass"}.issubset(view.columns):
            survival = view.groupby("market_region", dropna=False).agg(rows=("market_id", "count"), relaxed=("relaxed_pass", "sum"), strict=("strict_pass", "sum")).reset_index()
            survival["relaxed_survival_rate"] = (safe_num(survival["relaxed"]) / safe_num(survival["rows"]) * 100).round(1)
            survival["strict_survival_rate"] = (safe_num(survival["strict"]) / safe_num(survival["rows"]) * 100).round(1)
            st.dataframe(survival, width="stretch", hide_index=True)

with tabs[1]:
    st.subheader("Regional near-miss research candidates")
    if candidates.empty:
        st.info("No candidate file yet.")
    else:
        view = candidates.copy()
        cols = [c for c in ["scan_time_utc", "market_region", "event_name", "runner_name", "best_back", "best_lay", "spread_ticks", "total_matched", "price_direction", "momentum_ticks", "near_miss_score", "quality_band", "primary_rejection", "relaxed_pass", "strict_pass"] if c in view.columns]
        sort_col = "near_miss_score" if "near_miss_score" in view.columns else cols[0]
        if sort_col in view:
            view[sort_col] = pd.to_numeric(view[sort_col], errors="coerce")
            view = view.sort_values(sort_col, ascending=False if sort_col == "near_miss_score" else True)
        st.dataframe(view[cols].head(1000), width="stretch", hide_index=True)
        st.download_button("Download regional_research_candidates.csv", view.to_csv(index=False), "regional_research_candidates.csv", "text/csv")

with tabs[2]:
    st.subheader("Regional rejection analytics")
    if rejections.empty:
        st.info("No rejection summary yet.")
    else:
        st.dataframe(rejections, width="stretch", hide_index=True)
        if {"market_region", "reason", "rejection_count"}.issubset(rejections.columns):
            pivot = rejections.pivot_table(index="reason", columns="market_region", values="rejection_count", aggfunc="sum", fill_value=0)
            st.write("Rejection heatmap table")
            st.dataframe(pivot, width="stretch")
            st.bar_chart(pivot, width="stretch")
        st.download_button("Download regional_rejection_summary.csv", rejections.to_csv(index=False), "regional_rejection_summary.csv", "text/csv")

with tabs[3]:
    st.subheader("Regional market quality summary")
    if quality.empty:
        st.info("No market quality summary yet.")
    else:
        st.dataframe(quality, width="stretch", hide_index=True)
        if {"market_region", "avg_total_matched"}.issubset(quality.columns):
            chart = quality.copy()
            chart["label"] = chart["market_region"].astype(str) + " | " + chart.get("quality_band", "").astype(str)
            chart["avg_total_matched"] = safe_num(chart["avg_total_matched"])
            st.bar_chart(chart.set_index("label")["avg_total_matched"], width="stretch")
        st.download_button("Download regional_market_quality_summary.csv", quality.to_csv(index=False), "regional_market_quality_summary.csv", "text/csv")

with tabs[4]:
    st.subheader("Latest scanner runs")
    scans = db_query("SELECT * FROM scan_runs ORDER BY id DESC LIMIT 200")
    if scans.empty:
        st.info("No scan_runs table data available.")
    else:
        cols = [c for c in ["id", "scan_time_utc", "markets_found", "markets_booked", "regions_found_json", "runners_seen", "snapshots_saved", "candidates_found", "paper_trades_opened", "rejection_json"] if c in scans.columns]
        st.dataframe(scans[cols], width="stretch", hide_index=True)

with tabs[5]:
    st.subheader("Diagnostics")
    st.write("Expected v14.2 files:")
    for name in ["regional_research_candidates.csv", "regional_rejection_summary.csv", "regional_market_quality_summary.csv", "regional_collection_status_v14_2.json"]:
        p = first_existing(name)
        st.write(f"- `{name}`: {'✅' if p else '❌'} {p or ''}")
    st.write("Database tables:")
    tables = db_query("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    st.dataframe(tables, width="stretch", hide_index=True)
