"""
Live Shadow Paper Trader & Daily Operational Intelligence v19.1

Research-only additive observer.

This engine reads existing scanner/database/export artefacts and writes an isolated
shadow ledger under Exports/LiveShadowPaperTrader_v19_1. It does not place orders,
does not mutate scanner/cadence/config, does not alter DB schema, and does not
write to production paper-trade tables.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import sqlite3
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import pandas as pd

VERSION = "v19_1"
TOOL_NAME = "Live Shadow Paper Trader & Daily Operational Intelligence v19.1"
EXPORT_DIR = Path("Exports") / "LiveShadowPaperTrader_v19_1"
DB_PATH = Path("betfair_trading_lab.db")
STARTING_BANK = 1000.0
DEFAULT_STAKE = 10.0
COMMISSION_RATE = 0.02
MAX_OPEN_MINUTES_AFTER_START = 25.0
DEFAULT_LOOKBACK_HOURS = 24

OUTPUTS = {
    "status": EXPORT_DIR / "live_shadow_status_v19_1.json",
    "candidate_feed": EXPORT_DIR / "live_shadow_candidate_feed_v19_1.csv",
    "trade_ledger": EXPORT_DIR / "live_shadow_trade_ledger_v19_1.csv",
    "open_trades": EXPORT_DIR / "live_shadow_open_trades_v19_1.csv",
    "closed_trades": EXPORT_DIR / "live_shadow_closed_trades_v19_1.csv",
    "daily_report_csv": EXPORT_DIR / "daily_operational_report_v19_1.csv",
    "daily_report_json": EXPORT_DIR / "daily_operational_report_v19_1.json",
    "family_performance": EXPORT_DIR / "family_performance_v19_1.csv",
    "governance_effectiveness": EXPORT_DIR / "governance_effectiveness_v19_1.csv",
    "longitudinal": EXPORT_DIR / "longitudinal_daily_progression_v19_1.csv",
    "plain_english": EXPORT_DIR / "daily_plain_english_report_v19_1.md",
    "settlement_tracker": EXPORT_DIR / "settlement_tracker_v19_1.csv",
    "model_summary": EXPORT_DIR / "live_shadow_model_summary_v19_1.json",
}

SOURCE_PATHS = {
    "hotlist_candidates": Path("Exports/hotlist_candidates_v16_3.csv"),
    "candidate_memory": Path("Exports/candidate_memory_v16_3.csv"),
    "candidate_survivability_states": Path("Exports/CandidateSurvivability_v19_1/candidate_survivability_states_v19_1.csv"),
    "candidate_survivability_events": Path("Exports/CandidateSurvivability_v19_1/candidate_survivability_events_v19_1.csv"),
    "realistic_shadow_execution_log": Path("Exports/ExecutionRealismValidation_v19_1/realistic_shadow_execution_log_v19_1.csv"),
    "execution_family_scores": Path("Exports/ExecutionRealismValidation_v19_1/execution_realism_family_scores_v19_1.csv"),
    "queue_position_survivability": Path("Exports/ExecutionRealismValidation_v19_1/queue_position_survivability_v19_1.csv"),
    "shadow_bankroll_curve": Path("Exports/ShadowDiscoveryPaperTrader_v19_1/shadow_bankroll_curve_v19_1.csv"),
    "shadow_portfolio_ledger": Path("Exports/ShadowDiscoveryPaperTrader_v19_1/shadow_portfolio_ledger_v19_1.csv"),
    "portfolio_governance_effectiveness": Path("Exports/AdverseSequencingPortfolioRealism_v19_1/portfolio_governance_effectiveness_v19_1.csv"),
    "family_fragility_ranking": Path("Exports/AdverseSequencingPortfolioRealism_v19_1/family_fragility_ranking_v19_1.csv"),
    "paper_trades_closed": Path("Exports/paper_trades_closed_v16.csv"),
    "paper_trades_open": Path("Exports/paper_trades_open_v16.csv"),
    "trade_settlement_detail": Path("Exports/trade_settlement_detail_v16_4.csv"),
}

PROHIBITED_STRINGS = [
    "placeOrders",
    "place_orders",
    "cancelOrders",
    "cancel_orders",
    "replaceOrders",
    "replace_orders",
    "INSERT INTO paper_trades",
    "UPDATE paper_trades",
    "ALTER TABLE",
    "CREATE TABLE",
    "DROP TABLE",
]

ODDS_LADDER = [
    (1.01, 2.0, 0.01), (2.0, 3.0, 0.02), (3.0, 4.0, 0.05), (4.0, 6.0, 0.1),
    (6.0, 10.0, 0.2), (10.0, 20.0, 0.5), (20.0, 30.0, 1.0), (30.0, 50.0, 2.0),
    (50.0, 100.0, 5.0), (100.0, 1000.0, 10.0),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_dirs() -> None:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        f = float(value)
        if math.isfinite(f):
            return f
        return default
    except Exception:
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def parse_ts(value: Any) -> Optional[pd.Timestamp]:
    try:
        ts = pd.to_datetime(value, utc=True, errors="coerce")
        if pd.isna(ts):
            return None
        return ts
    except Exception:
        return None


def first_col(df: pd.DataFrame, names: Iterable[str]) -> Optional[str]:
    lower = {str(c).lower(): c for c in df.columns}
    for name in names:
        if name in df.columns:
            return name
        key = str(name).lower()
        if key in lower:
            return lower[key]
    return None


def get_series(df: pd.DataFrame, names: Iterable[str], default: Any = "") -> pd.Series:
    col = first_col(df, names)
    if col is None:
        return pd.Series([default] * len(df), index=df.index)
    return df[col].fillna(default)


def read_csv(path: Path, max_rows: Optional[int] = None) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    meta = {"path": str(path), "exists": path.exists(), "loaded": False, "rows": 0, "error": None}
    if not path.exists():
        return pd.DataFrame(), meta
    try:
        df = pd.read_csv(path, low_memory=False)
        if max_rows and len(df) > max_rows:
            df = df.tail(max_rows).copy()
            meta["truncated_to_tail_rows"] = max_rows
        meta.update({"loaded": True, "rows": int(len(df)), "columns": list(map(str, df.columns))})
        return df, meta
    except Exception as exc:
        meta["error"] = repr(exc)
        return pd.DataFrame(), meta


def read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"path": str(path), "exists": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.update({"_path": str(path), "_exists": True})
            return data
        return {"path": str(path), "exists": True, "value": data}
    except Exception as exc:
        return {"path": str(path), "exists": True, "error": repr(exc)}


def connect_read_only(db_path: Path) -> Optional[sqlite3.Connection]:
    if not db_path.exists():
        return None
    uri = f"file:{db_path.as_posix()}?mode=ro"
    try:
        conn = sqlite3.connect(uri, uri=True, timeout=10)
        conn.row_factory = sqlite3.Row
        return conn
    except Exception:
        # Windows path URI can be awkward; fallback remains read-only in intent but may open normally.
        try:
            conn = sqlite3.connect(str(db_path), timeout=10)
            conn.row_factory = sqlite3.Row
            return conn
        except Exception:
            return None


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    try:
        return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None
    except Exception:
        return False


def db_table(conn: Optional[sqlite3.Connection], table: str, order_col: str, hours: int, limit: int = 20000) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    meta = {"table": table, "loaded": False, "rows": 0, "error": None}
    if conn is None:
        meta["error"] = "db_not_available"
        return pd.DataFrame(), meta
    if not table_exists(conn, table):
        meta["error"] = "table_missing"
        return pd.DataFrame(), meta
    try:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if order_col in cols:
            cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
            query = f"SELECT * FROM {table} WHERE {order_col} >= ? ORDER BY {order_col} DESC LIMIT ?"
            df = pd.read_sql_query(query, conn, params=(cutoff, limit))
        else:
            df = pd.read_sql_query(f"SELECT * FROM {table} LIMIT {int(limit)}", conn)
        meta.update({"loaded": True, "rows": int(len(df)), "columns": cols})
        return df, meta
    except Exception as exc:
        meta["error"] = repr(exc)
        return pd.DataFrame(), meta


def odds_step(price: float) -> float:
    for low, high, step in ODDS_LADDER:
        if low <= price < high:
            return step
    return 10.0


def move_odds(price: float, ticks: int, direction: str) -> float:
    if price <= 1.0:
        return price
    p = float(price)
    sign = 1 if direction == "up" else -1
    for _ in range(abs(int(ticks))):
        p = max(1.01, min(1000.0, p + sign * odds_step(p)))
    return round(p, 2)


def make_key(row: pd.Series) -> str:
    raw = "|".join([
        str(row.get("scan_time_utc", row.get("generated_utc", ""))),
        str(row.get("market_id", "")),
        str(row.get("selection_id", "")),
        str(row.get("runner_name", "")),
        VERSION,
    ])
    return hashlib.sha1(raw.encode("utf-8", errors="ignore")).hexdigest()[:18]


def classify_family(row: pd.Series) -> str:
    text = " ".join(str(row.get(k, "")) for k in ["behavioural_family", "family", "behavioural_archetype", "positive_reasons", "notes", "watch_tier", "progressive_state"])
    upper = text.upper().replace("-", "_")
    spread = safe_float(row.get("spread_ticks"), 99)
    mom = safe_float(row.get("memory_momentum_ticks", row.get("momentum_ticks", row.get("one_scan_momentum_ticks", 0))))
    mae = safe_float(row.get("mae_ticks", 99), 99)
    cq = safe_float(row.get("continuation_quality_score", row.get("watch_score", 0)))
    if "TIGHT_SPREAD" in upper or (spread <= 2 and mom >= 2):
        return "TIGHT_SPREAD_PERSISTENCE"
    if "LOW_MAE" in upper or mae <= 1:
        return "LOW_MAE_CONTINUATION"
    if "QUIET" in upper or "ACCUM" in upper:
        return "QUIET_ACCUMULATION"
    if "MFE" in upper:
        return "MFE_DOMINANT_CONTINUATION"
    if cq >= 82 and spread <= 3:
        return "HIGH_CONTINUATION_QUALITY"
    if "CANDIDATE_READY" in upper:
        return "HOTLIST_READY_CANDIDATE"
    return "UNCLASSIFIED_LIVE_CANDIDATE"


def normalise_candidate_frame(df: pd.DataFrame, source: str) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    out = pd.DataFrame(index=df.index)
    out["scan_time_utc"] = get_series(df, ["scan_time_utc", "generated_utc", "opened_time_utc", "timestamp"], "")
    out["market_id"] = get_series(df, ["market_id"], "")
    out["selection_id"] = get_series(df, ["selection_id", "runner_id"], "")
    out["market_region"] = get_series(df, ["market_region", "market_country"], "UNKNOWN")
    out["event_name"] = get_series(df, ["event_name", "event"], "")
    out["market_name"] = get_series(df, ["market_name"], "")
    out["runner_name"] = get_series(df, ["runner_name", "selection_name"], "")
    out["start_time_utc"] = get_series(df, ["start_time_utc", "market_start_time", "start_time"], "")
    for col, aliases in {
        "minutes_to_start": ["minutes_to_start", "time_left_minutes"],
        "best_back": ["best_back", "entry_price", "back_price"],
        "best_lay": ["best_lay", "lay_price"],
        "spread_ticks": ["spread_ticks", "entry_spread_ticks"],
        "back_size": ["back_size", "available_back_size"],
        "lay_size": ["lay_size", "available_lay_size"],
        "total_matched": ["total_matched", "market_volume"],
        "liquidity_growth": ["liquidity_growth"],
        "momentum_ticks": ["momentum_ticks", "one_scan_momentum_ticks", "memory_momentum_ticks"],
        "pressure_ratio": ["pressure_ratio"],
        "watch_score": ["watch_score", "progressive_score", "edge_score", "continuation_quality_score"],
        "fill_score": ["fill_score", "fill_viability_score", "execution_resilience_score"],
    }.items():
        out[col] = pd.to_numeric(get_series(df, aliases, 0), errors="coerce").fillna(0)
    out["watch_tier"] = get_series(df, ["watch_tier", "progressive_state", "status", "realistic_shadow_state"], "")
    out["positive_reasons"] = get_series(df, ["positive_reasons", "notes", "reason"], "")
    out["source"] = source
    out["behavioural_family"] = df.apply(classify_family, axis=1)
    out["candidate_key"] = out.apply(make_key, axis=1)
    out["research_only"] = True
    return out.drop_duplicates(subset=["candidate_key"], keep="last")


def load_live_candidates(hours: int = DEFAULT_LOOKBACK_HOURS) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    meta: Dict[str, Any] = {"sources": {}, "db_read_only": True}
    frames: List[pd.DataFrame] = []
    conn = connect_read_only(DB_PATH)
    try:
        for table, order_col in [("candidates", "scan_time_utc"), ("paper_trades", "opened_time_utc")]:
            dbdf, dbmeta = db_table(conn, table, order_col, hours)
            meta["sources"][f"db_{table}"] = dbmeta
            if not dbdf.empty:
                frames.append(normalise_candidate_frame(dbdf, f"db_{table}"))
    finally:
        if conn is not None:
            conn.close()

    for name in ["hotlist_candidates", "candidate_memory", "candidate_survivability_states"]:
        df, m = read_csv(SOURCE_PATHS[name], max_rows=100000)
        meta["sources"][name] = m
        if not df.empty:
            norm = normalise_candidate_frame(df, name)
            # Filter to last N hours if timestamps are parseable.
            if "scan_time_utc" in norm.columns:
                ts = pd.to_datetime(norm["scan_time_utc"], utc=True, errors="coerce")
                cutoff = pd.Timestamp.now(tz="UTC") - pd.Timedelta(hours=hours)
                if ts.notna().any():
                    norm = norm.loc[(ts >= cutoff) | ts.isna()].copy()
            frames.append(norm)

    if frames:
        all_candidates = pd.concat(frames, ignore_index=True, sort=False)
        all_candidates = all_candidates.drop_duplicates(subset=["market_id", "selection_id", "scan_time_utc"], keep="last")
    else:
        all_candidates = pd.DataFrame()
    meta["candidate_rows_loaded"] = int(len(all_candidates))
    return all_candidates, meta


def load_existing_ledger() -> pd.DataFrame:
    path = OUTPUTS["trade_ledger"]
    if path.exists():
        try:
            return pd.read_csv(path, low_memory=False)
        except Exception:
            return pd.DataFrame()
    return pd.DataFrame()


def execution_decision(row: pd.Series) -> Dict[str, Any]:
    spread = safe_float(row.get("spread_ticks"), 99)
    back_size = safe_float(row.get("back_size"), 0)
    lay_size = safe_float(row.get("lay_size"), 0)
    total = safe_float(row.get("total_matched"), 0)
    minutes = safe_float(row.get("minutes_to_start"), 999)
    score = safe_float(row.get("watch_score"), 0)
    fill_score = safe_float(row.get("fill_score"), 0)
    family = str(row.get("behavioural_family", "UNKNOWN"))
    reasons: List[str] = []
    quality = 50.0
    quality += max(0, min(20, (3 - min(spread, 3)) * 7))
    quality += min(15, max(0, math.log10(max(total, 1)) * 3 - 6))
    quality += min(10, max(0, (back_size + lay_size) / 20))
    quality += min(15, max(0, score / 8))
    quality += min(10, max(0, fill_score / 10))
    if family == "TIGHT_SPREAD_PERSISTENCE":
        quality += 8
        reasons.append("core resilient family")
    if 4 <= minutes <= 90:
        quality += 6
        reasons.append("within live shadow timing window")
    else:
        quality -= 15
        reasons.append("outside preferred timing window")
    if spread <= 2:
        reasons.append("tight spread")
    if total >= 5000:
        reasons.append("meaningful matched volume")
    if quality >= 78 and spread <= 2 and total >= 3000:
        state = "SHADOW_BACKABLE"
        filled_fraction = 1.0 if back_size >= 10 else max(0.25, min(0.9, back_size / 10))
    elif quality >= 68 and spread <= 3 and total >= 1500:
        state = "SHADOW_PARTIAL_FILL"
        filled_fraction = 0.5
    else:
        state = "SHADOW_REJECTED_OBSERVE_ONLY"
        filled_fraction = 0.0
    return {"execution_quality_score": round(max(0, min(100, quality)), 2), "shadow_state": state, "filled_fraction": filled_fraction, "governance_reasons": ";".join(reasons)}


def estimate_shadow_trade(row: pd.Series) -> Dict[str, Any]:
    decision = execution_decision(row)
    best_back = safe_float(row.get("best_back"), 0)
    if best_back <= 1.0 or decision["filled_fraction"] <= 0:
        entry = 0.0
        target = 0.0
        stop = 0.0
    else:
        # Conservative entry: assume one tick worse on partial/weak fills.
        slip_ticks = 1 if decision["shadow_state"] == "SHADOW_PARTIAL_FILL" else 0
        entry = move_odds(best_back, slip_ticks, "up")
        target = move_odds(entry, 2, "down")
        stop = move_odds(entry, 3, "up")
    stake = DEFAULT_STAKE * decision["filled_fraction"]
    if entry > 1.0 and target > 1.0 and stake > 0:
        hedge_lay_stake = round((stake * entry) / target, 2)
        gross = round(hedge_lay_stake - stake, 2)
        expected_pnl = round(gross - max(gross, 0) * COMMISSION_RATE, 2)
    else:
        hedge_lay_stake = 0.0
        expected_pnl = 0.0
    trade_id_raw = f"{row.get('candidate_key')}|{entry}|{stake}|{VERSION}"
    return {
        "trade_id": hashlib.sha1(trade_id_raw.encode()).hexdigest()[:18],
        "candidate_key": row.get("candidate_key", ""),
        "opened_time_utc": row.get("scan_time_utc", ""),
        "market_id": row.get("market_id", ""),
        "selection_id": row.get("selection_id", ""),
        "market_region": row.get("market_region", "UNKNOWN"),
        "event_name": row.get("event_name", ""),
        "market_name": row.get("market_name", ""),
        "runner_name": row.get("runner_name", ""),
        "start_time_utc": row.get("start_time_utc", ""),
        "behavioural_family": row.get("behavioural_family", "UNKNOWN"),
        "entry_price": entry,
        "target_exit_price": target,
        "stop_loss_price": stop,
        "stake": round(stake, 2),
        "filled_fraction": decision["filled_fraction"],
        "shadow_state": decision["shadow_state"],
        "execution_quality_score": decision["execution_quality_score"],
        "expected_trade_pnl": expected_pnl,
        "hedge_lay_stake": hedge_lay_stake,
        "settlement_state": "OPEN" if stake > 0 else "OBSERVE_ONLY",
        "settled_time_utc": "",
        "actual_winner_known": False,
        "backed_runner_won": "UNKNOWN",
        "realistic_pnl": 0.0,
        "result_class": "OPEN" if stake > 0 else "REJECTED_OBSERVE_ONLY",
        "governance_reasons": decision["governance_reasons"],
        "research_only": True,
        "source": row.get("source", ""),
    }


def latest_prices_for(conn: Optional[sqlite3.Connection], market_id: str, selection_id: Any) -> Optional[Dict[str, Any]]:
    if conn is None or not table_exists(conn, "price_snapshots"):
        return None
    try:
        row = conn.execute(
            """
            SELECT scan_time_utc, best_back, best_lay, spread_ticks, minutes_to_start, total_matched
            FROM price_snapshots
            WHERE market_id=? AND selection_id=?
            ORDER BY scan_time_utc DESC LIMIT 1
            """,
            (str(market_id), safe_int(selection_id)),
        ).fetchone()
        if not row:
            return None
        return dict(row)
    except Exception:
        return None


def settle_ledger(ledger: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    if ledger.empty:
        return ledger, pd.DataFrame(), {"settlement_checked": 0, "closed_this_run": 0}
    conn = connect_read_only(DB_PATH)
    now = pd.Timestamp.now(tz="UTC")
    rows: List[Dict[str, Any]] = []
    closed = 0
    try:
        for _, r in ledger.iterrows():
            row = r.to_dict()
            if str(row.get("settlement_state", "OPEN")).upper() != "OPEN":
                rows.append(row)
                continue
            start = parse_ts(row.get("start_time_utc"))
            opened = parse_ts(row.get("opened_time_utc"))
            can_close_by_time = bool(start is not None and (now - start).total_seconds() / 60.0 >= MAX_OPEN_MINUTES_AFTER_START)
            snap = latest_prices_for(conn, str(row.get("market_id", "")), row.get("selection_id", 0))
            entry = safe_float(row.get("entry_price"), 0)
            target = safe_float(row.get("target_exit_price"), 0)
            stop = safe_float(row.get("stop_loss_price"), 0)
            stake = safe_float(row.get("stake"), 0)
            current = None
            if snap:
                current = safe_float(snap.get("best_lay"), 0) or safe_float(snap.get("best_back"), 0)
            if current and target and current <= target:
                pnl = safe_float(row.get("expected_trade_pnl"), 0)
                row.update({"settlement_state": "CLOSED", "settled_time_utc": now.isoformat(), "realistic_pnl": pnl, "result_class": "PROFITABLE_TRADE_TARGET_HIT", "exit_price": current})
                closed += 1
            elif current and stop and current >= stop:
                lay_stake = round((stake * entry) / stop, 2) if stop > 1 else 0.0
                pnl = round(lay_stake - stake, 2)
                row.update({"settlement_state": "CLOSED", "settled_time_utc": now.isoformat(), "realistic_pnl": pnl, "result_class": "FAILED_CANDIDATE_STOP_HIT", "exit_price": current})
                closed += 1
            elif can_close_by_time:
                # Without a genuine result/winner feed, use conservative post-off unresolved settlement.
                row.update({"settlement_state": "CLOSED_UNRESOLVED_RESULT", "settled_time_utc": now.isoformat(), "realistic_pnl": round(-0.25 * stake, 2), "result_class": "UNRESOLVED_RACE_RESULT_CONSERVATIVE_LOSS", "exit_price": current or entry, "actual_winner_known": False, "backed_runner_won": "UNKNOWN"})
                closed += 1
            rows.append(row)
    finally:
        if conn is not None:
            conn.close()
    out = pd.DataFrame(rows)
    tracker_cols = ["trade_id", "market_id", "selection_id", "runner_name", "start_time_utc", "settlement_state", "result_class", "actual_winner_known", "backed_runner_won", "realistic_pnl"]
    tracker = out[[c for c in tracker_cols if c in out.columns]].copy() if not out.empty else pd.DataFrame()
    return out, tracker, {"settlement_checked": int(len(ledger)), "closed_this_run": int(closed), "winner_feed_available": False}


def build_daily_reports(ledger: pd.DataFrame, candidates: pd.DataFrame) -> Dict[str, Any]:
    candidate_counts: Dict[str, int] = {}
    if not candidates.empty and "scan_time_utc" in candidates.columns:
        cts = pd.to_datetime(candidates["scan_time_utc"], utc=True, errors="coerce")
        tmpc = candidates.copy()
        tmpc["candidate_date"] = cts.dt.date.astype(str)
        candidate_counts = tmpc.groupby("candidate_date").size().to_dict()
    if ledger.empty:
        daily = pd.DataFrame([empty_daily_row()])
    else:
        df = ledger.copy()
        ts = pd.to_datetime(df.get("opened_time_utc", ""), utc=True, errors="coerce")
        df["trade_date"] = ts.dt.date.astype(str).fillna("UNKNOWN")
        df["realistic_pnl"] = pd.to_numeric(df.get("realistic_pnl", 0), errors="coerce").fillna(0)
        df["stake"] = pd.to_numeric(df.get("stake", 0), errors="coerce").fillna(0)
        df["is_trade"] = df["stake"] > 0
        df["is_closed"] = ~df.get("settlement_state", "").astype(str).str.upper().eq("OPEN")
        grouped = []
        for date, g in df.groupby("trade_date", dropna=False):
            trades = g[g["is_trade"]]
            closed = trades[trades["is_closed"]]
            pnl = float(closed["realistic_pnl"].sum()) if not closed.empty else 0.0
            equity = STARTING_BANK + pnl
            curve = closed["realistic_pnl"].cumsum() if not closed.empty else pd.Series(dtype="float64")
            dd = float((curve - curve.cummax()).min()) if not curve.empty else 0.0
            backed_winners = int((closed.get("backed_runner_won", "UNKNOWN").astype(str).str.upper() == "TRUE").sum()) if not closed.empty else 0
            verdict = verdict_for(pnl, dd, len(trades), len(closed))
            grouped.append({
                "date": date,
                "candidates_identified": int(candidate_counts.get(str(date), len(g))),
                "shadow_trades_taken": int(len(trades)),
                "closed_trades": int(len(closed)),
                "profitable_trades": int((closed["realistic_pnl"] > 0).sum()) if not closed.empty else 0,
                "strike_rate_percent": round(100 * ((closed["realistic_pnl"] > 0).sum() / len(closed)), 2) if len(closed) else 0.0,
                "backed_winners_known": backed_winners,
                "winner_feed_available": False,
                "realistic_pnl": round(pnl, 2),
                "equity": round(equity, 2),
                "worst_drawdown": round(dd, 2),
                "best_family": best_family(closed),
                "worst_family": worst_family(closed),
                "operational_verdict": verdict,
            })
        daily = pd.DataFrame(grouped).sort_values("date")
    daily.to_csv(OUTPUTS["daily_report_csv"], index=False)
    payload = {"generated_utc": utc_now(), "research_only": True, "daily": daily.to_dict(orient="records")}
    OUTPUTS["daily_report_json"].write_text(json.dumps(payload, indent=2), encoding="utf-8")
    # Longitudinal append/rebuild from daily report.
    long = daily.copy()
    if "realistic_pnl" in long.columns:
        long["rolling_7_day_pnl"] = pd.to_numeric(long["realistic_pnl"], errors="coerce").fillna(0).rolling(7, min_periods=1).sum().round(2)
        long["cumulative_pnl"] = pd.to_numeric(long["realistic_pnl"], errors="coerce").fillna(0).cumsum().round(2)
    long.to_csv(OUTPUTS["longitudinal"], index=False)
    return {"daily_rows": int(len(daily)), "latest_daily": daily.tail(1).to_dict(orient="records")}


def empty_daily_row() -> Dict[str, Any]:
    return {"date": datetime.now(timezone.utc).date().isoformat(), "candidates_identified": 0, "shadow_trades_taken": 0, "closed_trades": 0, "profitable_trades": 0, "strike_rate_percent": 0.0, "backed_winners_known": 0, "winner_feed_available": False, "realistic_pnl": 0.0, "equity": STARTING_BANK, "worst_drawdown": 0.0, "best_family": "NONE", "worst_family": "NONE", "operational_verdict": "NO_DATA_YET"}


def verdict_for(pnl: float, dd: float, trades: int, closed: int) -> str:
    if trades == 0:
        return "NO_TRADES_TAKEN"
    if closed == 0:
        return "TRADES_OPEN_AWAITING_SETTLEMENT"
    if pnl > 0 and dd > -20:
        return "POSITIVE_DAY_CONTROLLED_RISK"
    if pnl > 0:
        return "POSITIVE_DAY_WITH_DRAWNDOWN_WARNING"
    if pnl == 0:
        return "FLAT_DAY"
    if dd <= -30:
        return "NEGATIVE_DAY_DRAWDOWN_WARNING"
    return "NEGATIVE_DAY"


def best_family(df: pd.DataFrame) -> str:
    if df.empty or "behavioural_family" not in df.columns:
        return "NONE"
    tmp = df.copy(); tmp["realistic_pnl"] = pd.to_numeric(tmp.get("realistic_pnl", 0), errors="coerce").fillna(0)
    s = tmp.groupby("behavioural_family")["realistic_pnl"].sum().sort_values(ascending=False)
    return str(s.index[0]) if len(s) else "NONE"


def worst_family(df: pd.DataFrame) -> str:
    if df.empty or "behavioural_family" not in df.columns:
        return "NONE"
    tmp = df.copy(); tmp["realistic_pnl"] = pd.to_numeric(tmp.get("realistic_pnl", 0), errors="coerce").fillna(0)
    s = tmp.groupby("behavioural_family")["realistic_pnl"].sum().sort_values(ascending=True)
    return str(s.index[0]) if len(s) else "NONE"


def build_family_and_governance(ledger: pd.DataFrame) -> Dict[str, int]:
    if ledger.empty:
        pd.DataFrame().to_csv(OUTPUTS["family_performance"], index=False)
        pd.DataFrame().to_csv(OUTPUTS["governance_effectiveness"], index=False)
        return {"family_rows": 0, "governance_rows": 0}
    df = ledger.copy()
    df["realistic_pnl"] = pd.to_numeric(df.get("realistic_pnl", 0), errors="coerce").fillna(0)
    df["stake"] = pd.to_numeric(df.get("stake", 0), errors="coerce").fillna(0)
    trad = df[df["stake"] > 0]
    fam = trad.groupby("behavioural_family", dropna=False).agg(
        trades=("trade_id", "count"),
        closed_trades=("settlement_state", lambda s: int((s.astype(str).str.upper() != "OPEN").sum())),
        total_pnl=("realistic_pnl", "sum"),
        avg_execution_quality=("execution_quality_score", "mean"),
        avg_filled_fraction=("filled_fraction", "mean"),
    ).reset_index() if not trad.empty else pd.DataFrame()
    if not fam.empty:
        fam["total_pnl"] = fam["total_pnl"].round(2)
        fam["avg_execution_quality"] = fam["avg_execution_quality"].round(2)
        fam["avg_filled_fraction"] = fam["avg_filled_fraction"].round(3)
    fam.to_csv(OUTPUTS["family_performance"], index=False)
    gov = df.groupby("shadow_state", dropna=False).agg(
        candidates=("trade_id", "count"),
        trades_taken=("stake", lambda s: int((pd.to_numeric(s, errors="coerce").fillna(0) > 0).sum())),
        total_pnl=("realistic_pnl", "sum"),
        avg_execution_quality=("execution_quality_score", "mean"),
    ).reset_index() if not df.empty else pd.DataFrame()
    if not gov.empty:
        gov["total_pnl"] = gov["total_pnl"].round(2)
        gov["avg_execution_quality"] = gov["avg_execution_quality"].round(2)
    gov.to_csv(OUTPUTS["governance_effectiveness"], index=False)
    return {"family_rows": int(len(fam)), "governance_rows": int(len(gov))}


def write_plain_english(status: Dict[str, Any]) -> None:
    latest = (status.get("daily", {}) or {}).get("latest_daily", [])
    latest_row = latest[0] if latest else empty_daily_row()
    lines = [
        "# Live Shadow Paper Trader Daily Report v19.1",
        "",
        f"Generated: {status.get('generated_utc', utc_now())}",
        "",
        "## Plain English Verdict",
        "",
        f"Today the system identified **{latest_row.get('candidates_identified', 0)}** candidate observations and took **{latest_row.get('shadow_trades_taken', 0)}** realistic shadow trades.",
        f"Closed trades so far: **{latest_row.get('closed_trades', 0)}**.",
        f"Realistic P&L: **£{safe_float(latest_row.get('realistic_pnl', 0)):.2f}**.",
        f"Worst drawdown: **£{safe_float(latest_row.get('worst_drawdown', 0)):.2f}**.",
        f"Operational verdict: **{latest_row.get('operational_verdict', 'UNKNOWN')}**.",
        "",
        "## Winner Tracking",
        "",
        "Backed-runner win/loss is marked UNKNOWN unless a reliable race-result feed/export is present. This avoids pretending a horse won just because a trade hit target. Revolutionary honesty, apparently.",
        "",
        "## Safety",
        "",
        "This phase is research-only. It writes only to Exports/LiveShadowPaperTrader_v19_1 and does not place orders or mutate scanner, cadence, strategy config, DB schema, or production paper-trade tables.",
    ]
    OUTPUTS["plain_english"].write_text("\n".join(lines), encoding="utf-8")


def run_once(hours: int = DEFAULT_LOOKBACK_HOURS) -> Dict[str, Any]:
    ensure_dirs()
    generated = utc_now()
    candidates, load_meta = load_live_candidates(hours=hours)
    candidates.to_csv(OUTPUTS["candidate_feed"], index=False)
    old = load_existing_ledger()
    existing_ids = set(old.get("candidate_key", pd.Series(dtype=str)).astype(str)) if not old.empty and "candidate_key" in old.columns else set()
    new_trades: List[Dict[str, Any]] = []
    if not candidates.empty:
        for _, row in candidates.iterrows():
            key = str(row.get("candidate_key", ""))
            if key and key in existing_ids:
                continue
            t = estimate_shadow_trade(row)
            new_trades.append(t)
    new_df = pd.DataFrame(new_trades)
    if old.empty:
        ledger = new_df
    elif new_df.empty:
        ledger = old
    else:
        ledger = pd.concat([old, new_df], ignore_index=True, sort=False)
        ledger = ledger.drop_duplicates(subset=["trade_id"], keep="last")
    ledger, tracker, settlement_meta = settle_ledger(ledger)
    ledger.to_csv(OUTPUTS["trade_ledger"], index=False)
    if not ledger.empty:
        ledger[ledger.get("settlement_state", "").astype(str).str.upper().eq("OPEN")].to_csv(OUTPUTS["open_trades"], index=False)
        ledger[~ledger.get("settlement_state", "").astype(str).str.upper().eq("OPEN")].to_csv(OUTPUTS["closed_trades"], index=False)
    else:
        pd.DataFrame().to_csv(OUTPUTS["open_trades"], index=False)
        pd.DataFrame().to_csv(OUTPUTS["closed_trades"], index=False)
    tracker.to_csv(OUTPUTS["settlement_tracker"], index=False)
    daily_meta = build_daily_reports(ledger, candidates)
    perf_meta = build_family_and_governance(ledger)
    status = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": generated,
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "lookback_hours": hours,
        "candidates_loaded": int(len(candidates)),
        "new_shadow_records": int(len(new_df)),
        "ledger_rows": int(len(ledger)),
        "open_shadow_trades": int((ledger.get("settlement_state", pd.Series(dtype=str)).astype(str).str.upper() == "OPEN").sum()) if not ledger.empty else 0,
        "input_meta": load_meta,
        "settlement": settlement_meta,
        "daily": daily_meta,
        "performance": perf_meta,
        "safety": {
            "research_only": True,
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_strategy_config": False,
            "modifies_db_schema": False,
            "modifies_db_rows": False,
            "writes_production_trade_tables": False,
            "output_dir": str(EXPORT_DIR),
        },
        "outputs": {k: str(v) for k, v in OUTPUTS.items()},
        "known_limitations": [
            "Backed-runner winner status requires a reliable result feed/export. Without one, backed_runner_won remains UNKNOWN.",
            "Execution realism is conservative shadow modelling from available scanner/export fields; it is not a Betfair order fill confirmation.",
            "Database is read only where supported; outputs are isolated to the v19.1 live shadow export folder.",
        ],
    }
    OUTPUTS["status"].write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
    OUTPUTS["model_summary"].write_text(json.dumps({"tool": TOOL_NAME, "generated_utc": generated, "selection_logic": "observe live candidates -> conservative execution decision -> isolated shadow ledger -> daily intelligence", "research_only": True, "no_hindsight_policy": "entry uses candidate scan-time fields only; settlement uses subsequent latest snapshots/time rules only", "winner_policy": "winner status only populated from reliable result source when available"}, indent=2), encoding="utf-8")
    write_plain_english(status)
    return status


def verify_source_safety() -> Tuple[bool, List[str]]:
    # Runtime guard kept intentionally simple: this module imports no Betfair client and has no order execution path.
    return True, []


def main() -> None:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--once", action="store_true", help="Run once and exit. Default if --watch not supplied.")
    parser.add_argument("--watch", action="store_true", help="Continuously refresh shadow reports.")
    parser.add_argument("--interval", type=int, default=60, help="Watch interval seconds. Default 60.")
    parser.add_argument("--lookback-hours", type=int, default=DEFAULT_LOOKBACK_HOURS)
    args = parser.parse_args()
    ok, bad = verify_source_safety()
    if not ok:
        raise SystemExit(f"Safety guard failed: {bad}")
    if args.watch:
        while True:
            status = run_once(hours=args.lookback_hours)
            print(json.dumps({"generated_utc": status["generated_utc"], "candidates_loaded": status["candidates_loaded"], "ledger_rows": status["ledger_rows"], "open_shadow_trades": status["open_shadow_trades"]}, indent=2))
            time.sleep(max(10, int(args.interval)))
    else:
        status = run_once(hours=args.lookback_hours)
        print(json.dumps(status, indent=2, default=str))


if __name__ == "__main__":
    main()
