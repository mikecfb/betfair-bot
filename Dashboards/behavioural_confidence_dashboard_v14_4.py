from pathlib import Path
import json
import subprocess
import sys

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "Engines" / "behavioural_confidence_engine_v14_4.py"
DETAIL = ROOT / "behavioural_confidence_detail_v14_4.csv"
SUMMARY = ROOT / "behavioural_confidence_summary_v14_4.csv"
TIME = ROOT / "behavioural_confidence_time_window_v14_4.csv"
REGIME = ROOT / "behavioural_confidence_regime_v14_4.csv"
RECS = ROOT / "behavioural_confidence_recommendations_v14_4.json"

st.set_page_config(page_title="Betfair v14.4 Behavioural Confidence", layout="wide")


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as exc:
        st.error(f"Could not read {path.name}: {exc}")
        return pd.DataFrame()


def age_text(path: Path) -> str:
    if not path.exists():
        return "missing"
    try:
        import datetime as dt
        sec = dt.datetime.now().timestamp() - path.stat().st_mtime
        if sec < 90:
            return f"{int(sec)}s ago"
        if sec < 3600:
            return f"{int(sec//60)}m ago"
        return f"{sec/3600:.1f}h ago"
    except Exception:
        return "unknown"


def run_engine() -> None:
    try:
        result = subprocess.run([sys.executable, str(ENGINE)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        if result.returncode == 0:
            st.success("v14.4 confidence outputs rebuilt.")
            if result.stdout:
                st.code(result.stdout)
        else:
            st.error("v14.4 engine failed.")
            st.code(result.stderr or result.stdout)
    except Exception as exc:
        st.error(f"Could not run engine: {exc}")


with st.sidebar:
    st.header("Status")
    st.write("Root:", f"`{ROOT}`")
    for label, path in [
        ("Detail", DETAIL),
        ("Summary", SUMMARY),
        ("Time windows", TIME),
        ("Regimes", REGIME),
        ("Recommendations", RECS),
    ]:
        st.write(f"{label}:", "✅" if path.exists() else "❌", age_text(path))
    if st.button("🔄 Rebuild v14.4 confidence outputs", use_container_width=True):
        run_engine()
    st.info("Research-only ranking. No live betting. No paper trades created.")

st.title("🧠 Betfair Research Platform v14.4 Behavioural Confidence Engine")
st.caption("Ranks behavioural replay evidence by archetype, time window, regime, persistence, liquidity and reversal risk. Because raw signals are how humans trick themselves with spreadsheets.")

summary = read_csv(SUMMARY)
detail = read_csv(DETAIL)
time_df = read_csv(TIME)
regime = read_csv(REGIME)

c1, c2, c3, c4, c5 = st.columns(5)
c1.metric("Replay rows", len(detail))
if not detail.empty and "behavioural_confidence_score" in detail.columns:
    c2.metric("Avg confidence", f"{pd.to_numeric(detail['behavioural_confidence_score'], errors='coerce').mean():.1f}")
    c3.metric("A/B rows", int(detail[detail.get('confidence_band','').isin(['A_RESEARCH_PRIORITY','B_PROMISING'])].shape[0]))
    c4.metric("Avoid rows", int(detail[detail.get('confidence_band','').isin(['D_WEAK_OR_NOISY','E_AVOID_FOR_NOW'])].shape[0]))
else:
    c2.metric("Avg confidence", "-")
    c3.metric("A/B rows", "-")
    c4.metric("Avoid rows", "-")
c5.metric("Execution", "OFF")

if RECS.exists():
    try:
        recs = json.loads(RECS.read_text(encoding="utf-8"))
        st.info(f"Last generated: {recs.get('generated_utc','unknown')} | Mode: {recs.get('mode','unknown')}")
    except Exception:
        pass

tabs = st.tabs(["Confidence summary", "Detail explorer", "Time windows", "Market regimes", "Recommendations"])

with tabs[0]:
    st.subheader("Archetype confidence summary")
    if summary.empty:
        st.warning("No v14.4 summary yet. Click rebuild in the sidebar after v14.3 replay has produced files.")
    else:
        st.dataframe(summary, use_container_width=True, hide_index=True)

with tabs[1]:
    st.subheader("Confidence-ranked replay detail")
    if detail.empty:
        st.warning("No detail rows found.")
    else:
        view = detail.copy()
        if "confidence_band" in view.columns:
            bands = sorted([str(x) for x in view["confidence_band"].dropna().unique()])
            chosen_bands = st.multiselect("Confidence bands", bands, default=bands)
            if chosen_bands:
                view = view[view["confidence_band"].astype(str).isin(chosen_bands)]
        if "behavioural_archetype" in view.columns:
            archetypes = sorted([str(x) for x in view["behavioural_archetype"].dropna().unique()])
            chosen_arch = st.multiselect("Archetypes", archetypes, default=archetypes)
            if chosen_arch:
                view = view[view["behavioural_archetype"].astype(str).isin(chosen_arch)]
        sort_col = "behavioural_confidence_score" if "behavioural_confidence_score" in view.columns else view.columns[0]
        if sort_col in view.columns:
            view[sort_col] = pd.to_numeric(view[sort_col], errors="coerce")
            view = view.sort_values(sort_col, ascending=False)
        st.dataframe(view.head(500), use_container_width=True, hide_index=True)

with tabs[2]:
    st.subheader("Time-window confidence")
    if time_df.empty:
        st.warning("No time-window confidence summary found.")
    else:
        st.dataframe(time_df, use_container_width=True, hide_index=True)

with tabs[3]:
    st.subheader("Market-regime confidence")
    if regime.empty:
        st.warning("No regime confidence summary found.")
    else:
        st.dataframe(regime, use_container_width=True, hide_index=True)

with tabs[4]:
    st.subheader("Research recommendations")
    if not RECS.exists():
        st.warning("No recommendations JSON found.")
    else:
        try:
            st.json(json.loads(RECS.read_text(encoding="utf-8")))
        except Exception as exc:
            st.error(f"Could not read recommendations: {exc}")
