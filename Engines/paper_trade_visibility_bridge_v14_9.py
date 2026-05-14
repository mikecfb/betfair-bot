from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import pandas as pd
import sys

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
DB_PATH = ROOT / "betfair_trading_lab.db"
EXPORTS = ROOT / "Exports"
EXPORTS.mkdir(exist_ok=True)

DETAIL_OUT = EXPORTS / "paper_trade_visibility_detail_v14_9.csv"
SUMMARY_OUT = EXPORTS / "paper_trade_visibility_summary_v14_9.csv"
STATUS_OUT = EXPORTS / "paper_trade_visibility_status_v14_9.json"

SIMULATION_SOURCES = [
    ("v14_6_adaptive_live", ROOT / "adaptive_live_paper_trades_v14_6.csv"),
    ("v14_8_execution_intelligence", ROOT / "adaptive_execution_detail_v14_8.csv"),
    ("v14_5_backtest", ROOT / "adaptive_paper_strategy_backtest_detail_v14_5.csv"),
]

# v15.0: use central schema normalisation when available, fall back safely otherwise.
try:
    from Engines.schema_registry_v15_0 import normalise_trade_visibility
except Exception:  # pragma: no cover - compatibility fallback
    normalise_trade_visibility = None


def _safe_read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def _series_or_default(df: pd.DataFrame, candidates, default="") -> pd.Series:
    for c in candidates:
        if c in df.columns:
            return df[c]
    return pd.Series([default] * len(df), index=df.index)


def _num(series, default=0.0):
    return pd.to_numeric(series, errors="coerce").fillna(default)


def _str(series, default=""):
    if isinstance(series, pd.Series):
        return series.fillna(default).astype(str)
    return pd.Series([series if series is not None else default], dtype=str)


def _load_db_paper_trades() -> pd.DataFrame:
    if not DB_PATH.exists():
        return pd.DataFrame()
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    try:
        if not _table_exists(conn, "paper_trades"):
            return pd.DataFrame()
        df = pd.read_sql_query("SELECT * FROM paper_trades", conn)
    finally:
        conn.close()
    if df.empty:
        return df

    if normalise_trade_visibility is not None:
        # preserve useful account-trade semantics through aliases
        df = df.copy()
        if "actual_net_profit" in df.columns and "profit" not in df.columns:
            df["profit"] = df["actual_net_profit"]
        if "actual_result" in df.columns and "result" not in df.columns:
            df["result"] = df["actual_result"]
        if "strategy_name" in df.columns and "strategy" not in df.columns:
            df["strategy"] = df["strategy_name"]
        return normalise_trade_visibility(df, "database_paper_trades", "LIVE_SCANNER_PAPER")

    out = pd.DataFrame(index=df.index)
    out["source"] = "database_paper_trades"
    out["mode"] = "LIVE_SCANNER_PAPER"
    out["opened_time_utc"] = _series_or_default(df, ["opened_time_utc"])
    out["closed_time_utc"] = _series_or_default(df, ["closed_time_utc"])
    out["strategy"] = _series_or_default(df, ["strategy_name"], "legacy_or_scanner").astype(str)
    out["event_name"] = _series_or_default(df, ["event_name"])
    out["market_name"] = _series_or_default(df, ["market_name"])
    out["runner_name"] = _series_or_default(df, ["runner_name"])
    out["entry_price"] = _num(_series_or_default(df, ["entry_price"], 0.0))
    out["exit_price"] = _num(_series_or_default(df, ["exit_price"], 0.0))
    out["stake"] = _num(_series_or_default(df, ["stake"], 0.0))
    out["profit"] = _num(_series_or_default(df, ["actual_net_profit", "profit"], 0.0))
    out["result"] = _series_or_default(df, ["actual_result", "result"], "UNKNOWN").astype(str)
    out["confidence_score"] = _num(_series_or_default(df, ["confidence_score"], 0.0))
    out["behavioural_archetype"] = _series_or_default(df, ["behavioural_archetype"])
    out["market_regime"] = _series_or_default(df, ["market_regime"])
    out["notes"] = _series_or_default(df, ["notes"])
    return out


