from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd
import streamlit as st

DB_PATH = "betfair_trading_lab.db"
CONFIG_FILE = "strategy_config.json"
REJECTION_FILE = "rejection_stats.json"
RECOMMENDATION_FILE = "strategy_recommendation.json"
TEMPORAL_SUMMARY = "temporal_edge_summary.csv"
QUALITY_CANDIDATES_CSV = "quality_candidates.csv"
VALIDATION_SUMMARY_CSV = "quality_outcome_validation_summary.csv"
TRADE_PATH_SUMMARY_CSV = "trade_path_summary.csv"
COMPONENT_WEIGHTS_JSON = "live_component_weights.json"
TRADE_LIFECYCLE_DETAIL_CSV = "trade_lifecycle_detail.csv"
TRADE_LIFECYCLE_SUMMARY_CSV = "trade_lifecycle_summary.csv"
TRADE_LIFECYCLE_EXAMPLES_CSV = "trade_lifecycle_examples.csv"
STARTING_BANK = 100.00

st.set_page_config(page_title="Betfair Paper Trading Control", page_icon="🐎", layout="wide")


def connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def table_exists(name: str) -> bool:
    if not Path(DB_PATH).exists():
        return False
    with connect() as conn:
        row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row is not None


@st.cache_data(ttl=10)
def load_table(name: str, limit: int = 10000) -> pd.DataFrame:
    if not table_exists(name):
        return pd.DataFrame()
    with connect() as conn:
        return pd.read_sql_query(f"SELECT * FROM {name} ORDER BY id DESC LIMIT ?", conn, params=(limit,))


@st.cache_data(ttl=10)
def load_history(market_id: str, selection_id: int) -> pd.DataFrame:
    if not table_exists("price_snapshots"):
        return pd.DataFrame()
    with connect() as conn:
        df = pd.read_sql_query(
            """
            SELECT scan_time_utc, best_back, best_lay, spread_ticks, total_matched, minutes_to_start
            FROM price_snapshots
            WHERE market_id = ? AND selection_id = ?
            ORDER BY scan_time_utc ASC
            """,
            conn,
            params=(market_id, selection_id),
        )
    if not df.empty:
        df["scan_time_utc"] = pd.to_datetime(df["scan_time_utc"], utc=True, errors="coerce")
    return df


def load_json(path: str, default: Any) -> Any:
    if not Path(path).exists():
        return default
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception:
        return default


def load_config() -> tuple[dict, dict, str]:
    cfg = load_json(CONFIG_FILE, {})
    active = cfg.get("active_strategy", "missing")
    active_settings = cfg.get("strategies", {}).get(active, {}) if isinstance(cfg, dict) else {}
    return cfg, active_settings, active


def save_config(cfg: dict) -> None:
    Path(CONFIG_FILE).write_text(json.dumps(cfg, indent=2), encoding="utf-8")


