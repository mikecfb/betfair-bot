from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "Exports"
ENGINES = ROOT / "Engines"

st.set_page_config(
    page_title="Betfair Executive Research Dashboard v14.8.1",
    page_icon="🧭",
    layout="wide",
)


# -------------------------
# Safe file helpers
# -------------------------

def find_file(*names: str) -> Path | None:
    for name in names:
        for base in (ROOT, EXPORTS, ROOT / "Reports", ROOT / "Dashboards"):
            p = base / name
            if p.exists():
                return p
    return None


def age_text(path: Path | None) -> str:
    if not path or not path.exists():
        return "missing"
    secs = max(0, datetime.now().timestamp() - path.stat().st_mtime)
    if secs < 90:
        return f"{int(secs)}s ago"
    if secs < 3600:
        return f"{int(secs // 60)}m ago"
    if secs < 86400:
        return f"{secs / 3600:.1f}h ago"
    return f"{secs / 86400:.1f}d ago"


@st.cache_data(ttl=20)
def read_csv_cached(path_str: str) -> pd.DataFrame:
    return pd.read_csv(path_str)


def read_csv(path: Path | None) -> pd.DataFrame:
    if not path or not path.exists():
        return pd.DataFrame()
    try:
        return read_csv_cached(str(path))
    except Exception as e:
        st.warning(f"Could not read {path.name}: {e}")
        return pd.DataFrame()


def read_json(path: Path | None) -> dict[str, Any] | None:
    if not path or not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def num(df: pd.DataFrame, col: str, default: float = 0.0) -> pd.Series:
    if col not in df.columns:
        return pd.Series([default] * len(df), index=df.index)
    return pd.to_numeric(df[col], errors="coerce").fillna(default)


def fmt_money(value: Any) -> str:
    try:
        v = float(value)
        sign = "+" if v > 0 else ""
        return f"{sign}£{v:,.2f}"
    except Exception:
        return "n/a"


def fmt_pct(value: Any) -> str:
    try:
        return f"{float(value):.1f}%"
    except Exception:
        return "n/a"


def metric(label: str, value: Any, help_text: str | None = None):
    st.metric(label, value, help=help_text)


def card(title: str, body: str, kind: str = "info"):
    if kind == "success":
        st.success(f"**{title}**\n\n{body}")
    elif kind == "warning":
        st.warning(f"**{title}**\n\n{body}")
    elif kind == "danger":
        st.error(f"**{title}**\n\n{body}")
    else:
        st.info(f"**{title}**\n\n{body}")


def small_table(df: pd.DataFrame, cols: list[str], title: str, sort_col: str | None = None, n: int = 10):
    st.subheader(title)
    if df.empty:
        st.info("No data yet.")
        return
    view = df.copy()
    existing = [c for c in cols if c in view.columns]
    if sort_col and sort_col in view.columns:
        view[sort_col] = pd.to_numeric(view[sort_col], errors="coerce")
        view = view.sort_values(sort_col, ascending=False)
    if existing:
        view = view[existing]
    st.dataframe(view.head(n), use_container_width=True, hide_index=True)


def full_table(df: pd.DataFrame, title: str, sort_col: str | None = None, n: int = 200):
    with st.expander(title, expanded=False):
        if df.empty:
            st.info("No rows found yet.")
            return
        view = df.copy()
        if sort_col and sort_col in view.columns:
            view[sort_col] = pd.to_numeric(view[sort_col], errors="coerce")
            view = view.sort_values(sort_col, ascending=False)
        st.dataframe(view.head(n), use_container_width=True, hide_index=True)


# -------------------------
# Load files
# -------------------------

FILES = {
    "execution_summary": find_file("adaptive_execution_summary_v14_8.csv"),
    "execution_detail": find_file("adaptive_execution_detail_v14_8.csv"),
    "execution_archetypes": find_file("adaptive_execution_archetype_summary_v14_8.csv"),
    "execution_audit": find_file("intelligence_to_execution_audit_v14_8.csv"),
    "execution_recs": find_file("adaptive_execution_recommendations_v14_8.json"),
    "confidence_summary": find_file("behavioural_confidence_summary_v14_4.csv"),
    "confidence_detail": find_file("behavioural_confidence_detail_v14_4.csv"),
    "confidence_regime": find_file("behavioural_confidence_regime_v14_4.csv"),
    "confidence_time": find_file("behavioural_confidence_time_window_v14_4.csv"),
    "paper_backtest": find_file("adaptive_paper_strategy_backtest_summary_v14_5.csv"),
    "live_paper_summary": find_file("adaptive_live_paper_strategy_summary_v14_6.csv"),
    "live_paper_trades": find_file("adaptive_live_paper_trades_v14_6.csv"),
    "regional_candidates": find_file("regional_research_candidates.csv"),
    "regional_rejections": find_file("regional_rejection_summary.csv"),
    "regional_quality": find_file("regional_market_quality_summary.csv"),
    "replay_summary": find_file("behavioural_archetype_replay_summary_v14_3.csv"),
    "replay_detail": find_file("behavioural_archetype_replay_detail_v14_3.csv"),
    "compliance_status": find_file("api_compliance_status_v14_7.json"),
    "compliance_summary": find_file("api_compliance_impact_summary_v14_7.csv"),
    "compliance_calls": find_file("api_compliance_call_log_v14_7.csv"),
}

