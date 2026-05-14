from __future__ import annotations

"""v16.5 Behavioural Watchlist Engine.

Research/paper-only continuity layer. It reads recent price_snapshots from the local
SQLite database and produces runner-level behavioural state, Race Radar summaries,
and scanner priority outputs for the command centre.

No Betfair orders are placed here. No API calls are made here. Humanity may relax
for almost three seconds.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent if HERE.name.lower() == "engines" else HERE
DB_PATH = ROOT / "betfair_trading_lab.db"
EXPORTS = ROOT / "Exports"
LOGS = ROOT / "Logs"
EXPORTS.mkdir(parents=True, exist_ok=True)
LOGS.mkdir(parents=True, exist_ok=True)

WATCHLIST_CSV = EXPORTS / "behavioural_watchlist_v16_5.csv"
RACE_RADAR_CSV = EXPORTS / "race_radar_v16_5.csv"
STATUS_JSON = EXPORTS / "behavioural_watchlist_status_v16_5.json"
LOG_PATH = LOGS / "behavioural_watchlist_v16_5.log"

TICKS = [
    *[round(x * 0.01, 2) for x in range(101, 200)],
    *[round(x * 0.02, 2) for x in range(100, 150)],
    *[round(x * 0.05, 2) for x in range(60, 100)],
    *[round(x * 0.1, 2) for x in range(40, 60)],
    *[round(x * 0.2, 2) for x in range(30, 40)],
    *[round(x * 0.5, 2) for x in range(12, 20)],
    *[round(float(x), 2) for x in range(10, 20)],
    *[round(float(x), 2) for x in range(20, 30, 2)],
    *[round(float(x), 2) for x in range(30, 50, 5)],
    *[round(float(x), 2) for x in range(50, 100, 10)],
    100.0,
    1000.0,
]
TICKS = sorted(set(x for x in TICKS if 1.01 <= x <= 1000.0))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(message: str) -> None:
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"{utc_now()} | {message}\n")
    except Exception:
        pass


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def nearest_tick(price: float) -> float:
    return min(TICKS, key=lambda t: abs(t - float(price)))


def tick_index(price: float) -> int:
    return TICKS.index(nearest_tick(float(price)))


def ticks_moved(previous: Any, current: Any) -> float:
    try:
        if pd.isna(previous) or pd.isna(current):
            return 0.0
        return float(tick_index(float(previous)) - tick_index(float(current)))
    except Exception:
        return 0.0


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout=20000")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
    except Exception:
        pass
    return conn


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None


def read_recent_snapshots(conn: sqlite3.Connection, scan_limit: int = 8) -> pd.DataFrame:
    if not table_exists(conn, "price_snapshots"):
        return pd.DataFrame()
    scans = pd.read_sql_query(
        "SELECT DISTINCT scan_time_utc FROM price_snapshots ORDER BY scan_time_utc DESC LIMIT ?",
        conn,
        params=(int(scan_limit),),
    )
    if scans.empty:
        return pd.DataFrame()
    values = scans["scan_time_utc"].astype(str).tolist()
    placeholders = ",".join("?" for _ in values)
    df = pd.read_sql_query(
        f"""
        SELECT * FROM price_snapshots
        WHERE scan_time_utc IN ({placeholders})
        ORDER BY market_id, selection_id, scan_time_utc
        """,
        conn,
        params=values,
    )
    if df.empty:
        return df
    for col in ["scan_time_utc", "start_time_utc"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    for col in ["selection_id", "best_back", "best_lay", "spread_ticks", "back_size", "lay_size", "total_matched", "minutes_to_start"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.dropna(subset=["scan_time_utc", "market_id", "selection_id", "best_back"])
    return df.sort_values(["market_id", "selection_id", "scan_time_utc"])


def score_runner(group: pd.DataFrame) -> Dict[str, Any]:
    g = group.sort_values("scan_time_utc").copy()
    latest = g.iloc[-1]
    first = g.iloc[0]
    prev = g.iloc[-2] if len(g) >= 2 else latest

    current_back = safe_float(latest.get("best_back"))
    previous_back = safe_float(prev.get("best_back"), current_back)
    first_back = safe_float(first.get("best_back"), current_back)
    one_scan_momentum = ticks_moved(previous_back, current_back)
    total_momentum = ticks_moved(first_back, current_back)

    scan_span_minutes = max(1 / 60, (latest["scan_time_utc"] - first["scan_time_utc"]).total_seconds() / 60.0) if len(g) > 1 else 1 / 60
    velocity = round(total_momentum / scan_span_minutes, 3)

    spread_now = safe_float(latest.get("spread_ticks"), 99)
    spread_first = safe_float(first.get("spread_ticks"), spread_now)
    spread_prev = safe_float(prev.get("spread_ticks"), spread_now)
    spread_compression = max(0.0, spread_first - spread_now)
    spread_widening_last = max(0.0, spread_now - spread_prev)

    matched_now = safe_float(latest.get("total_matched"), 0)
    matched_first = safe_float(first.get("total_matched"), matched_now)
    liquidity_growth = max(0.0, matched_now - matched_first)
    depth_now = safe_float(latest.get("back_size"), 0) + safe_float(latest.get("lay_size"), 0)
    depth_prev = safe_float(prev.get("back_size"), 0) + safe_float(prev.get("lay_size"), 0)
    depth_change = depth_now - depth_prev
    minutes_to_start = safe_float(latest.get("minutes_to_start"), 999)

    # Positive behavioural continuity score.
    score = 0.0
    reasons: List[str] = []
    risks: List[str] = []

    if one_scan_momentum > 0:
        score += min(18, one_scan_momentum * 7)
        reasons.append(f"recent shortening {one_scan_momentum:g} ticks")
    if total_momentum > 0:
        score += min(20, total_momentum * 4)
        reasons.append(f"memory shortening {total_momentum:g} ticks")
    if velocity >= 1.0:
        score += 12
        reasons.append("positive momentum velocity")
    elif velocity > 0:
        score += 6
        reasons.append("mild positive velocity")
    if 5 <= minutes_to_start <= 30:
        score += 12
        reasons.append("UK/IE execution sweet zone")
    elif 3 <= minutes_to_start <= 60:
        score += 4
    else:
        risks.append("outside preferred timing")
    if 2.0 <= current_back <= 10.0:
        score += 10
        reasons.append("preferred odds band")
    elif 1.5 <= current_back <= 30.0:
        score += 2
    else:
        score -= 15
        risks.append("outside research odds")
    if spread_now <= 2:
        score += 12
        reasons.append("tight spread")
    elif spread_now <= 3:
        score += 5
        reasons.append("acceptable spread")
    else:
        score -= min(18, (spread_now - 3) * 3)
        risks.append("wide spread")
    if spread_compression > 0:
        score += min(8, spread_compression * 3)
        reasons.append("spread compression")
    if spread_widening_last >= 2:
        score -= 12
        risks.append("spread shock")
    if matched_now >= 5000:
        score += 10
        reasons.append("tradeable liquidity")
    elif matched_now < 1000:
        score -= 8
        risks.append("weak liquidity")
    if liquidity_growth > 0:
        score += min(7, liquidity_growth / 1000)
        reasons.append("liquidity growth")
    if depth_now >= 20:
        score += min(8, depth_now / 25)
    else:
        risks.append("thin visible depth")
    if depth_change < -50:
        score -= 8
        risks.append("depth fading")
    if one_scan_momentum <= 0 and total_momentum <= 0:
        score -= 15
        risks.append("no confirmed continuation")

    score = round(max(0.0, min(100.0, score)), 1)
    if score >= 75:
        state = "ENTRY_CANDIDATE"
        priority = "HIGH"
    elif score >= 55:
        state = "HOT_WATCH"
        priority = "HOTLIST"
    elif score >= 35:
        state = "WATCH"
        priority = "WATCH"
    else:
        state = "COLD"
        priority = "LOW"

    # Defensive research-only region rule. The scanner still controls paper entry.
    region = str(latest.get("market_region", "UNKNOWN") or "UNKNOWN")
    execution_allowed = region.upper() == "UK_IE"

    return {
        "generated_utc": utc_now(),
        "market_id": latest.get("market_id"),
        "selection_id": int(safe_float(latest.get("selection_id"), 0)),
        "market_region": region,
        "event_name": latest.get("event_name", ""),
        "market_name": latest.get("market_name", ""),
        "runner_name": latest.get("runner_name", ""),
        "start_time_utc": latest.get("start_time_utc"),
        "last_seen_utc": latest.get("scan_time_utc"),
        "minutes_to_start": round(minutes_to_start, 2),
        "best_back": current_back,
        "best_lay": safe_float(latest.get("best_lay"), 0),
        "spread_ticks": spread_now,
        "total_matched": matched_now,
        "visible_depth": round(depth_now, 2),
        "memory_points": int(len(g)),
        "one_scan_momentum_ticks": round(one_scan_momentum, 2),
        "memory_momentum_ticks": round(total_momentum, 2),
        "momentum_velocity_ticks_per_min": velocity,
        "spread_compression_ticks": round(spread_compression, 2),
        "spread_widening_last_scan": round(spread_widening_last, 2),
        "liquidity_growth": round(liquidity_growth, 2),
        "depth_change_last_scan": round(depth_change, 2),
        "behaviour_score": score,
        "behaviour_state": state,
        "scanner_priority": priority,
        "paper_execution_allowed_region": bool(execution_allowed),
        "positive_reasons": "; ".join(reasons),
        "risk_reasons": "; ".join(risks),
    }


def build_watchlist(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    rows = []
    for _, group in df.groupby(["market_id", "selection_id"], dropna=False):
        try:
            rows.append(score_runner(group))
        except Exception as exc:
            log(f"score_runner failed: {exc}")
    out = pd.DataFrame(rows)
    if out.empty:
        return out
    return out.sort_values(["behaviour_score", "total_matched"], ascending=[False, False])


def build_race_radar(watch: pd.DataFrame) -> pd.DataFrame:
    if watch.empty:
        return pd.DataFrame()
    rows = []
    for market_id, group in watch.groupby("market_id", dropna=False):
        latest = group.sort_values("minutes_to_start").iloc[0]
        high = group[group["behaviour_state"].isin(["ENTRY_CANDIDATE", "HOT_WATCH"])]
        candidates = int(group["behaviour_state"].eq("ENTRY_CANDIDATE").sum())
        hot = int(group["behaviour_state"].eq("HOT_WATCH").sum())
        watched = int(group["behaviour_state"].isin(["ENTRY_CANDIDATE", "HOT_WATCH", "WATCH"]).sum())
        region = str(latest.get("market_region", "UNKNOWN"))
        if candidates:
            priority = "HIGH"
        elif hot:
            priority = "HOTLIST"
        elif watched:
            priority = "WATCH"
        else:
            priority = "LOW"
        mode = "PAPER_ELIGIBLE" if region.upper() == "UK_IE" else "RESEARCH_ONLY"
        rows.append({
            "market_id": market_id,
            "market_region": region,
            "execution_mode": mode,
            "event_name": latest.get("event_name", ""),
            "market_name": latest.get("market_name", ""),
            "start_time_utc": latest.get("start_time_utc"),
            "minutes_to_start": safe_float(latest.get("minutes_to_start"), 999),
            "runners_seen": int(group["selection_id"].nunique()),
            "watched_runners": watched,
            "hotlist_runners": hot,
            "entry_candidates": candidates,
            "scanner_priority": priority,
            "top_runner": high.iloc[0].get("runner_name", "") if not high.empty else group.iloc[0].get("runner_name", ""),
            "top_behaviour_score": float(group["behaviour_score"].max()),
            "latest_total_matched": float(group["total_matched"].max()),
        })
    radar = pd.DataFrame(rows)
    if not radar.empty:
        radar = radar.sort_values(["minutes_to_start", "scanner_priority"], ascending=[True, True])
    return radar


def run_watchlist(scan_limit: int = 8) -> Dict[str, Any]:
    status: Dict[str, Any] = {
        "generated_utc": utc_now(),
        "version": "v16.5",
        "mode": "research_paper_only_behavioural_watchlist",
        "live_betting_enabled": False,
        "betfair_order_placement": "DISABLED",
        "db_path": str(DB_PATH),
    }
    if not DB_PATH.exists():
        status.update({"status": "NO_DB", "watchlist_rows": 0, "race_radar_rows": 0, "message": "Database not found."})
        pd.DataFrame().to_csv(WATCHLIST_CSV, index=False)
        pd.DataFrame().to_csv(RACE_RADAR_CSV, index=False)
        STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
        return status
    try:
        with connect() as conn:
            df = read_recent_snapshots(conn, scan_limit=scan_limit)
        watch = build_watchlist(df)
        radar = build_race_radar(watch)
        watch.to_csv(WATCHLIST_CSV, index=False)
        radar.to_csv(RACE_RADAR_CSV, index=False)
        status.update({
            "status": "OK",
            "snapshot_rows_read": int(len(df)),
            "watchlist_rows": int(len(watch)),
            "race_radar_rows": int(len(radar)),
            "entry_candidate_rows": int(watch["behaviour_state"].eq("ENTRY_CANDIDATE").sum()) if not watch.empty else 0,
            "hot_watch_rows": int(watch["behaviour_state"].eq("HOT_WATCH").sum()) if not watch.empty else 0,
            "watch_rows": int(watch["behaviour_state"].eq("WATCH").sum()) if not watch.empty else 0,
            "research_only_rows": int((~watch["paper_execution_allowed_region"]).sum()) if not watch.empty else 0,
            "outputs": {"watchlist": str(WATCHLIST_CSV), "race_radar": str(RACE_RADAR_CSV), "status": str(STATUS_JSON)},
        })
    except Exception as exc:
        log(f"run_watchlist failed: {exc}")
        status.update({"status": "ERROR", "error": str(exc), "watchlist_rows": 0, "race_radar_rows": 0})
    STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
    return status


def load_watchlist_outputs() -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    status = {}
    try:
        status = run_watchlist()
    except Exception:
        status = {}
    try:
        watch = pd.read_csv(WATCHLIST_CSV) if WATCHLIST_CSV.exists() else pd.DataFrame()
    except Exception:
        watch = pd.DataFrame()
    try:
        radar = pd.read_csv(RACE_RADAR_CSV) if RACE_RADAR_CSV.exists() else pd.DataFrame()
    except Exception:
        radar = pd.DataFrame()
    return watch, radar, status


def main() -> None:
    print(json.dumps(run_watchlist(), indent=2, default=str))


if __name__ == "__main__":
    main()
