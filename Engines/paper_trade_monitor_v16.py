from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Optional

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
EXPORTS.mkdir(exist_ok=True)
DB_PATH = ROOT / "betfair_trading_lab.db"

OPEN_OUT = EXPORTS / "paper_trades_open_v16.csv"
CLOSED_OUT = EXPORTS / "paper_trades_closed_v16.csv"
SUMMARY_OUT = EXPORTS / "paper_trades_summary_v16.csv"
STATUS_OUT = EXPORTS / "paper_trades_status_v16.json"

SOURCE_FILES = [
    ("visibility_detail", EXPORTS / "paper_trade_visibility_detail_v14_9.csv"),
    ("adaptive_live_v14_6", ROOT / "adaptive_live_paper_trades_v14_6.csv"),
    ("execution_v14_8", ROOT / "adaptive_execution_detail_v14_8.csv"),
    ("backtest_v14_5", ROOT / "adaptive_paper_strategy_backtest_detail_v14_5.csv"),
]


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def load_db_paper() -> pd.DataFrame:
    if not DB_PATH.exists():
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
        try:
            if not table_exists(conn, "paper_trades"):
                return pd.DataFrame()
            return pd.read_sql_query("SELECT * FROM paper_trades", conn)
        finally:
            conn.close()
    except Exception:
        return pd.DataFrame()


def first_col(df: pd.DataFrame, names: List[str], default=None):
    for n in names:
        if n in df.columns:
            return df[n]
    return default