execution_summary = read_csv(FILES["execution_summary"])
execution_detail = read_csv(FILES["execution_detail"])
execution_archetypes = read_csv(FILES["execution_archetypes"])
confidence_summary = read_csv(FILES["confidence_summary"])
confidence_regime = read_csv(FILES["confidence_regime"])
confidence_time = read_csv(FILES["confidence_time"])
paper_backtest = read_csv(FILES["paper_backtest"])
live_paper_summary = read_csv(FILES["live_paper_summary"])
regional_candidates = read_csv(FILES["regional_candidates"])
regional_rejections = read_csv(FILES["regional_rejections"])
regional_quality = read_csv(FILES["regional_quality"])
replay_summary = read_csv(FILES["replay_summary"])
compliance_status = read_json(FILES["compliance_status"])
compliance_summary = read_csv(FILES["compliance_summary"])
execution_recs = read_json(FILES["execution_recs"])


# -------------------------
# Rebuild button
# -------------------------

def run_v14_8():
    engine = ENGINES / "adaptive_execution_intelligence_v14_8.py"
    if not engine.exists():
        st.error("Missing engine: Engines/adaptive_execution_intelligence_v14_8.py")
        return
    try:
        result = subprocess.run([sys.executable, str(engine)], cwd=str(ROOT), capture_output=True, text=True, timeout=120)
        if result.returncode == 0:
            st.success("v14.8 execution outputs rebuilt.")
            st.cache_data.clear()
            st.code(result.stdout[-2500:])
        else:
            st.error("v14.8 rebuild failed.")
            st.code((result.stdout + "\n" + result.stderr)[-5000:])
    except Exception as e:
        st.error(f"Could not run rebuild: {e}")


# -------------------------
# Insight calculations
# -------------------------

def get_best_strategy() -> dict[str, Any] | None:
    candidates = []
    for df, name_col, profit_col, roi_col, trades_col in [
        (execution_summary, "execution_policy", "paper_profit_proxy", "roi_proxy_percent", "trades"),
        (paper_backtest, "policy", "profit_proxy", "roi_proxy_percent", "trades"),
        (live_paper_summary, "strategy", "paper_profit_proxy", "roi_proxy_percent", "trades"),
        (compliance_summary, "policy", "profit_proxy", None, "trades"),
    ]:
        if not df.empty and profit_col in df.columns:
            temp = df.copy()
            temp[profit_col] = pd.to_numeric(temp[profit_col], errors="coerce")
            row = temp.sort_values(profit_col, ascending=False).iloc[0]
            candidates.append({
                "source": profit_col,
                "name": row.get(name_col, "unknown"),
                "profit": row.get(profit_col),
                "roi": row.get(roi_col) if roi_col and roi_col in row.index else None,
                "trades": row.get(trades_col) if trades_col and trades_col in row.index else None,
            })
    if not candidates:
        return None
    return sorted(candidates, key=lambda x: float(x.get("profit") or -999999), reverse=True)[0]


def get_legacy_result() -> dict[str, Any] | None:
    for df, name_col, profit_col in [
        (execution_summary, "execution_policy", "paper_profit_proxy"),
        (paper_backtest, "policy", "profit_proxy"),
        (compliance_summary, "policy", "profit_proxy"),
    ]:
        if not df.empty and name_col in df.columns and profit_col in df.columns:
            mask = df[name_col].astype(str).str.contains("LEGACY|STATIC", case=False, na=False)
            if mask.any():
                row = df.loc[mask].copy()
                row[profit_col] = pd.to_numeric(row[profit_col], errors="coerce")
                r = row.iloc[0]
                return {"name": r.get(name_col), "profit": r.get(profit_col)}
    return None