def _normalise_simulation(source_name: str, df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()

    if normalise_trade_visibility is not None:
        return normalise_trade_visibility(df, source_name, "REPLAY_SIMULATED_PAPER")

    # Defensive fallback retained for older installs. No scalar .astype traps.
    out = pd.DataFrame(index=df.index)
    out["source"] = source_name
    out["mode"] = "REPLAY_SIMULATED_PAPER"
    out["opened_time_utc"] = _series_or_default(df, ["scan_time_utc", "opened_time_utc", "generated_utc"])
    out["closed_time_utc"] = _series_or_default(df, ["closed_time_utc"])
    out["strategy"] = _series_or_default(df, ["strategy", "policy", "execution_policy", "simulated_strategy", "decision"], source_name).astype(str)
    out["event_name"] = _series_or_default(df, ["event_name"])
    out["market_name"] = _series_or_default(df, ["market_name"])
    out["runner_name"] = _series_or_default(df, ["runner_name", "selection_name"])
    out["entry_price"] = _num(_series_or_default(df, ["entry_price", "best_back"], 0.0))
    out["exit_price"] = _num(_series_or_default(df, ["exit_price"], 0.0))
    out["stake"] = _num(_series_or_default(df, ["stake"], 10.0), 10.0)
    out["profit"] = _num(_series_or_default(df, ["profit", "simulated_profit", "profit_proxy", "net_profit", "expected_profit"], 0.0))
    out["result"] = _series_or_default(df, ["result", "simulated_result", "decision"], "SIMULATED").astype(str)
    out["confidence_score"] = _num(_series_or_default(df, ["confidence_score", "confidence"], 0.0))
    out["behavioural_archetype"] = _series_or_default(df, ["behavioural_archetype", "archetype"])
    out["market_regime"] = _series_or_default(df, ["market_regime", "regime"])
    out["notes"] = _series_or_default(df, ["notes"])
    return out


def build_visibility_outputs() -> Dict[str, str]:
    frames: List[pd.DataFrame] = []
    db = _load_db_paper_trades()
    if not db.empty:
        frames.append(db)
    for source_name, path in SIMULATION_SOURCES:
        raw = _safe_read_csv(path)
        norm = _normalise_simulation(source_name, raw)
        if not norm.empty:
            frames.append(norm)

    cols = ["source", "mode", "opened_time_utc", "closed_time_utc", "strategy", "event_name", "market_name", "runner_name",
            "entry_price", "exit_price", "stake", "profit", "result", "confidence_score", "behavioural_archetype", "market_regime", "notes"]
    detail = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=cols)
    if not detail.empty:
        for col in cols:
            if col not in detail.columns:
                detail[col] = "" if col not in ["entry_price", "exit_price", "stake", "profit", "confidence_score"] else 0.0
        detail = detail[cols]
        detail["profit"] = pd.to_numeric(detail["profit"], errors="coerce").fillna(0)
        detail["stake"] = pd.to_numeric(detail["stake"], errors="coerce").fillna(0)
        detail["is_closed_or_simulated"] = ~detail["result"].astype(str).str.upper().isin(["OPEN", ""])

    summary_rows = []
    if not detail.empty:
        for (source, mode, strategy), g in detail.groupby(["source", "mode", "strategy"], dropna=False):
            profit = float(g["profit"].sum())
            stake = float(g["stake"].sum()) if "stake" in g else 0.0
            wins = int((g["profit"] > 0).sum())
            losses = int((g["profit"] < 0).sum())
            trades = int(len(g))
            summary_rows.append({
                "source": source,
                "mode": mode,
                "strategy": strategy,
                "trades": trades,
                "wins": wins,
                "losses": losses,
                "profit": round(profit, 2),
                "roi_percent": round((profit / stake * 100), 2) if stake else 0.0,
                "hit_rate_percent": round((wins / trades * 100), 1) if trades else 0.0,
                "avg_confidence": round(pd.to_numeric(g.get("confidence_score", pd.Series(dtype=float)), errors="coerce").mean(), 2) if "confidence_score" in g else None,
            })
    summary = pd.DataFrame(summary_rows)

    detail.to_csv(DETAIL_OUT, index=False)
    summary.to_csv(SUMMARY_OUT, index=False)
    status = {
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "db_exists": DB_PATH.exists(),
        "detail_rows": int(len(detail)),
        "summary_rows": int(len(summary)),
        "sources_found": sorted(detail["source"].dropna().unique().tolist()) if not detail.empty else [],
        "schema_registry_active": normalise_trade_visibility is not None,
        "finding": "Database paper trades and adaptive replay-simulated paper trades are visible in one place. It does not place bets.",
    }
    STATUS_OUT.write_text(json.dumps(status, indent=2), encoding="utf-8")
    return {"detail": str(DETAIL_OUT), "summary": str(SUMMARY_OUT), "status": str(STATUS_OUT)}


if __name__ == "__main__":
    print(json.dumps(build_visibility_outputs(), indent=2))