def normalise(source: str, df: pd.DataFrame, mode_default: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    out = pd.DataFrame()
    out["source"] = source
    out["mode"] = first_col(df, ["mode"], mode_default)
    out["trade_id"] = first_col(df, ["trade_id", "id", "paper_trade_id"], "")
    out["opened_time_utc"] = first_col(df, ["opened_time_utc", "open_time_utc", "scan_time_utc", "generated_utc"], "")
    out["closed_time_utc"] = first_col(df, ["closed_time_utc", "close_time_utc", "exit_time_utc"], "")
    out["market_start_time_utc"] = first_col(df, ["market_start_time_utc", "race_start_time_utc", "start_time_utc", "market_time", "event_start_time"], "")
    out["event_name"] = first_col(df, ["event_name", "venue", "course"], "")
    out["market_name"] = first_col(df, ["market_name", "race_name"], "")
    out["runner_name"] = first_col(df, ["runner_name", "selection_name", "horse", "horse_name"], "")
    out["side"] = first_col(df, ["side", "bet_side", "direction", "trade_type"], "BACK")
    out["strategy"] = first_col(df, ["strategy", "policy", "execution_policy", "strategy_name"], source)
    out["entry_price"] = pd.to_numeric(first_col(df, ["entry_price", "entry_odds", "best_back", "back_price"], pd.Series(dtype=float)), errors="coerce")
    out["current_price"] = pd.to_numeric(first_col(df, ["current_price", "latest_price", "last_price", "exit_price"], pd.Series(dtype=float)), errors="coerce")
    out["exit_price"] = pd.to_numeric(first_col(df, ["exit_price", "close_price", "exit_odds"], pd.Series(dtype=float)), errors="coerce")
    out["stake"] = pd.to_numeric(first_col(df, ["stake", "paper_stake"], pd.Series([10.0] * len(df))), errors="coerce").fillna(10.0)
    profit_source = first_col(df, ["profit", "actual_net_profit", "simulated_profit", "profit_proxy", "net_profit", "expected_profit"], pd.Series([0.0] * len(df)))
    out["profit"] = pd.to_numeric(profit_source, errors="coerce").fillna(0.0)
    result_source = first_col(df, ["result", "actual_result", "simulated_result", "decision", "status"], pd.Series(["SIMULATED"] * len(df)))
    out["result"] = result_source.astype(str)
    out["confidence_score"] = pd.to_numeric(first_col(df, ["confidence_score", "confidence"], pd.Series(dtype=float)), errors="coerce")
    out["behavioural_archetype"] = first_col(df, ["behavioural_archetype", "archetype"], "")
    out["market_regime"] = first_col(df, ["market_regime", "regime"], "")
    out["closed_reason"] = first_col(df, ["closed_reason", "exit_reason", "reason", "decision_reason"], "")
    out["notes"] = first_col(df, ["notes"], "")
    return out


def add_time_left(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    start = pd.to_datetime(out.get("market_start_time_utc", ""), errors="coerce", utc=True)
    now = pd.Timestamp.now(tz="UTC")
    mins = (start - now).dt.total_seconds() / 60
    out["minutes_to_race"] = mins.round(1)
    def fmt(x):
        if pd.isna(x):
            return "unknown"
        if x < -5:
            return "started"
        if x < 0:
            return "due now"
        h = int(x // 60)
        m = int(x % 60)
        return f"{h}h {m}m" if h else f"{m}m"
    out["time_left"] = out["minutes_to_race"].apply(fmt)
    return out


def estimate_open_profit(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    cur = out["current_price"].fillna(out["exit_price"])
    ent = out["entry_price"]
    stake = out["stake"].fillna(0)
    side = out["side"].astype(str).str.upper()
    back_profit = ((ent - cur) / cur) * stake
    lay_profit = ((cur - ent) / cur) * stake
    out["unrealised_profit_estimate"] = back_profit.where(side != "LAY", lay_profit).fillna(0).round(2)
    return out


def build_monitor_outputs() -> Dict[str, str]:
    frames = []
    db = load_db_paper()
    if not db.empty:
        frames.append(normalise("database_paper_trades", db, "LIVE_SCANNER_PAPER"))
    for source, path in SOURCE_FILES:
        raw = read_csv(path)
        if not raw.empty:
            frames.append(normalise(source, raw, "REPLAY_SIMULATED_PAPER"))
    detail = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

    if detail.empty:
        open_df = pd.DataFrame()
        closed_df = pd.DataFrame()
    else:
        detail = add_time_left(detail)
        detail = estimate_open_profit(detail)
        result_upper = detail["result"].astype(str).str.upper()
        mode_upper = detail["mode"].astype(str).str.upper()
        open_mask = (mode_upper.eq("LIVE_SCANNER_PAPER") & result_upper.isin(["OPEN", "", "PENDING"]))
        # Simulated rows are historical/replay evidence, so treat them as closed/evaluated evidence.
        open_df = detail[open_mask].copy()
        closed_df = detail[~open_mask].copy()

    open_cols = [
        "opened_time_utc", "time_left", "event_name", "market_name", "runner_name", "side", "strategy", "entry_price", "current_price", "stake", "unrealised_profit_estimate", "confidence_score", "behavioural_archetype", "market_regime", "source"
    ]
    closed_cols = [
        "closed_time_utc", "event_name", "market_name", "runner_name", "side", "strategy", "entry_price", "exit_price", "stake", "profit", "result", "closed_reason", "confidence_score", "behavioural_archetype", "market_regime", "source"
    ]
    for col in open_cols:
        if col not in open_df.columns:
            open_df[col] = ""
    for col in closed_cols:
        if col not in closed_df.columns:
            closed_df[col] = ""

    open_df[open_cols].to_csv(OPEN_OUT, index=False)
    closed_df[closed_cols].to_csv(CLOSED_OUT, index=False)

    summary_rows = []
    if not closed_df.empty:
        for (mode, strategy), g in closed_df.groupby(["mode", "strategy"], dropna=False):
            trades = len(g)
            profit = float(pd.to_numeric(g["profit"], errors="coerce").fillna(0).sum())
            stake = float(pd.to_numeric(g["stake"], errors="coerce").fillna(0).sum())
            wins = int((pd.to_numeric(g["profit"], errors="coerce").fillna(0) > 0).sum())
            summary_rows.append({
                "mode": mode,
                "strategy": strategy,
                "closed_or_simulated_trades": trades,
                "wins": wins,
                "losses": int((pd.to_numeric(g["profit"], errors="coerce").fillna(0) < 0).sum()),
                "profit": round(profit, 2),
                "roi_percent": round(profit / stake * 100, 2) if stake else 0.0,
                "hit_rate_percent": round(wins / trades * 100, 1) if trades else 0,
                "avg_confidence": round(pd.to_numeric(g["confidence_score"], errors="coerce").mean(), 2),
            })
    summary = pd.DataFrame(summary_rows)
    summary.to_csv(SUMMARY_OUT, index=False)

    status = {
        "generated_utc": now_utc(),
        "db_exists": DB_PATH.exists(),
        "open_trade_rows": int(len(open_df)),
        "closed_trade_rows": int(len(closed_df)),
        "summary_rows": int(len(summary)),
        "finding": "Open live scanner paper trades and closed/replay simulated trades are separated for dashboard display. No bets are placed.",
    }
    STATUS_OUT.write_text(json.dumps(status, indent=2), encoding="utf-8")
    return {"open": str(OPEN_OUT), "closed": str(CLOSED_OUT), "summary": str(SUMMARY_OUT), "status": str(STATUS_OUT)}


if __name__ == "__main__":
    print(json.dumps(build_monitor_outputs(), indent=2))