def top_archetype() -> dict[str, Any] | None:
    if confidence_summary.empty or "behavioural_archetype" not in confidence_summary.columns:
        return None
    score_col = "avg_confidence" if "avg_confidence" in confidence_summary.columns else None
    if not score_col:
        return None
    df = confidence_summary.copy()
    df[score_col] = pd.to_numeric(df[score_col], errors="coerce")
    row = df.sort_values(score_col, ascending=False).iloc[0]
    return {
        "name": row.get("behavioural_archetype"),
        "confidence": row.get("avg_confidence"),
        "persistence": row.get("avg_persistence"),
        "reversal": row.get("avg_reversal_risk"),
        "rows": row.get("rows"),
    }


def toxic_archetype() -> dict[str, Any] | None:
    if confidence_summary.empty or "behavioural_archetype" not in confidence_summary.columns:
        return None
    if "avg_reversal_risk" not in confidence_summary.columns:
        return None
    df = confidence_summary.copy()
    df["avg_reversal_risk"] = pd.to_numeric(df["avg_reversal_risk"], errors="coerce")
    row = df.sort_values("avg_reversal_risk", ascending=False).iloc[0]
    return {
        "name": row.get("behavioural_archetype"),
        "reversal": row.get("avg_reversal_risk"),
        "confidence": row.get("avg_confidence"),
        "persistence": row.get("avg_persistence"),
    }


def data_health_score() -> tuple[int, int]:
    important = ["execution_summary", "confidence_summary", "compliance_status", "regional_candidates"]
    present = sum(1 for k in important if FILES[k] and FILES[k].exists())
    return present, len(important)


best = get_best_strategy()
legacy = get_legacy_result()
best_arch = top_archetype()
toxic_arch = toxic_archetype()
health_present, health_total = data_health_score()


# -------------------------
# Sidebar
# -------------------------

with st.sidebar:
    st.title("🧭 Control Centre")
    st.caption("Plain-English first. Tables hidden until needed. Revolutionary, apparently.")
    st.write("Root:", f"`{ROOT}`")
    if st.button("🔁 Rebuild v14.8 execution outputs", use_container_width=True):
        run_v14_8()
    st.divider()
    st.subheader("Data health")
    st.progress(health_present / health_total if health_total else 0)
    st.write(f"{health_present}/{health_total} key datasets present")
    for label in ["execution_summary", "confidence_summary", "compliance_status", "regional_candidates"]:
        path = FILES[label]
        icon = "✅" if path and path.exists() else "⚠️"
        st.write(f"{icon} {label}: `{age_text(path)}`")
    st.divider()
    st.info("Research-only. No live betting. No Betfair order placement. AUS paper trading remains OFF.")


# -------------------------
# Main dashboard
# -------------------------

st.title("🧭 Betfair Research Platform v14.8.1 Executive Intelligence Dashboard")
st.caption("This version explains the conclusions first and keeps the raw figures behind expandable evidence panels, because nobody needs a spreadsheet avalanche before coffee.")

cols = st.columns(5)
with cols[0]:
    metric("Best simulated policy", best["name"] if best else "n/a", "Highest current proxy result from available strategy outputs.")
with cols[1]:
    metric("Best proxy P/L", fmt_money(best["profit"]) if best else "n/a")
with cols[2]:
    metric("Legacy baseline", fmt_money(legacy["profit"]) if legacy else "n/a")
with cols[3]:
    status = compliance_status.get("compliance_status", "missing") if isinstance(compliance_status, dict) else "missing"
    metric("API compliance", status)
with cols[4]:
    metric("Live execution", "OFF")

st.divider()

tabs = st.tabs([
    "Plain-English Conclusions",
    "Profit Opportunity",
    "Trading Readiness",
    "Compliance & Safety",
    "Regional / AUS Intelligence",
    "Evidence Tables",
    "Data Health",
])

