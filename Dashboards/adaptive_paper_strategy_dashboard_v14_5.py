
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
ENGINE = ROOT / "Engines" / "adaptive_paper_strategy_backtest_v14_5.py"

DETAIL = ROOT / "adaptive_paper_strategy_backtest_detail_v14_5.csv"
SUMMARY = ROOT / "adaptive_paper_strategy_backtest_summary_v14_5.csv"
POLICY = ROOT / "adaptive_paper_strategy_policy_v14_5.csv"
RECS = ROOT / "adaptive_paper_strategy_recommendations_v14_5.json"

st.set_page_config(
    page_title="Betfair v14.5 Adaptive Paper Strategy Backtest",
    layout="wide",
)

def age_label(path: Path) -> str:
    if not path.exists():
        return "missing"
    try:
        age = max(0, int(__import__("time").time() - path.stat().st_mtime))
        if age < 60:
            return f"{age}s ago"
        if age < 3600:
            return f"{age//60}m ago"
        return f"{age//3600}h ago"
    except Exception:
        return "unknown"

def load_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception as e:
        st.error(f"Could not read {path.name}: {e}")
        return pd.DataFrame()

def rebuild_outputs():
    try:
        result = subprocess.run(
            [sys.executable, str(ENGINE)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode != 0:
            st.error("Rebuild failed")
            st.code(result.stderr or result.stdout)
        else:
            st.success("v14.5 adaptive backtest rebuilt")
            if result.stdout:
                st.code(result.stdout)
    except Exception as e:
        st.error(f"Rebuild failed: {e}")

with st.sidebar:
    st.subheader("Status")
    st.write(f"Root: `{ROOT}`")
    for label, path in [
        ("Input v14.4 detail", ROOT / "behavioural_confidence_detail_v14_4.csv"),
        ("Backtest detail", DETAIL),
        ("Backtest summary", SUMMARY),
        ("Policy", POLICY),
        ("Recommendations", RECS),
    ]:
        ok = "✅" if path.exists() else "❌"
        st.write(f"{label}: {ok} {age_label(path)}")

    if st.button("🔁 Rebuild v14.5 adaptive backtest outputs", use_container_width=True):
        rebuild_outputs()

    st.info("Research-only. No live betting. No paper trades inserted. AUS paper trading OFF.")

st.title("🧪 Betfair Research Platform v14.5 Adaptive Paper Strategy Backtest")
st.caption(
    "Tests whether v14.4 behavioural confidence could have improved simulated trade selection and management. "
    "This is where insight meets the profit-and-loss meat grinder. Delightful."
)

summary = load_csv(SUMMARY)
detail = load_csv(DETAIL)
policy = load_csv(POLICY)

if summary.empty:
    st.warning("No v14.5 backtest summary found. Click rebuild in the sidebar.")
    st.stop()

c1, c2, c3, c4, c5 = st.columns(5)
best = summary.iloc[0] if not summary.empty else {}
c1.metric("Policies tested", len(summary))
c2.metric("Best policy", str(best.get("strategy_policy", "")))
c3.metric("Best P/L", f"£{float(best.get('total_pnl', 0)):.2f}")
c4.metric("Best ROI", f"{float(best.get('roi_on_staked', 0))*100:.2f}%")
c5.metric("Execution", "OFF")

tabs = st.tabs([
    "Strategy summary",
    "Equity / P&L",
    "Detail explorer",
    "Archetypes",
    "Time windows",
    "Market regimes",
    "Policies",
    "Recommendations",
])

with tabs[0]:
    st.subheader("Adaptive strategy summary")
    st.dataframe(summary, use_container_width=True, hide_index=True)
    st.caption("Compare adaptive policies against LEGACY_STATIC_PROXY. If adaptive cannot beat dumb baseline, it has no business touching the paper trader. Machines need manners.")

with tabs[1]:
    st.subheader("Simulated P/L by strategy")
    chart_df = summary[["strategy_policy", "total_pnl", "roi_on_staked", "simulated_trades", "max_drawdown"]].copy()
    st.bar_chart(chart_df.set_index("strategy_policy")["total_pnl"])
    st.dataframe(chart_df, use_container_width=True, hide_index=True)

with tabs[2]:
    st.subheader("Backtest detail explorer")
    if detail.empty:
        st.warning("No detail output found.")
    else:
        policies = sorted(detail["strategy_policy"].dropna().unique().tolist())
        bands = sorted(detail["confidence_band"].dropna().unique().tolist()) if "confidence_band" in detail else []
        archetypes = sorted(detail["behavioural_archetype"].dropna().unique().tolist()) if "behavioural_archetype" in detail else []

        fc1, fc2, fc3, fc4 = st.columns(4)
        selected_policy = fc1.selectbox("Policy", ["ALL"] + policies)
        selected_band = fc2.selectbox("Band", ["ALL"] + bands)
        selected_arch = fc3.selectbox("Archetype", ["ALL"] + archetypes)
        only_trades = fc4.checkbox("Only simulated trades", value=True)

        view = detail.copy()
        if selected_policy != "ALL":
            view = view[view["strategy_policy"] == selected_policy]
        if selected_band != "ALL" and "confidence_band" in view:
            view = view[view["confidence_band"] == selected_band]
        if selected_arch != "ALL" and "behavioural_archetype" in view:
            view = view[view["behavioural_archetype"] == selected_arch]
        if only_trades and "would_trade" in view:
            view = view[view["would_trade"] == True]

        sort_col = "sim_pnl"
        if sort_col in view:
            view[sort_col] = pd.to_numeric(view[sort_col], errors="coerce")
            view = view.sort_values(sort_col, ascending=False)

        st.write(f"Rows: {len(view)}")
        st.dataframe(view.head(1000), use_container_width=True, hide_index=True)

with tabs[3]:
    st.subheader("Archetype profitability under simulated policies")
    if detail.empty or "behavioural_archetype" not in detail:
        st.warning("No archetype detail available.")
    else:
        traded = detail[detail["would_trade"] == True].copy()
        if traded.empty:
            st.warning("No simulated trades.")
        else:
            arch = traded.groupby(["strategy_policy", "behavioural_archetype"], dropna=False).agg(
                trades=("sim_pnl", "size"),
                total_pnl=("sim_pnl", "sum"),
                avg_pnl=("sim_pnl", "mean"),
                strike_rate=("sim_pnl", lambda s: (s > 0).mean()),
                avg_confidence=("behavioural_confidence_score", "mean"),
                avg_persistence=("persistence_score", "mean"),
                avg_reversal_risk=("reversal_risk_score", "mean"),
            ).reset_index().sort_values("total_pnl", ascending=False)
            st.dataframe(arch.round(4), use_container_width=True, hide_index=True)

with tabs[4]:
    st.subheader("Time-window profitability")
    if detail.empty or "time_window" not in detail:
        st.warning("No time-window detail available.")
    else:
        traded = detail[detail["would_trade"] == True].copy()
        tw = traded.groupby(["strategy_policy", "time_window"], dropna=False).agg(
            trades=("sim_pnl", "size"),
            total_pnl=("sim_pnl", "sum"),
            avg_pnl=("sim_pnl", "mean"),
            strike_rate=("sim_pnl", lambda s: (s > 0).mean()),
            avg_confidence=("behavioural_confidence_score", "mean"),
        ).reset_index().sort_values("total_pnl", ascending=False)
        st.dataframe(tw.round(4), use_container_width=True, hide_index=True)

with tabs[5]:
    st.subheader("Market-regime profitability")
    if detail.empty or "market_regime" not in detail:
        st.warning("No market-regime detail available.")
    else:
        traded = detail[detail["would_trade"] == True].copy()
        reg = traded.groupby(["strategy_policy", "market_regime"], dropna=False).agg(
            trades=("sim_pnl", "size"),
            total_pnl=("sim_pnl", "sum"),
            avg_pnl=("sim_pnl", "mean"),
            strike_rate=("sim_pnl", lambda s: (s > 0).mean()),
            avg_confidence=("behavioural_confidence_score", "mean"),
            avg_persistence=("persistence_score", "mean"),
            avg_reversal_risk=("reversal_risk_score", "mean"),
        ).reset_index().sort_values("total_pnl", ascending=False)
        st.dataframe(reg.round(4), use_container_width=True, hide_index=True)

with tabs[6]:
    st.subheader("Strategy policies tested")
    st.dataframe(policy, use_container_width=True, hide_index=True)

with tabs[7]:
    st.subheader("Recommendations")
    if RECS.exists():
        try:
            recs = json.loads(RECS.read_text(encoding="utf-8"))
            st.json(recs)
        except Exception as e:
            st.error(f"Could not read recommendations: {e}")
    else:
        st.warning("No recommendations JSON found.")