def prepare_trades(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return trades
    df = trades.copy()
    for col in ["opened_time_utc", "closed_time_utc", "start_time_utc"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    for col in [
        "stake", "entry_price", "target_exit_price", "stop_loss_price", "hedge_lay_stake",
        "expected_net_profit", "actual_net_profit", "exit_price", "edge_score"
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "actual_result" not in df.columns:
        df["actual_result"] = "UNKNOWN"
    df["actual_result"] = df["actual_result"].fillna("UNKNOWN")
    return df


def paper_stats(trades: pd.DataFrame) -> Dict[str, Any]:
    df = prepare_trades(trades)
    if df.empty:
        return {
            "total": 0, "open": 0, "closed": 0, "wins": 0, "losses": 0,
            "strike_rate": 0.0, "pnl": 0.0, "bank": STARTING_BANK,
            "roi": 0.0, "avg_win": 0.0, "avg_loss": 0.0, "expected_open": 0.0,
        }

    open_mask = df["actual_result"].eq("OPEN")
    closed = df[~open_mask].copy()
    wins = closed[closed["actual_result"].eq("TARGET_HIT")].copy()
    losses = closed[closed["actual_result"].eq("STOP_HIT")].copy()
    pnl = float(closed.get("actual_net_profit", pd.Series(dtype=float)).fillna(0).sum()) if not closed.empty else 0.0
    expected_open = float(df[open_mask].get("expected_net_profit", pd.Series(dtype=float)).fillna(0).sum()) if open_mask.any() else 0.0
    closed_count = len(closed)
    wins_count = len(wins)
    strike_rate = round((wins_count / closed_count * 100), 1) if closed_count else 0.0
    bank = round(STARTING_BANK + pnl, 2)
    roi = round((pnl / STARTING_BANK) * 100, 2) if STARTING_BANK else 0.0
    avg_win = round(float(wins["actual_net_profit"].fillna(0).mean()), 2) if not wins.empty and "actual_net_profit" in wins else 0.0
    avg_loss = round(float(losses["actual_net_profit"].fillna(0).mean()), 2) if not losses.empty and "actual_net_profit" in losses else 0.0

    return {
        "total": len(df), "open": int(open_mask.sum()), "closed": closed_count,
        "wins": wins_count, "losses": len(losses), "strike_rate": strike_rate,
        "pnl": round(pnl, 2), "bank": bank, "roi": roi,
        "avg_win": avg_win, "avg_loss": avg_loss, "expected_open": round(expected_open, 2),
    }


def build_bank_curve(trades: pd.DataFrame) -> pd.DataFrame:
    df = prepare_trades(trades)
    if df.empty or "actual_net_profit" not in df.columns:
        return pd.DataFrame()
    closed = df[df["actual_result"].ne("OPEN")].copy()
    closed = closed.dropna(subset=["closed_time_utc"])
    if closed.empty:
        return pd.DataFrame()
    closed = closed.sort_values("closed_time_utc")
    closed["pnl"] = closed["actual_net_profit"].fillna(0).astype(float)
    closed["bank"] = STARTING_BANK + closed["pnl"].cumsum()
    closed["trade_number"] = range(1, len(closed) + 1)
    return closed[["closed_time_utc", "trade_number", "pnl", "bank", "actual_result", "runner_name"]]


def status_counts(df: pd.DataFrame, col: str) -> pd.DataFrame:
    if df.empty or col not in df.columns:
        return pd.DataFrame(columns=[col, "count"])
    return df[col].fillna("UNKNOWN").value_counts().rename_axis(col).reset_index(name="count")





def parse_rejection_json(value: Any) -> Dict[str, int]:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return {}
    try:
        data = json.loads(str(value))
        if not isinstance(data, dict):
            return {}
        return {str(k): int(v) for k, v in data.items() if pd.notna(v)}
    except Exception:
        return {}


def latest_scan_funnel(scan_runs: pd.DataFrame) -> Dict[str, Any]:
    if scan_runs.empty:
        return {
            "runners_seen": 0,
            "rejected": 0,
            "candidates_found": 0,
            "paper_trades_opened": 0,
            "rejections": {},
        }
    row = scan_runs.iloc[0]
    rejections = parse_rejection_json(row.get("rejection_json", "{}"))
    return {
        "scan_time_utc": row.get("scan_time_utc"),
        "markets_found": int(pd.to_numeric(row.get("markets_found", 0), errors="coerce") or 0),
        "runners_seen": int(pd.to_numeric(row.get("runners_seen", 0), errors="coerce") or 0),
        "snapshots_saved": int(pd.to_numeric(row.get("snapshots_saved", 0), errors="coerce") or 0),
        "candidates_found": int(pd.to_numeric(row.get("candidates_found", 0), errors="coerce") or 0),
        "paper_trades_opened": int(pd.to_numeric(row.get("paper_trades_opened", 0), errors="coerce") or 0),
        "rejected": int(sum(rejections.values())),
        "rejections": rejections,
    }


def rejection_advice(reason: str) -> str:
    advice = {
        "odds_outside_band": "Odds filter is excluding these runners. For paper discovery, widen min_back_odds/max_back_odds or switch to research_discovery.",
        "spread_too_wide": "Spread filter is the blocker. For discovery, allow wider spreads temporarily, then let validation prove whether they are poison.",
        "too_early_for_trade": "The time window is too tight for current markets. Increase max_minutes_to_start for discovery mode.",
        "too_close_to_off": "The runner appeared too late. Lower min_minutes_to_start only if you deliberately want late-fire testing.",
        "low_market_liquidity": "Market-level liquidity is too low. Lower min_total_matched for discovery or wait until closer to the off.",
        "low_price_liquidity": "Visible back/lay size is too thin. Lower min_back_size/min_lay_size for discovery, but expect rubbish fills.",
        "missing_back_or_lay": "Betfair did not provide both sides of the book. Usually normal in thin/early markets.",
        "not_shortening": "The scanner reached momentum checks but the runner was not shortening. That is healthy rejection, not a bug.",
        "weak_momentum": "The runner shortened, but not enough to pass your momentum threshold.",
        "fill_score_too_low": "The runner reached quality scoring but had weak fill/liquidity/spread structure.",
        "edge_score_too_low": "The runner reached adaptive scoring but failed the evidence-weighted threshold.",
        "profit_too_small": "The one-tick hedge did not clear minimum projected profit.",
    }
    return advice.get(reason, "Review this rejection reason against the active strategy settings.")

def strategy_table(cfg: dict) -> pd.DataFrame:
    rows = []
    for name, vals in cfg.get("strategies", {}).items():
        rows.append({
            "strategy": name,
            "description": vals.get("description", ""),
            "odds": f"{vals.get('min_back_odds')} - {vals.get('max_back_odds')}",
            "mins_to_start": f"{vals.get('min_minutes_to_start')} - {vals.get('max_minutes_to_start')}",
            "min_liquidity": vals.get("min_total_matched"),
            "min_back/lay_size": f"{vals.get('min_back_size')} / {vals.get('min_lay_size')}",
            "max_spread_ticks": vals.get("max_spread_ticks"),
            "min_fill_score": vals.get("min_fill_score"),
            "max_open_paper_trades": vals.get("max_open_paper_trades"),
        })
    return pd.DataFrame(rows)


cfg, active_settings, active_strategy = load_config()
recommendation = load_json(RECOMMENDATION_FILE, {})
component_weights = load_json(COMPONENT_WEIGHTS_JSON, {})
lifecycle_detail = pd.read_csv(TRADE_LIFECYCLE_DETAIL_CSV) if Path(TRADE_LIFECYCLE_DETAIL_CSV).exists() else pd.DataFrame()
lifecycle_summary = pd.read_csv(TRADE_LIFECYCLE_SUMMARY_CSV) if Path(TRADE_LIFECYCLE_SUMMARY_CSV).exists() else pd.DataFrame()

st.title("🐎 Betfair Paper Trading Control Dashboard v11.6")
st.caption("Live scanner, paper-trade bank, candidate funnel diagnostics and research proof. If you see Candidate Quality Lab, you are running the wrong dashboard file.")

if not Path(DB_PATH).exists():
    st.error(f"Database not found: {DB_PATH}")
    st.stop()

snapshots = load_table("price_snapshots", 30000)
candidates = load_table("candidates", 10000)
trades = load_table("paper_trades", 10000)
scan_runs = load_table("scan_runs", 1000)
trades_prepared = prepare_trades(trades)
stats = paper_stats(trades_prepared)
funnel = latest_scan_funnel(scan_runs)

latest_scan_time = snapshots["scan_time_utc"].max() if not snapshots.empty and "scan_time_utc" in snapshots else None
latest = snapshots[snapshots["scan_time_utc"] == latest_scan_time].copy() if latest_scan_time is not None else pd.DataFrame()

if latest_scan_time:
    latest_dt = pd.to_datetime(latest_scan_time, utc=True, errors="coerce")
    age = pd.Timestamp.now(tz="UTC") - latest_dt
    age_text = f"{int(age.total_seconds() // 60)}m {int(age.total_seconds() % 60)}s ago"
else:
    age_text = "unknown"

if active_strategy == "missing":
    st.error("strategy_config.json missing or active strategy not found.")
else:
    st.success(f"Active strategy: {active_strategy} | Paper mode: {cfg.get('paper_mode', 'unknown')}")

# Prominent paper bank strip. This is the bit that went missing. So now it is impossible to miss, unless humanity finds a way.
st.subheader("💷 Paper-trading bank")
b1, b2, b3, b4, b5, b6 = st.columns(6)
b1.metric("Starting bank", f"£{STARTING_BANK:.2f}")
b2.metric("Current bank", f"£{stats['bank']:.2f}", delta=f"£{stats['pnl']:.2f}")
b3.metric("Closed P/L", f"£{stats['pnl']:.2f}", delta=f"{stats['roi']}% ROI")
b4.metric("Total paper trades", stats["total"])
b5.metric("Open trades", stats["open"])
b6.metric("Strike rate", f"{stats['strike_rate']}%")

b7, b8, b9, b10, b11, b12 = st.columns(6)
b7.metric("Closed trades", stats["closed"])
b8.metric("Wins", stats["wins"])
b9.metric("Losses", stats["losses"])
b10.metric("Avg win", f"£{stats['avg_win']:.2f}")
b11.metric("Avg loss", f"£{stats['avg_loss']:.2f}")
b12.metric("Open expected", f"£{stats['expected_open']:.2f}")

st.divider()

m1, m2, m3, m4, m5 = st.columns(5)
m1.metric("Last scan saved", age_text)
m2.metric("Markets scanned", latest["market_id"].nunique() if not latest.empty and "market_id" in latest else 0)
m3.metric("Runners scanned", len(latest))
m4.metric("Candidates total", len(candidates))
m5.metric("Snapshots total", len(snapshots))

if stats["total"] == 0:
    st.warning(
        "No paper trades exist yet. This dashboard is working, but the scanner has not inserted any rows into paper_trades. "
        "Use the Diagnostics tab to see whether candidates are being blocked before trade creation. Yes, the bot is still being judged."
    )

st.subheader("🧪 Latest scanner funnel")
f1, f2, f3, f4, f5 = st.columns(5)
f1.metric("Runners seen", funnel["runners_seen"])
f2.metric("Rejected before candidate", funnel["rejected"])
f3.metric("Candidates created", funnel["candidates_found"])
f4.metric("Paper trades opened", funnel["paper_trades_opened"])
conversion = round((funnel["candidates_found"] / funnel["runners_seen"] * 100), 2) if funnel["runners_seen"] else 0.0
f5.metric("Candidate conversion", f"{conversion}%")

if funnel["runners_seen"] and funnel["candidates_found"] == 0:
    top_reason = max(funnel["rejections"].items(), key=lambda x: x[1])[0] if funnel["rejections"] else "unknown"
    st.info(f"Latest scan created zero candidates. Biggest blocker: **{top_reason}**. Use the Candidate funnel tab before blaming the poor dashboard again.")

tabs = st.tabs([
    "Paper trading",
    "Open trades",
    "Scanner diagnostics",
    "Candidate funnel",
    "Candidate signals",
    "Trade lifecycle",
    "Adaptive edge",
    "Strategy settings",
    "Price movement",
    "Research outputs",
])

with tabs[0]:
    st.subheader("Paper-trade performance")

    curve = build_bank_curve(trades_prepared)
    if curve.empty:
        st.info("No closed paper trades yet, so there is no bank curve. The £100 bank will move once trades close.")
    else:
        st.line_chart(curve.set_index("closed_time_utc")["bank"], width="stretch")
        st.dataframe(curve.sort_values("closed_time_utc", ascending=False), width="stretch", hide_index=True)

    st.subheader("Trade outcome breakdown")
    outcomes = status_counts(trades_prepared, "actual_result")
    if outcomes.empty:
        st.info("No paper trade outcomes yet.")
    else:
        c1, c2 = st.columns([1, 2])
        with c1:
            st.dataframe(outcomes, width="stretch", hide_index=True)
        with c2:
            st.bar_chart(outcomes.set_index("actual_result"), width="stretch")

    st.subheader("All paper trades")
    if trades_prepared.empty:
        st.info("paper_trades table exists but currently has no rows.")
    else:
        result_filter = st.multiselect(
            "Result filter",
            sorted(trades_prepared["actual_result"].dropna().unique().tolist()),
            default=sorted(trades_prepared["actual_result"].dropna().unique().tolist()),
        )
        view = trades_prepared[trades_prepared["actual_result"].isin(result_filter)] if result_filter else trades_prepared.copy()
        cols = [
            "opened_time_utc", "closed_time_utc", "strategy_name", "edge_score", "actual_result",
            "event_name", "market_name", "runner_name", "entry_price", "target_exit_price",
            "stop_loss_price", "stake", "hedge_lay_stake", "expected_net_profit", "exit_price",
            "actual_net_profit", "realistic_result", "entry_match_status", "target_match_status", "notes"
        ]
        present = [c for c in cols if c in view.columns]
        st.dataframe(view[present].head(1000), width="stretch", hide_index=True)

with tabs[1]:
    st.subheader("Open paper trades")
    if trades_prepared.empty:
        st.info("No paper trades have been opened yet.")
    else:
        open_view = trades_prepared[trades_prepared["actual_result"].eq("OPEN")].copy()
        if open_view.empty:
            st.success("No open paper trades at the moment.")
        else:
            cols = [
                "opened_time_utc", "strategy_name", "edge_score", "event_name", "market_name", "runner_name",
                "entry_price", "target_exit_price", "stop_loss_price", "stake", "expected_net_profit",
                "entry_match_status", "target_match_status", "notes"
            ]
            present = [c for c in cols if c in open_view.columns]
            st.dataframe(open_view[present], width="stretch", hide_index=True)

    st.subheader("Recent closed trades")
    if trades_prepared.empty:
        st.info("No closed trades yet.")
    else:
        closed_view = trades_prepared[trades_prepared["actual_result"].ne("OPEN")].copy()
        if closed_view.empty:
            st.info("Trades may be open, but none have closed yet.")
        else:
            cols = [
                "opened_time_utc", "closed_time_utc", "actual_result", "event_name", "runner_name",
                "entry_price", "exit_price", "actual_net_profit", "expected_net_profit", "strategy_name"
            ]
            present = [c for c in cols if c in closed_view.columns]
            st.dataframe(closed_view[present].head(500), width="stretch", hide_index=True)

with tabs[2]:
    st.subheader("Scanner health and rejection intelligence")
    if scan_runs.empty:
        st.info("No scan runs logged yet.")
    else:
        latest_runs = scan_runs.copy()
        show_cols = [
            "scan_time_utc", "strategy_name", "adaptive_window", "adaptive_odds_band", "min_edge_score",
            "markets_found", "markets_booked", "runners_seen", "snapshots_saved", "candidates_found",
            "paper_trades_opened", "rejection_json"
        ]
        present = [c for c in show_cols if c in latest_runs.columns]
        st.dataframe(latest_runs[present].head(100), width="stretch", hide_index=True)

        recent = latest_runs.head(20).copy()
        for col in ["candidates_found", "paper_trades_opened", "runners_seen", "snapshots_saved"]:
            if col in recent.columns:
                recent[col] = pd.to_numeric(recent[col], errors="coerce").fillna(0)
        if {"scan_time_utc", "candidates_found", "paper_trades_opened"}.issubset(recent.columns):
            recent["scan_time_utc"] = pd.to_datetime(recent["scan_time_utc"], utc=True, errors="coerce")
            chart = recent.dropna(subset=["scan_time_utc"]).sort_values("scan_time_utc")
            if not chart.empty:
                st.line_chart(chart.set_index("scan_time_utc")[["candidates_found", "paper_trades_opened"]], width="stretch")

        st.subheader("Latest rejection breakdown")
        latest_rejection = {}
        if "rejection_json" in latest_runs.columns and not latest_runs.empty:
            try:
                latest_rejection = json.loads(str(latest_runs.iloc[0].get("rejection_json") or "{}"))
            except Exception:
                latest_rejection = {}
        if not latest_rejection and Path(REJECTION_FILE).exists():
            latest_rejection = load_json(REJECTION_FILE, {})

        if latest_rejection:
            rej = pd.DataFrame(sorted(latest_rejection.items(), key=lambda x: x[1], reverse=True), columns=["reason", "count"])
            total_rej = int(rej["count"].sum())
            st.write(f"Total rejected this scan: **{total_rej}**")
            st.dataframe(rej, width="stretch", hide_index=True)
            st.bar_chart(rej.set_index("reason"), width="stretch")

            if not scan_runs.empty and "runners_seen" in scan_runs.columns:
                runners_seen = int(pd.to_numeric(scan_runs.iloc[0].get("runners_seen"), errors="coerce") or 0)
                if runners_seen and total_rej >= runners_seen:
                    st.error(
                        "Every runner is being rejected before candidate creation. Loosen discovery settings or review the top rejection reason. "
                        "This is why paper trades are not appearing. The dashboard cannot display trades the scanner never creates. Annoying, but mathematically tidy."
                    )
        else:
            st.info("No rejection stats found.")

with tabs[3]:
    st.subheader("Candidate funnel - latest scan")
    st.write("This shows where runners are being blocked before they can become paper trades. It is the anti-mystery machine, a rare mercy.")

    if not funnel["runners_seen"]:
        st.info("No recent scan funnel data found yet.")
    else:
        funnel_rows = [
            {"stage": "Runners seen", "count": funnel["runners_seen"]},
            {"stage": "Rejected before candidate", "count": funnel["rejected"]},
            {"stage": "Candidates created", "count": funnel["candidates_found"]},
            {"stage": "Paper trades opened", "count": funnel["paper_trades_opened"]},
        ]
        funnel_df = pd.DataFrame(funnel_rows)
        st.dataframe(funnel_df, width="stretch", hide_index=True)
        st.bar_chart(funnel_df.set_index("stage"), width="stretch")

        st.subheader("Rejection reasons")
        if funnel["rejections"]:
            rej = pd.DataFrame(
                sorted(funnel["rejections"].items(), key=lambda x: x[1], reverse=True),
                columns=["reason", "count"],
            )
            rej["share_of_runners_%"] = (rej["count"] / max(funnel["runners_seen"], 1) * 100).round(1)
            rej["what_it_means"] = rej["reason"].apply(rejection_advice)
            st.dataframe(rej, width="stretch", hide_index=True)
            st.bar_chart(rej.set_index("reason")["count"], width="stretch")

            top = rej.iloc[0]
            st.warning(f"Top blocker: {top['reason']} ({int(top['count'])} runners). {top['what_it_means']}")
        else:
            st.info("No rejection JSON found for the latest scan.")

    st.subheader("Recent scan funnel history")
    if scan_runs.empty:
        st.info("No scan history yet.")
    else:
        history_rows = []
        for _, row in scan_runs.head(50).iterrows():
            r = parse_rejection_json(row.get("rejection_json", "{}"))
            runners = int(pd.to_numeric(row.get("runners_seen", 0), errors="coerce") or 0)
            cands = int(pd.to_numeric(row.get("candidates_found", 0), errors="coerce") or 0)
            trades_opened = int(pd.to_numeric(row.get("paper_trades_opened", 0), errors="coerce") or 0)
            top_reason = max(r.items(), key=lambda x: x[1])[0] if r else "none"
            history_rows.append({
                "scan_time_utc": row.get("scan_time_utc"),
                "runners_seen": runners,
                "rejected": sum(r.values()),
                "candidates_found": cands,
                "paper_trades_opened": trades_opened,
                "candidate_conversion_%": round((cands / runners * 100), 2) if runners else 0,
                "top_rejection": top_reason,
            })
        hist = pd.DataFrame(history_rows)
        st.dataframe(hist, width="stretch", hide_index=True)
        if not hist.empty:
            hist["scan_time_utc"] = pd.to_datetime(hist["scan_time_utc"], utc=True, errors="coerce")
            chart = hist.dropna(subset=["scan_time_utc"]).sort_values("scan_time_utc")
            if not chart.empty:
                st.line_chart(chart.set_index("scan_time_utc")[["candidates_found", "paper_trades_opened"]], width="stretch")

with tabs[4]:
    st.subheader("Accepted candidate signals")
    if candidates.empty:
        st.info("No accepted candidates yet. This is why there are no paper trades.")
    else:
        c_status = status_counts(candidates, "status")
        st.dataframe(c_status, width="stretch", hide_index=True)
        cols = [
            "scan_time_utc", "strategy_name", "adaptive_window", "adaptive_odds_band", "edge_score", "status",
            "event_name", "market_name", "runner_name", "minutes_to_start", "best_back", "best_lay",
            "price_direction", "momentum_ticks", "spread_ticks", "spread_percent", "total_matched",
            "projected_exit_price", "stop_loss_price", "net_if_hedged", "fill_score", "notes"
        ]
        present = [c for c in cols if c in candidates.columns]
        st.dataframe(candidates[present].head(1000), width="stretch", hide_index=True)


with tabs[5]:
    st.subheader("Trade lifecycle analysis")
    st.write("Run this after paper trades have been created. It analyses how trades behaved after entry without changing strategy logic.")

    if st.button("Run lifecycle analysis now"):
        import subprocess, sys
        result = subprocess.run([sys.executable, "trade_lifecycle_engine.py"], capture_output=True, text=True, check=False)
        if result.stdout:
            st.code(result.stdout)
        if result.stderr:
            st.error(result.stderr)
        st.cache_data.clear()
        st.rerun()

    if lifecycle_detail.empty:
        st.info("No trade_lifecycle_detail.csv found yet. Run: python trade_lifecycle_engine.py")
    else:
        l1, l2, l3, l4, l5 = st.columns(5)
        l1.metric("Lifecycle rows", len(lifecycle_detail))
        if "path_status" in lifecycle_detail.columns:
            l2.metric("Analysed paths", int((lifecycle_detail["path_status"] == "ANALYSED").sum()))
        else:
            l2.metric("Analysed paths", 0)
        l3.metric("Avg MFE ticks", round(lifecycle_detail.get("max_favourable_ticks", pd.Series(dtype=float)).mean(), 2))
        l4.metric("Avg MAE ticks", round(lifecycle_detail.get("max_adverse_ticks", pd.Series(dtype=float)).mean(), 2))
        if "first_hit" in lifecycle_detail.columns:
            l5.metric("Target-first", int((lifecycle_detail["first_hit"] == "TARGET_FIRST").sum()))
        else:
            l5.metric("Target-first", 0)

        if not lifecycle_summary.empty:
            st.subheader("Path type summary")
            st.dataframe(lifecycle_summary, width="stretch", hide_index=True)
            if {"path_type", "trades"}.issubset(lifecycle_summary.columns):
                st.bar_chart(lifecycle_summary.set_index("path_type")["trades"], width="stretch")

        st.subheader("Lifecycle examples")
        example_tabs = st.tabs(["Longest", "Fastest targets", "Biggest adverse", "Cleanest", "Drift traps"])
        base_cols = [
            "opened_time_utc", "closed_time_utc", "actual_result", "path_type", "first_hit",
            "duration_minutes", "time_to_target_minutes", "time_to_stop_minutes",
            "max_favourable_ticks", "max_adverse_ticks", "final_ticks", "event_name", "market_name",
            "runner_name", "entry_price", "exit_price", "actual_net_profit", "spread_change", "liquidity_change",
        ]
        present = [c for c in base_cols if c in lifecycle_detail.columns]
        with example_tabs[0]:
            view = lifecycle_detail.sort_values("duration_minutes", ascending=False, na_position="last") if "duration_minutes" in lifecycle_detail else lifecycle_detail
            st.dataframe(view[present].head(100), width="stretch", hide_index=True)
        with example_tabs[1]:
            if {"first_hit", "time_to_target_minutes"}.issubset(lifecycle_detail.columns):
                view = lifecycle_detail[(lifecycle_detail["first_hit"] == "TARGET_FIRST") & lifecycle_detail["time_to_target_minutes"].notna()].sort_values("time_to_target_minutes")
                st.dataframe(view[present].head(100), width="stretch", hide_index=True)
            else:
                st.info("No target timing data yet.")
        with example_tabs[2]:
            view = lifecycle_detail.sort_values("max_adverse_ticks", ascending=True, na_position="last") if "max_adverse_ticks" in lifecycle_detail else lifecycle_detail
            st.dataframe(view[present].head(100), width="stretch", hide_index=True)
        with example_tabs[3]:
            if "path_type" in lifecycle_detail:
                clean = lifecycle_detail[lifecycle_detail["path_type"].isin(["FAST_CLEAN_TARGET", "CLEAN_TARGET", "OPEN_CLEAN_FAVOURABLE", "TARGET_FIRST"])]
                st.dataframe(clean[present].head(100), width="stretch", hide_index=True)
            else:
                st.info("No clean path data yet.")
        with example_tabs[4]:
            if "path_type" in lifecycle_detail:
                traps = lifecycle_detail[lifecycle_detail["path_type"].astype(str).str.contains("DRIFT_TRAP|STOP_FIRST|ADVERSE", regex=True, na=False)]
                st.dataframe(traps[present].head(100), width="stretch", hide_index=True)
            else:
                st.info("No drift-trap data yet.")

with tabs[6]:
    st.subheader("Adaptive recommendation")
    if recommendation:
        r1, r2, r3 = st.columns(3)
        r1.metric("Best window", recommendation.get("best_window", "unknown"))
        r2.metric("Best odds band", recommendation.get("best_odds_band", "unknown"))
        r3.metric("Source", recommendation.get("generated_from", "unknown"))
        st.json(recommendation)
    else:
        st.warning("No strategy_recommendation.json found. Run temporal_edge_engine.py.")

    st.subheader("Live component weights")
    if component_weights:
        st.json(component_weights)
    else:
        st.info("No live_component_weights.json found yet.")

    st.subheader("Temporal edge summary")
    if Path(TEMPORAL_SUMMARY).exists():
        temporal = pd.read_csv(TEMPORAL_SUMMARY)
        st.dataframe(temporal, width="stretch", hide_index=True)
        if {"time_window", "pnl_total"}.issubset(temporal.columns):
            st.bar_chart(temporal.groupby("time_window")["pnl_total"].sum(), width="stretch")
    else:
        st.info("No temporal_edge_summary.csv found yet.")

with tabs[7]:
    st.subheader("Strategy settings")
    if not cfg.get("strategies"):
        st.warning("No strategies found in strategy_config.json.")
    else:
        names = list(cfg["strategies"].keys())
        current_index = names.index(active_strategy) if active_strategy in names else 0
        selected_strategy = st.selectbox("Choose active strategy", names, index=current_index)
        if selected_strategy != active_strategy:
            if st.button("Apply selected strategy", type="primary"):
                cfg["active_strategy"] = selected_strategy
                save_config(cfg)
                st.success(f"Active strategy changed to {selected_strategy}. Restart scanner or wait for next config reload.")
                st.cache_data.clear()
                st.rerun()

        st.dataframe(strategy_table(cfg), width="stretch", hide_index=True)
        st.subheader("Selected strategy raw settings")
        st.json(cfg.get("strategies", {}).get(selected_strategy, {}))

    st.warning("Strategy changes do not create trades by themselves. The scanner must be running and candidates must survive filters.")

with tabs[8]:
    st.subheader("Runner price movement")
    if snapshots.empty:
        st.info("No snapshots yet.")
    else:
        unique = snapshots.drop_duplicates(["market_id", "selection_id"], keep="first").copy()
        for col in ["event_name", "market_name", "runner_name"]:
            if col not in unique.columns:
                unique[col] = ""
        unique["label"] = unique["event_name"].fillna("") + " | " + unique["market_name"].fillna("") + " | " + unique["runner_name"].fillna("")
        selected = st.selectbox("Select runner", unique["label"].tolist())
        row = unique[unique["label"] == selected].iloc[0]
        hist = load_history(str(row["market_id"]), int(row["selection_id"]))
        if hist.empty:
            st.info("No price history for selected runner.")
        else:
            st.line_chart(hist.set_index("scan_time_utc")[["best_back", "best_lay"]], width="stretch")
            st.dataframe(hist, width="stretch", hide_index=True)

with tabs[9]:
    st.subheader("Research output status")
    outputs = [
        (QUALITY_CANDIDATES_CSV, "Quality candidates"),
        (VALIDATION_SUMMARY_CSV, "Outcome validation summary"),
        (TRADE_PATH_SUMMARY_CSV, "Trade path summary"),
        (TEMPORAL_SUMMARY, "Temporal edge summary"),
        (COMPONENT_WEIGHTS_JSON, "Live component weights"),
        (TRADE_LIFECYCLE_DETAIL_CSV, "Trade lifecycle detail"),
        (TRADE_LIFECYCLE_SUMMARY_CSV, "Trade lifecycle summary"),
    ]
    rows = []
    for file_name, label in outputs:
        p = Path(file_name)
        rows.append({
            "output": label,
            "file": file_name,
            "exists": p.exists(),
            "size_kb": round(p.stat().st_size / 1024, 1) if p.exists() else 0,
            "modified": pd.to_datetime(p.stat().st_mtime, unit="s") if p.exists() else None,
        })
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)

    if Path(VALIDATION_SUMMARY_CSV).exists():
        st.subheader("Latest outcome validation summary")
        st.dataframe(pd.read_csv(VALIDATION_SUMMARY_CSV), width="stretch", hide_index=True)