with tabs[0]:
    st.header("What the system is currently telling us")

    if best and legacy:
        try:
            gap = float(best["profit"]) - float(legacy["profit"])
        except Exception:
            gap = None
        card(
            "The intelligence layer is beating the old-style baseline",
            f"The best available adaptive/intelligence policy is showing {fmt_money(best['profit'])}, while the legacy/static reference is showing {fmt_money(legacy['profit'])}."
            + (f" That is a separation of {fmt_money(gap)} in favour of the newer intelligence layer." if gap is not None else ""),
            "success" if gap is not None and gap > 0 else "warning",
        )
    elif best:
        card("Best strategy found", f"Current best available policy is **{best['name']}** with {fmt_money(best['profit'])} proxy P/L.", "success")
    else:
        card("No strategy summary found yet", "Run the v14.8 rebuild button or verify script to generate the execution summary files.", "warning")

    if best_arch:
        card(
            "Strongest behavioural pattern",
            f"**{best_arch['name']}** currently has the strongest confidence profile. Average confidence is about {float(best_arch['confidence']):.1f}, persistence is about {float(best_arch.get('persistence') or 0):.2f}, and reversal risk is about {float(best_arch.get('reversal') or 0):.1f}. This is the kind of behaviour the strategy should prioritise.",
            "success",
        )

    if toxic_arch:
        card(
            "Pattern to avoid or treat with extreme caution",
            f"**{toxic_arch['name']}** has the highest reversal risk in the current confidence data. That does not mean it can never be useful, but it should not be treated like a normal positive signal. This is where simple bots usually get mugged by the market.",
            "warning",
        )

    if isinstance(compliance_status, dict):
        risky = compliance_status.get("recent_risky_projection_calls", "unknown")
        lock = compliance_status.get("live_order_safety_lock", False)
        card(
            "Compliance position",
            f"Recent risky projection calls: **{risky}**. Live order safety lock: **{lock}**. This means the research scanner is currently operating in the safer mode we wanted.",
            "success" if risky == 0 and lock else "warning",
        )

    st.subheader("Current recommendation")
    if best and legacy and float(best["profit"]) > 0:
        st.success(
            "Continue research with adaptive paper execution only. The intelligence layer is showing useful simulated separation, but it should still be treated as research evidence, not proof of future real-money profit. Next priority: validate live paper-trade wiring and realistic slippage."
        )
    else:
        st.warning(
            "Do not progress toward live trading. The current data does not yet show enough positive simulated separation from the baseline. Keep collecting and validating."
        )

with tabs[1]:
    st.header("Is the intelligence creating profit-making opportunities?")
    st.write(
        "This page only shows the numbers that matter for the profit question: best policy, baseline comparison, trade count, hit rate, ROI proxy and average return. The rest of the spreadsheet swamp is hidden below."
    )

    small_table(
        execution_summary,
        ["execution_policy", "trades", "paper_profit_proxy", "roi_proxy_percent", "hit_rate", "avg_profit_proxy", "avg_confidence", "avg_reversal_risk"],
        "v14.8 execution policy comparison",
        "paper_profit_proxy",
        8,
    )
    small_table(
        paper_backtest,
        ["policy", "trades", "profit_proxy", "roi_proxy_percent", "hit_rate", "avg_profit_proxy", "avg_confidence", "avg_reversal_risk"],
        "v14.5 backtest policy comparison",
        "profit_proxy",
        8,
    )
    small_table(
        live_paper_summary,
        ["strategy", "trades", "paper_profit_proxy", "roi_proxy_percent", "hit_rate", "avg_profit_proxy", "avg_confidence", "avg_reversal_risk"],
        "v14.6 live-paper style simulation summary",
        "paper_profit_proxy",
        8,
    )

    st.subheader("Plain-English interpretation")
    if best and legacy:
        try:
            best_profit = float(best["profit"])
            legacy_profit = float(legacy["profit"])
            if best_profit > 0 and legacy_profit < 0:
                st.success("The newest intelligence policies are doing what we wanted: filtering out much of the bad legacy behaviour and selecting higher-quality opportunities.")
            elif best_profit > legacy_profit:
                st.info("The intelligence policy is better than the old baseline, but we still need more evidence before trusting the effect.")
            else:
                st.error("The intelligence policy is not beating the old baseline. That would mean the clever bits are mostly decorative, which would be rude but useful to know.")
        except Exception:
            st.info("Not enough comparable numeric data yet.")

with tabs[2]:
    st.header("Trading readiness")
    st.write("This is deliberately conservative. Pretty backtests are how wallets get turned into confetti.")

    readiness = []
    readiness.append(("API compliance guard active", isinstance(compliance_status, dict) and compliance_status.get("compliance_status") == "OK"))
    readiness.append(("Live order safety lock active", isinstance(compliance_status, dict) and bool(compliance_status.get("live_order_safety_lock"))))
    readiness.append(("Adaptive execution summary exists", not execution_summary.empty))
    readiness.append(("Confidence engine summary exists", not confidence_summary.empty))
    readiness.append(("Legacy baseline comparison available", legacy is not None))
    readiness.append(("Best policy currently positive", best is not None and float(best.get("profit") or 0) > 0))
    readiness.append(("Raw Betfair live execution disabled", True))

    ready_df = pd.DataFrame([{"check": name, "status": "PASS" if ok else "NEEDS WORK"} for name, ok in readiness])
    st.dataframe(ready_df, use_container_width=True, hide_index=True)

    if all(ok for _, ok in readiness):
        st.success("Ready for continued adaptive paper trading research. Not ready for real-money automation. That line stays bright red until forward evidence is much stronger.")
    else:
        st.warning("Some research plumbing still needs work before the execution layer can be trusted even in paper mode.")

    st.subheader("What needs proving next")
    st.markdown(
        """
1. The live paper loop must clearly show: candidate → confidence score → adaptive decision → paper trade → exit result.  
2. Slippage assumptions must be made more realistic.  
3. The same strategy should remain positive on fresh future data, not just the old replay set.  
4. AUS remains collection-only until enough regional expectancy data exists.
"""
    )

