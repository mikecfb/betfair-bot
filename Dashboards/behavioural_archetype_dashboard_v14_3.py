from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "Engines" / "behavioural_replay_archetype_engine_v14_3.py"
DETAIL = ROOT / "behavioural_archetype_replay_detail_v14_3.csv"
SUMMARY = ROOT / "behavioural_archetype_replay_summary_v14_3.csv"
TIME_WINDOW = ROOT / "behavioural_archetype_time_window_summary_v14_3.csv"
REGIME = ROOT / "behavioural_market_regime_summary_v14_3.csv"
RECS = ROOT / "behavioural_archetype_recommendations_v14_3.json"
DB = ROOT / "betfair_trading_lab.db"

st.set_page_config(page_title="Betfair v14.3 Behavioural Archetypes", layout="wide")


def age_label(path: Path) -> str:
    if not path.exists():
        return "missing"
    import datetime as dt
    age = dt.datetime.now().timestamp() - path.stat().st_mtime
    if age < 120:
        return f"{int(age)}s ago"
    if age < 7200:
        return f"{int(age/60)}m ago"
    return f"{age/3600:.1f}h ago"


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.error(f"Could not read {path.name}: {exc}")
        return pd.DataFrame()


def fmt_rate(x):
    try:
        return f"{float(x)*100:.1f}%"
    except Exception:
        return x


with st.sidebar:
    st.header("Status")
    st.write("Root:", f"`{ROOT}`")
    st.write("DB:", "✅" if DB.exists() else "❌", DB.name)
    st.write("Detail:", age_label(DETAIL))
    st.write("Summary:", age_label(SUMMARY))
    st.write("Regime:", age_label(REGIME))
    limit = st.number_input("Replay latest UK/IE candidates", min_value=50, max_value=10000, value=1000, step=50)
    if st.button("🔁 Rebuild v14.3 replay outputs", use_container_width=True):
        if not ENGINE.exists():
            st.error(f"Engine missing: {ENGINE}")
        else:
            with st.spinner("Running behavioural replay. Tiny robots are comparing odds movement, badly paid as usual..."):
                proc = subprocess.run([sys.executable, str(ENGINE), "--region", "UK_IE", "--limit", str(int(limit))], cwd=str(ROOT), capture_output=True, text=True)
            if proc.returncode == 0:
                st.success("Replay outputs rebuilt.")
                st.code(proc.stdout)
            else:
                st.error("Replay engine failed.")
                st.code(proc.stderr or proc.stdout)
    st.info("Research only. No live execution. No auto-betting. Try to contain your disappointment.")

st.title("🧠 Betfair Research Platform v14.3 Behavioural Archetype Replay")
st.caption("UK/IE post-signal replay: what happened after the scanner thought something was interesting. Finally, accountability for signals, a concept humans avoided for centuries.")

summary = read_csv(SUMMARY)
detail = read_csv(DETAIL)
time_window = read_csv(TIME_WINDOW)
regime = read_csv(REGIME)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Replay rows", len(detail))
c2.metric("Archetypes", summary["behavioural_archetype"].nunique() if not summary.empty and "behavioural_archetype" in summary else 0)
c3.metric("Best tradable move rate", fmt_rate(summary["tradable_move_rate"].max()) if not summary.empty and "tradable_move_rate" in summary else "n/a")
c4.metric("Best target rate", fmt_rate(summary["reached_target_rate"].max()) if not summary.empty and "reached_target_rate" in summary else "n/a")
c5.metric("Execution", "OFF")

if not RECS.exists():
    st.warning("No v14.3 outputs yet. Click the rebuild button in the sidebar.")
else:
    try:
        recs = json.loads(RECS.read_text(encoding="utf-8"))
        st.info(f"Generated: {recs.get('generated_utc')} | Mode: {recs.get('mode')} | Rows: {recs.get('rows_analysed')}")
    except Exception:
        pass

tabs = st.tabs(["Archetype summary", "Time windows", "Market regimes", "Replay detail", "Recommendations", "Diagnostics"])

with tabs[0]:
    st.subheader("Behavioural archetype summary")
    if summary.empty:
        st.warning("No summary rows yet.")
    else:
        view = summary.copy()
        for col in ["reached_target_rate", "hit_stop_rate", "tradable_move_rate", "danger_move_rate"]:
            if col in view.columns:
                view[col] = pd.to_numeric(view[col], errors="coerce")
        st.dataframe(view, use_container_width=True, hide_index=True)
        if "tradable_move_rate" in summary.columns:
            chart = summary.set_index("behavioural_archetype")[["tradable_move_rate", "danger_move_rate"]]
            st.bar_chart(chart)

with tabs[1]:
    st.subheader("Time-window intelligence")
    if time_window.empty:
        st.warning("No time-window rows yet.")
    else:
        st.dataframe(time_window, use_container_width=True, hide_index=True)

with tabs[2]:
    st.subheader("Market regime intelligence")
    if regime.empty:
        st.warning("No market-regime rows yet.")
    else:
        st.dataframe(regime, use_container_width=True, hide_index=True)

with tabs[3]:
    st.subheader("Replay detail")
    if detail.empty:
        st.warning("No replay detail rows yet.")
    else:
        left, right = st.columns(2)
        archetypes = ["All"] + sorted([str(x) for x in detail.get("behavioural_archetype", pd.Series(dtype=str)).dropna().unique()])
        windows = ["All"] + sorted([str(x) for x in detail.get("time_window", pd.Series(dtype=str)).dropna().unique()])
        a = left.selectbox("Archetype", archetypes)
        w = right.selectbox("Time window", windows)
        view = detail.copy()
        if a != "All" and "behavioural_archetype" in view:
            view = view[view["behavioural_archetype"].astype(str) == a]
        if w != "All" and "time_window" in view:
            view = view[view["time_window"].astype(str) == w]
        preferred = [c for c in ["scan_time_utc", "event_name", "runner_name", "market_region", "time_window", "behavioural_archetype", "market_regime", "best_back", "projected_exit_price", "stop_loss_price", "mfe_ticks", "mae_ticks", "reached_target", "hit_stop", "persistence_score", "closing_vs_entry_ticks"] if c in view.columns]
        st.dataframe(view[preferred].head(1000), use_container_width=True, hide_index=True)

with tabs[4]:
    st.subheader("Research recommendations")
    if not RECS.exists():
        st.warning("No recommendations JSON yet.")
    else:
        try:
            recs = json.loads(RECS.read_text(encoding="utf-8"))
            st.json(recs)
        except Exception as exc:
            st.error(exc)

with tabs[5]:
    st.subheader("Diagnostics")
    st.write("Files expected:")
    for p in [DETAIL, SUMMARY, TIME_WINDOW, REGIME, RECS]:
        st.write(("✅" if p.exists() else "❌"), p.name, age_label(p))
    st.write("Dedicated Streamlit port recommendation: `8530`")
