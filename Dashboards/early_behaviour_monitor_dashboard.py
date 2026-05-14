
from __future__ import annotations

import json
from pathlib import Path
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Early Behaviour Monitor v12.7", page_icon="🐎", layout="wide")

ROOT = Path(__file__).resolve().parent.parent if Path(__file__).resolve().parent.name.lower() == "dashboards" else Path.cwd()
EXPORTS = ROOT / "Exports"

DETAIL = "early_behaviour_monitor_detail.csv"
SUMMARY = "early_behaviour_monitor_summary.csv"
WINDOW_SUMMARY = "early_behaviour_window_summary.csv"
RULES = "early_behaviour_rule_diagnostics.csv"
RECS = "early_behaviour_recommendations.json"


def find_file(name: str) -> Path:
    for p in [ROOT / name, EXPORTS / name]:
        if p.exists():
            return p
    return ROOT / name


def load_csv(name: str) -> pd.DataFrame:
    p = find_file(name)
    if not p.exists():
        return pd.DataFrame()
    return pd.read_csv(p)


def load_json(name: str) -> dict:
    p = find_file(name)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


st.title("🐎 Early Behaviour Monitoring v12.7")
st.caption("Research-only: studies first 30/60/90 seconds after paper-trade entry. No scanner or exit logic is changed, because apparently caution is now fashionable.")

summary = load_csv(SUMMARY)
detail = load_csv(DETAIL)
window_summary = load_csv(WINDOW_SUMMARY)
rules = load_csv(RULES)
recs = load_json(RECS)

if summary.empty and detail.empty:
    st.warning("No early behaviour files found. Run: python Engines/early_behaviour_monitor_engine.py")
    st.stop()

c1, c2, c3, c4 = st.columns(4)
c1.metric("Trades analysed", len(detail))
if not detail.empty and "actual_result" in detail.columns:
    c2.metric("Target hit rate", f"{round((detail['actual_result'].astype(str) == 'TARGET_HIT').mean() * 100, 1)}%")
    c3.metric("Stop hit rate", f"{round((detail['actual_result'].astype(str) == 'STOP_HIT').mean() * 100, 1)}%")
else:
    c2.metric("Target hit rate", "n/a")
    c3.metric("Stop hit rate", "n/a")
if not detail.empty and "early_behaviour_risk_score" in detail.columns:
    c4.metric("Avg early risk", round(detail["early_behaviour_risk_score"].mean(), 1))
else:
    c4.metric("Avg early risk", "n/a")

tabs = st.tabs([
    "Profile summary",
    "Window classes",
    "Rule diagnostics",
    "Trade detail",
    "Recommendations",
    "Interpretation",
])

with tabs[0]:
    st.subheader("Early behaviour profile performance")
    if summary.empty:
        st.info("No profile summary available.")
    else:
        st.dataframe(summary, width="stretch", hide_index=True)
        if {"early_monitor_profile", "avg_actual_pnl"}.issubset(summary.columns):
            st.bar_chart(summary.set_index("early_monitor_profile")["avg_actual_pnl"], width="stretch")

with tabs[1]:
    st.subheader("30 / 60 / 90 second behaviour classes")
    if window_summary.empty:
        st.info("No window summary available.")
    else:
        seconds = sorted(window_summary["window_seconds"].dropna().unique().tolist()) if "window_seconds" in window_summary else []
        selected = st.multiselect("Window seconds", seconds, default=seconds)
        view = window_summary[window_summary["window_seconds"].isin(selected)] if selected and "window_seconds" in window_summary else window_summary
        st.dataframe(view, width="stretch", hide_index=True)

with tabs[2]:
    st.subheader("Early warning / strength rule diagnostics")
    if rules.empty:
        st.info("No rule diagnostics available.")
    else:
        st.dataframe(rules, width="stretch", hide_index=True)
        if {"rule", "avg_actual_pnl"}.issubset(rules.columns):
            st.bar_chart(rules.set_index("rule")["avg_actual_pnl"], width="stretch")

with tabs[3]:
    st.subheader("Trade-level early monitoring detail")
    if detail.empty:
        st.info("No trade detail available.")
    else:
        bands = sorted(detail["early_behaviour_risk_band"].dropna().unique().tolist()) if "early_behaviour_risk_band" in detail else []
        profiles = sorted(detail["early_monitor_profile"].dropna().unique().tolist()) if "early_monitor_profile" in detail else []
        c1, c2 = st.columns(2)
        with c1:
            selected_bands = st.multiselect("Risk band", bands, default=bands)
        with c2:
            selected_profiles = st.multiselect("Profile", profiles, default=profiles)
        view = detail.copy()
        if selected_bands and "early_behaviour_risk_band" in view:
            view = view[view["early_behaviour_risk_band"].isin(selected_bands)]
        if selected_profiles and "early_monitor_profile" in view:
            view = view[view["early_monitor_profile"].isin(selected_profiles)]
        important = [
            "trade_id", "actual_result", "actual_net_profit", "early_monitor_profile", "early_behaviour_risk_band",
            "early_behaviour_risk_score", "risk_reasons", "runner_name", "event_name", "entry_price",
            "points_30s", "first_tick_move_30s", "max_favourable_ticks_30s", "max_adverse_ticks_30s", "spread_widened_by_30s",
            "points_60s", "first_tick_move_60s", "max_favourable_ticks_60s", "max_adverse_ticks_60s", "spread_widened_by_60s",
            "points_90s", "first_tick_move_90s", "max_favourable_ticks_90s", "max_adverse_ticks_90s", "spread_widened_by_90s", "depth_fade_percent_90s",
        ]
        present = [c for c in important if c in view.columns]
        st.dataframe(view[present].head(1000), width="stretch", hide_index=True)

with tabs[4]:
    st.subheader("Generated recommendations")
    st.json(recs if recs else {"status": "No recommendations JSON found"})

with tabs[5]:
    st.subheader("How to read this")
    st.write(
        "This layer checks whether a paper trade received favourable response or warning signs shortly after entry. "
        "The most useful patterns are usually not the prettiest metrics, because naturally markets refuse to be polite."
    )
    st.markdown(
        """
        **Good signs**
        - Positive first tick move
        - +1 tick favourable move within 30-90 seconds
        - No adverse movement before favourable response
        - Stable spread and visible depth

        **Danger signs**
        - No favourable relief
        - Immediate adverse pressure
        - Spread widening by 2+ ticks
        - Depth fading while price fails to move favourably

        **Important:** this is research-only. Do not use it to change exits until the pattern repeats over a meaningful sample.
        """
    )
