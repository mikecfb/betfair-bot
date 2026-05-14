from __future__ import annotations

"""v16.4 Trade Settlement Supervisor - research/paper only."""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "betfair_trading_lab.db"
EXPORTS = ROOT / "Exports"
LOGS = ROOT / "Logs"
EXPORTS.mkdir(exist_ok=True)
LOGS.mkdir(exist_ok=True)

STATUS_OUT = EXPORTS / "trade_settlement_status_v16_4.json"
DETAIL_OUT = EXPORTS / "trade_settlement_detail_v16_4.csv"
ORPHANS_OUT = EXPORTS / "trade_settlement_orphans_v16_4.csv"
LOG_OUT = LOGS / "trade_settlement_supervisor_v16_4.log"

DEFAULT_AFTER_START_GRACE_MINUTES = 20.0
DEFAULT_SNAPSHOT_STALE_MINUTES = 12.0
DEFAULT_MAX_TRADE_AGE_HOURS = 6.0
DEFAULT_CONSERVATIVE_ORPHAN_LOSS_RATE = 0.25
COMMISSION_RATE = 0.02


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(msg: str) -> None:
    with LOG_OUT.open("a", encoding="utf-8") as f:
        f.write(f"{utc_now()} {msg}\n")


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout = 20000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def column_exists(conn: sqlite3.Connection, table: str, column: str) -> bool:
    if not table_exists(conn, table):
        return False
    return column in [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]


def ensure_column(conn: sqlite3.Connection, table: str, column: str, col_type: str) -> None:
    if table_exists(conn, table) and not column_exists(conn, table, column):
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {col_type}")


def ensure_schema(conn: sqlite3.Connection) -> None:
    if not table_exists(conn, "paper_trades"):
        return
    ensure_column(conn, "paper_trades", "closed_reason", "TEXT")
    ensure_column(conn, "paper_trades", "settlement_notes", "TEXT")
    ensure_column(conn, "paper_trades", "settlement_version", "TEXT")
    ensure_column(conn, "paper_trades", "settlement_checked_utc", "TEXT")
    ensure_column(conn, "paper_trades", "market_finalised_by_supervisor", "INTEGER DEFAULT 0")


def parse_dt(value: Any) -> Optional[pd.Timestamp]:
    try:
        ts = pd.to_datetime(value, utc=True, errors="coerce")
        if pd.isna(ts):
            return None
        return ts
    except Exception:
        return None


def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if v is None or pd.isna(v):
            return default
        return float(v)
    except Exception:
        return default


def latest_snapshot(conn: sqlite3.Connection, market_id: str, selection_id: int) -> Optional[Dict[str, Any]]:
    if not table_exists(conn, "price_snapshots"):
        return None
    row = conn.execute(
        """
        SELECT scan_time_utc, best_back, best_lay, spread_ticks, total_matched, minutes_to_start
        FROM price_snapshots
        WHERE market_id = ? AND selection_id = ?
        ORDER BY scan_time_utc DESC
        LIMIT 1
        """,
        (market_id, int(selection_id)),
    ).fetchone()
    if not row:
        return None
    return {"scan_time_utc": row[0], "best_back": row[1], "best_lay": row[2], "spread_ticks": row[3], "total_matched": row[4], "minutes_to_start": row[5]}


def estimate_exit(entry: float, current: Optional[float], stake: float, orphan_loss_rate: float) -> Tuple[float, float, str]:
    entry = safe_float(entry)
    stake = safe_float(stake, 10.0)
    if current is not None and safe_float(current) > 1.0 and entry > 1.0:
        cur = safe_float(current)
        lay_stake = round((stake * entry) / cur, 2)
        pnl = round(lay_stake - stake, 2)
        if pnl > 0:
            pnl = round(pnl * (1.0 - COMMISSION_RATE), 2)
        return cur, pnl, "latest_snapshot_price"
    loss = round(-abs(stake) * orphan_loss_rate, 2)
    return entry, loss, "conservative_orphan_loss"


def closure_reason(trade: Dict[str, Any], snap: Optional[Dict[str, Any]], now: pd.Timestamp, after_start_grace_minutes: float, snapshot_stale_minutes: float, max_trade_age_hours: float) -> Tuple[bool, str, str]:
    opened = parse_dt(trade.get("opened_time_utc"))
    start = parse_dt(trade.get("start_time_utc"))
    if opened is None:
        return True, "ORPHAN_BAD_OPEN_TIME", "opened_time_utc missing or invalid"
    trade_age_hours = (now - opened).total_seconds() / 3600.0
    if trade_age_hours >= max_trade_age_hours:
        return True, "ORPHAN_TIMEOUT", f"trade age {trade_age_hours:.2f}h exceeds {max_trade_age_hours}h"
    if start is not None:
        mins_after_start = (now - start).total_seconds() / 60.0
        if mins_after_start >= after_start_grace_minutes:
            return True, "MARKET_SETTLED_TIME", f"race start was {mins_after_start:.1f} minutes ago"
    if snap:
        snap_time = parse_dt(snap.get("scan_time_utc"))
        if snap_time is not None:
            age = (now - snap_time).total_seconds() / 60.0
            minutes_to_start = safe_float(snap.get("minutes_to_start"), 999.0)
            if age >= snapshot_stale_minutes and minutes_to_start <= 0:
                return True, "MARKET_STALE_AFTER_OFF", f"latest snapshot {age:.1f} minutes old and market is after off"
    return False, "STILL_ACTIVE", "trade remains within active monitoring window"


