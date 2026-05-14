from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "Engines" / "adaptive_live_paper_trader_v14_6.py"

FILES = {
    "summary": "adaptive_live_paper_strategy_summary_v14_6.csv",
    "trades": "adaptive_live_paper_trades_v14_6.csv",
    "archetypes": "adaptive_live_paper_expectancy_by_archetype_v14_6.csv",
    "regimes": "adaptive_live_paper_expectancy_by_regime_v14_6.csv",
    "exits": "adaptive_live_paper_exit_diagnostics_v14_6.csv",
    "recommendations": "adaptive_live_paper_recommendations_v14_6.json",
}

st.set_page_config(page_title="Betfair v14.6 Adaptive Paper Trading", layout="wide")


def p(name: str) -> Path:
    return ROOT / FILES[name]


def load_csv(name: str) -> pd.DataFrame:
    path = p(name)
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def age_label(path: Path) -> str:
    if not path.exists():
        return "missing"
    from datetime import datetime, timezone
    seconds = (datetime.now(timezone.utc).timestamp() - path.stat().st_mtime)
    if seconds < 60:
        return f"{int(seconds)}s ago"
    if seconds < 3600:
        return f"{int(seconds//60)}m ago"
    return f"{int(seconds//3600)}h ago"


def rebuild() -> tuple[bool, str]:
    if not ENGINE.exists():
        return False, f"Missing engine: {ENGINE}"
    try:
        res = subprocess.run([sys.executable, str(ENGINE)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        if res.returncode != 0:
            return False, res.stderr or res.stdout
        return True, res.stdout
    except Exception as e:
        return False, str(e)


with st.sidebar:
    st.subheader("Status")
    st.write("Root:", f"`{ROOT}`")
    for label, filename in FILES.items():
        path = ROOT / filename
        st.write(f"{label}: {'✅' if path.exists() else '❌'} {age_label(path)}")
    if st.button("🔁 Rebuild v14.6 adaptive paper outputs", use_container_width=True):
        ok, msg = rebuild()
        if ok:
            st.success("Rebuilt outputs")
        else:
            st.error(msg)
    st.info("Paper-only. No live exchange execution. AUS paper trading remains OFF.")

st.title("🧠 Betfair Research Platform v14.6 Adaptive Live Paper Trading")
st.caption("Turns behavioural confidence intelligence into simulated paper execution. Because insight that never meets P/L is just expensive decoration.")

summary = load_csv("summary")
trades = load_csv("trades")
archetypes = load_csv("archetypes")
regimes = load_csv("regimes")
exits = load_csv("exits")

if summary.empty:
    st.warning("No v14.6 summary found. Click rebuild in the sidebar.")
    st.stop()

row = summary.iloc[0]
cols = st.columns(6)
cols[0].metric("Paper trades", int(row.get("paper_trades", 0)))
cols[1].metric("Total P/L", f"£{float(row.get('total_pnl', 0)):.2f}")
cols[2].metric("ROI", f"{float(row.get('roi_on_staked', 0))*100:.2f}%")
cols[3].metric("Strike rate", f"{float(row.get('strike_rate', 0))*100:.1f}%")
cols[4].metric("Max DD", f"£{float(row.get('max_drawdown', 0)):.2f}")
cols[5].metric("Execution", "OFF")

st.info(f"Generated: {row.get('generated_utc', '')} | Research-only adaptive paper simulation")

tabs = st.tabs(["Strategy summary", "Paper trades", "Archetype expectancy", "Regime expectancy", "Exit diagnostics", "Recommendations"])

with tabs[0]:
    st.subheader("Adaptive paper strategy summary")
    st.dataframe(summary, use_container_width=True, hide_index=True)

with tabs[1]:
    st.subheader("Adaptive paper trade journal")
    view = trades.copy()
    if not view.empty:
        for col in ["paper_pnl", "behavioural_confidence_score", "persistence_score", "reversal_risk_score", "minutes_to_start"]:
            if col in view.columns:
                view[col] = pd.to_numeric(view[col], errors="coerce")
        sort_col = st.selectbox("Sort by", [c for c in ["paper_pnl", "behavioural_confidence_score", "persistence_score", "reversal_risk_score", "minutes_to_start"] if c in view.columns], index=0)
        ascending = st.checkbox("Ascending", value=False)
        view = view.sort_values(sort_col, ascending=ascending)
        st.dataframe(view, use_container_width=True, hide_index=True)
    else:
        st.warning("No paper trades generated under the active rule.")

with tabs[2]:
    st.subheader("Expectancy by behavioural archetype")
    st.dataframe(archetypes, use_container_width=True, hide_index=True)

with tabs[3]:
    st.subheader("Expectancy by market regime")
    st.dataframe(regimes, use_container_width=True, hide_index=True)

with tabs[4]:
    st.subheader("Exit and management diagnostics")
    st.dataframe(exits, use_container_width=True, hide_index=True)

with tabs[5]:
    path = p("recommendations")
    if path.exists():
        data = json.loads(path.read_text(encoding="utf-8"))
        for rec in data.get("recommendations", []):
            st.write("-", rec)
        with st.expander("Raw recommendations JSON"):
            st.json(data)
    else:
        st.warning("Recommendations file missing.")