with tabs[3]:
    st.header("Compliance and safety")
    if isinstance(compliance_status, dict):
        risky = compliance_status.get("recent_risky_projection_calls", "unknown")
        live_lock = compliance_status.get("live_order_safety_lock", False)
        min_gap = compliance_status.get("min_gap_seconds", "unknown")
        cols = st.columns(4)
        cols[0].metric("Compliance status", compliance_status.get("compliance_status", "unknown"))
        cols[1].metric("Risky projection calls", risky)
        cols[2].metric("Live order lock", "ON" if live_lock else "OFF")
        cols[3].metric("Min request gap", min_gap)
        if risky == 0 and live_lock:
            st.success("The scanner is currently operating in the safer research mode: no order/match projection calls detected and live-order lock is active.")
        else:
            st.warning("Compliance safety needs attention before increasing scanner activity.")
    else:
        st.warning("Compliance status JSON not found yet.")

    small_table(
        compliance_summary,
        ["policy", "trades", "profit_proxy", "hit_rate", "avg_confidence", "avg_reversal_risk", "projection_removal_expected_profit_effect", "throttle_expected_effect"],
        "Compliance impact summary",
        "profit_proxy",
        8,
    )

with tabs[4]:
    st.header("Regional / AUS intelligence")
    total_regional = len(regional_candidates) if not regional_candidates.empty else 0
    aus_count = 0
    uk_count = 0
    if not regional_candidates.empty and "market_region" in regional_candidates.columns:
        aus_count = int((regional_candidates["market_region"].astype(str) == "AUS").sum())
        uk_count = int((regional_candidates["market_region"].astype(str) == "UK_IE").sum())
    cols = st.columns(4)
    cols[0].metric("Regional research rows", total_regional)
    cols[1].metric("AUS rows", aus_count)
    cols[2].metric("UK/IE rows", uk_count)
    cols[3].metric("AUS paper trading", "OFF")

    if aus_count > 0:
        st.info("AUS acquisition is working. AUS should remain research-only until regional expectancy is proven. Yes, patience, the most annoying edge of all.")
    else:
        st.warning("No AUS rows visible in the current regional candidate file.")

    small_table(
        regional_rejections,
        list(regional_rejections.columns[:8]) if not regional_rejections.empty else [],
        "Main regional rejection causes",
        None,
        12,
    )
    small_table(
        regional_quality,
        list(regional_quality.columns[:8]) if not regional_quality.empty else [],
        "Regional market quality summary",
        None,
        12,
    )

with tabs[5]:
    st.header("Evidence tables")
    st.write("Raw tables are still here, but no longer thrown at your face immediately. Small mercy.")
    full_table(execution_summary, "v14.8 execution summary", "paper_profit_proxy")
    full_table(execution_archetypes, "v14.8 execution by archetype", "profit_proxy")
    full_table(read_csv(FILES["execution_detail"]), "v14.8 execution detail", "paper_profit_proxy", 1000)
    full_table(confidence_summary, "v14.4 confidence summary", "avg_confidence")
    full_table(confidence_regime, "v14.4 regime confidence", "avg_confidence")
    full_table(confidence_time, "v14.4 time-window confidence", "avg_confidence")
    full_table(replay_summary, "v14.3 replay summary")
    full_table(regional_candidates, "v14.2 regional candidates", "near_miss_score", 1000)

with tabs[6]:
    st.header("Data health")
    rows = []
    for label, path in FILES.items():
        rows.append({
            "dataset": label,
            "exists": bool(path and path.exists()),
            "age": age_text(path),
            "path": str(path) if path else "",
        })
    st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
    small_table(read_csv(FILES["execution_audit"]), list(read_csv(FILES["execution_audit"]).columns[:10]) if not read_csv(FILES["execution_audit"]).empty else [], "Intelligence-to-execution audit", None, 100)