def load_open_trades(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    if not table_exists(conn, "paper_trades"):
        return []
    conn.row_factory = sqlite3.Row
    rows = conn.execute("SELECT * FROM paper_trades WHERE UPPER(COALESCE(actual_result, 'OPEN')) = 'OPEN' ORDER BY opened_time_utc ASC").fetchall()
    return [dict(r) for r in rows]


def run_settlement_sweep(after_start_grace_minutes: float = DEFAULT_AFTER_START_GRACE_MINUTES, snapshot_stale_minutes: float = DEFAULT_SNAPSHOT_STALE_MINUTES, max_trade_age_hours: float = DEFAULT_MAX_TRADE_AGE_HOURS, orphan_loss_rate: float = DEFAULT_CONSERVATIVE_ORPHAN_LOSS_RATE) -> Dict[str, Any]:
    if not DB_PATH.exists():
        payload = {"generated_utc": utc_now(), "db_exists": False, "open_before": 0, "closed_this_sweep": 0, "finding": "Database not found."}
        STATUS_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        pd.DataFrame().to_csv(DETAIL_OUT, index=False)
        pd.DataFrame().to_csv(ORPHANS_OUT, index=False)
        return payload
    now = pd.Timestamp.now(tz="UTC")
    detail_rows: List[Dict[str, Any]] = []
    closed_rows: List[Dict[str, Any]] = []
    orphan_rows: List[Dict[str, Any]] = []
    with connect() as conn:
        ensure_schema(conn)
        trades = load_open_trades(conn)
        open_before = len(trades)
        for t in trades:
            market_id = str(t.get("market_id", ""))
            selection_id = int(safe_float(t.get("selection_id"), 0))
            snap = latest_snapshot(conn, market_id, selection_id)
            should_close, reason, notes = closure_reason(t, snap, now, after_start_grace_minutes, snapshot_stale_minutes, max_trade_age_hours)
            current_price = None
            if snap:
                current_price = safe_float(snap.get("best_lay"), 0.0) or safe_float(snap.get("best_back"), 0.0)
            exit_price, pnl, pricing_method = estimate_exit(t.get("entry_price"), current_price, t.get("stake"), orphan_loss_rate)
            row = {
                "checked_utc": now.isoformat(), "trade_id": t.get("id"), "market_id": market_id, "selection_id": selection_id,
                "event_name": t.get("event_name", ""), "market_name": t.get("market_name", ""), "runner_name": t.get("runner_name", ""),
                "opened_time_utc": t.get("opened_time_utc"), "start_time_utc": t.get("start_time_utc"), "entry_price": t.get("entry_price"),
                "latest_snapshot_time": snap.get("scan_time_utc") if snap else "", "latest_best_back": snap.get("best_back") if snap else "", "latest_best_lay": snap.get("best_lay") if snap else "",
                "should_close": should_close, "closure_reason": reason, "settlement_notes": notes, "pricing_method": pricing_method,
                "exit_price_if_closed": exit_price, "pnl_if_closed": pnl,
            }
            detail_rows.append(row)
            conn.execute("UPDATE paper_trades SET settlement_checked_utc = ? WHERE id = ?", (now.isoformat(), t.get("id")))
            if should_close:
                conn.execute(
                    """
                    UPDATE paper_trades
                    SET closed_time_utc = ?, actual_result = ?, exit_price = ?, actual_net_profit = ?, closed_reason = ?, settlement_notes = ?, settlement_version = ?, settlement_checked_utc = ?, market_finalised_by_supervisor = 1
                    WHERE id = ?
                    """,
                    (now.isoformat(), reason, exit_price, pnl, reason, f"{notes}; pricing={pricing_method}", "v16.4", now.isoformat(), t.get("id")),
                )
                closed_rows.append(row)
                if reason.startswith("ORPHAN") or reason.startswith("MARKET_STALE"):
                    orphan_rows.append(row)
        conn.commit()
    pd.DataFrame(detail_rows).to_csv(DETAIL_OUT, index=False)
    pd.DataFrame(orphan_rows).to_csv(ORPHANS_OUT, index=False)
    payload = {"generated_utc": now.isoformat(), "db_exists": True, "open_before": int(open_before), "checked_rows": int(len(detail_rows)), "closed_this_sweep": int(len(closed_rows)), "orphan_or_stale_closed": int(len(orphan_rows)), "after_start_grace_minutes": after_start_grace_minutes, "snapshot_stale_minutes": snapshot_stale_minutes, "max_trade_age_hours": max_trade_age_hours, "research_only": True, "live_betting_enabled": False, "finding": "Settlement supervisor closes stale OPEN paper trades only. No Betfair orders are placed.", "outputs": {"detail": str(DETAIL_OUT), "orphans": str(ORPHANS_OUT), "log": str(LOG_OUT)}}
    STATUS_OUT.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    log(f"sweep complete open_before={open_before} closed={len(closed_rows)} orphans={len(orphan_rows)}")
    return payload


def main() -> None:
    print(json.dumps(run_settlement_sweep(), indent=2, default=str))

if __name__ == "__main__":
    main()
