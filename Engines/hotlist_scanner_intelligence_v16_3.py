from __future__ import annotations

import json
import sqlite3
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
STATE_DIR = ROOT / "Core" / "State"
LOGS = ROOT / "Logs"
DB_PATH = ROOT / "betfair_trading_lab.db"
CONFIG_PATH = ROOT / "strategy_config.json"

for p in (EXPORTS, STATE_DIR, LOGS):
    p.mkdir(parents=True, exist_ok=True)

HOTLIST_STATUS_JSON = EXPORTS / "hotlist_scanner_status_v16_3.json"
HOTLIST_CSV = EXPORTS / "hotlist_candidates_v16_3.csv"
HOTLIST_MEMORY_CSV = EXPORTS / "candidate_memory_v16_3.csv"
CADENCE_EVENTS_CSV = EXPORTS / "adaptive_scan_cadence_events_v16_3.csv"
TIMETABLE_CSV = EXPORTS / "race_timetable_v16_3.csv"
LOG_PATH = LOGS / "hotlist_scanner_intelligence_v16_3.log"

# v19.1 Hotlist Performance & Scanner Stability Patch.
HOTLIST_STABILITY_DIR = EXPORTS / "HotlistStability_v19_1"
HOTLIST_CACHE_STATUS_JSON = HOTLIST_STABILITY_DIR / "hotlist_cache_status_v19_1.json"
CACHE_REFRESH_EVENTS_CSV = HOTLIST_STABILITY_DIR / "cache_refresh_events_v19_1.csv"
SCANNER_TIMING_CSV = HOTLIST_STABILITY_DIR / "scanner_timing_diagnostics_v19_1.csv"
TIMETABLE_REBUILD_METRICS_CSV = HOTLIST_STABILITY_DIR / "timetable_rebuild_metrics_v19_1.csv"
CADENCE_QUERY_TIMING_CSV = HOTLIST_STABILITY_DIR / "cadence_query_timing_v19_1.csv"
CACHE_HIT_STATS_JSON = HOTLIST_STABILITY_DIR / "cache_hit_statistics_v19_1.json"
HOTLIST_STABILITY_DIR.mkdir(parents=True, exist_ok=True)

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
TICKS = sorted(set([x for x in TICKS if 1.01 <= x <= 1000.0]))


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(message: str) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"{utc_now()} | {message}\n")
    except Exception:
        pass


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


def safe_num(v: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(v):
            return default
        return float(v)
    except Exception:
        return default


def load_config() -> Dict[str, Any]:
    if not CONFIG_PATH.exists():
        return {}
    try:
        return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def get_hotlist_config() -> Dict[str, Any]:
    cfg = load_config()
    hot = cfg.get("adaptive_scan_scheduler_v16_3", {}) if isinstance(cfg, dict) else {}
    defaults = {
        "enabled": True,
        "base_interval_seconds": int(cfg.get("scan_interval_seconds", 60) or 60) if isinstance(cfg, dict) else 60,
        "max_hotlist_markets": 8,
        "max_hotlist_runners": 24,
        "hotlist_interval_seconds": 15,
        "sweet_zone_interval_seconds": 20,
        "normal_interval_seconds": 60,
        "minimum_interval_seconds": 12,
        "sweet_zone_min_minutes": 5,
        "sweet_zone_max_minutes": 30,
        "schedule_refresh_hours": 12,
        "api_budget_note": "Research/paper only. Uses existing listMarketBook chunking/compliance guard; never requests order/match projections.",
        "promotion_threshold": 45,
        "candidate_threshold": 70,
        "decay_after_minutes": 8,
        "timetable_cache_enabled": True,
        "timetable_cache_ttl_seconds": 180,
        "timetable_forced_rebuild_seconds": 900,
        "timetable_recent_past_minutes": 20,
        "timetable_future_minutes": 240,
        "reuse_status_for_sleep_seconds": True,
        "status_reuse_ttl_seconds": 90,
        "snapshot_memory_limit_scans": 3,
        "snapshot_memory_max_rows": 25000,
    }
    defaults.update(hot if isinstance(hot, dict) else {})
    return defaults




def _parse_utc(value: Any) -> Optional[datetime]:
    if value is None:
        return None
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _age_seconds(value: Any) -> Optional[float]:
    dt = _parse_utc(value)
    if dt is None:
        return None
    return max(0.0, (datetime.now(timezone.utc) - dt).total_seconds())


def _read_json(path: Path) -> Dict[str, Any]:
    try:
        if not path.exists():
            return {}
        payload = json.loads(path.read_text(encoding="utf-8"))
        return payload if isinstance(payload, dict) else {}
    except Exception:
        return {}


def _write_json(path: Path, payload: Dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    except Exception as exc:
        log(f"JSON_WRITE_FAILED path={path} error={exc}")


def _append_csv(path: Path, row: Dict[str, Any], max_rows: int = 10000) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        df = pd.DataFrame([row])
        if path.exists():
            old = pd.read_csv(path)
            df = pd.concat([old, df], ignore_index=True).tail(max_rows)
        df.to_csv(path, index=False)
    except Exception as exc:
        log(f"CSV_APPEND_FAILED path={path} error={exc}")


def _cache_state() -> Dict[str, Any]:
    state = _read_json(HOTLIST_CACHE_STATUS_JSON)
    state.setdefault("generated_utc", None)
    state.setdefault("last_timetable_rebuild_utc", None)
    state.setdefault("last_scan_time_utc", None)
    state.setdefault("timetable_rows", 0)
    state.setdefault("cache_hits", 0)
    state.setdefault("cache_misses", 0)
    state.setdefault("forced_rebuilds", 0)
    state.setdefault("stale_reuse_count", 0)
    return state


def _save_cache_state(state: Dict[str, Any]) -> None:
    state["generated_utc"] = utc_now()
    _write_json(HOTLIST_CACHE_STATUS_JSON, state)
    _write_json(CACHE_HIT_STATS_JSON, {
        "generated_utc": state.get("generated_utc"),
        "cache_hits": int(state.get("cache_hits", 0) or 0),
        "cache_misses": int(state.get("cache_misses", 0) or 0),
        "forced_rebuilds": int(state.get("forced_rebuilds", 0) or 0),
        "stale_reuse_count": int(state.get("stale_reuse_count", 0) or 0),
        "last_rebuild_seconds": state.get("last_rebuild_seconds"),
        "last_cache_decision": state.get("last_cache_decision"),
        "timetable_rows": int(state.get("timetable_rows", 0) or 0),
    })


def _load_timetable_csv() -> pd.DataFrame:
    try:
        if TIMETABLE_CSV.exists():
            return pd.read_csv(TIMETABLE_CSV)
    except Exception as exc:
        log(f"TIMETABLE_CACHE_READ_FAILED {exc}")
    return pd.DataFrame()


def _fresh_status_for_sleep(cfg: Optional[Dict[str, Any]] = None) -> Optional[Dict[str, Any]]:
    hot_cfg = cfg or get_hotlist_config()
    if not bool(hot_cfg.get("reuse_status_for_sleep_seconds", True)):
        return None
    status = _read_json(HOTLIST_STATUS_JSON)
    if not status:
        return None
    age = _age_seconds(status.get("generated_utc"))
    ttl = max(5, int(hot_cfg.get("status_reuse_ttl_seconds", 90) or 90))
    if age is not None and age <= ttl and status.get("recommended_sleep_seconds") is not None:
        return status
    return None

def connect(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=20, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


def table_exists(conn: sqlite3.Connection, name: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row is not None


def latest_scan_time(conn: sqlite3.Connection) -> Optional[str]:
    if not table_exists(conn, "scan_runs"):
        return None
    row = conn.execute("SELECT scan_time_utc FROM scan_runs ORDER BY id DESC LIMIT 1").fetchone()
    return str(row[0]) if row and row[0] else None


def read_recent_snapshots(conn: sqlite3.Connection, scan_time_utc: Optional[str] = None, limit_scans: int = 5) -> pd.DataFrame:
    if not table_exists(conn, "price_snapshots"):
        return pd.DataFrame()

    hot_cfg = get_hotlist_config()
    limit_scans = max(1, int(hot_cfg.get("snapshot_memory_limit_scans", limit_scans) or limit_scans))
    max_rows = max(1000, int(hot_cfg.get("snapshot_memory_max_rows", 25000) or 25000))

    if scan_time_utc:
        query = """
        SELECT *
        FROM price_snapshots
        WHERE market_id IN (
            SELECT DISTINCT market_id FROM price_snapshots WHERE scan_time_utc = ?
        )
        ORDER BY market_id, selection_id, scan_time_utc DESC
        LIMIT ?
        """
        df = pd.read_sql_query(query, conn, params=(scan_time_utc, max_rows))
    else:
        scans = pd.read_sql_query(
            "SELECT DISTINCT scan_time_utc FROM price_snapshots ORDER BY scan_time_utc DESC LIMIT ?",
            conn,
            params=(limit_scans,),
        )
        if scans.empty:
            return pd.DataFrame()
        scan_values = scans["scan_time_utc"].astype(str).tolist()
        placeholders = ",".join(["?"] * len(scan_values))
        df = pd.read_sql_query(
            f"SELECT * FROM price_snapshots WHERE scan_time_utc IN ({placeholders}) ORDER BY market_id, selection_id, scan_time_utc DESC LIMIT ?",
            conn,
            params=[*scan_values, max_rows],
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

def _build_race_timetable_fresh(conn: sqlite3.Connection, reason: str = "forced_rebuild") -> pd.DataFrame:
    if not table_exists(conn, "price_snapshots"):
        return pd.DataFrame()
    hot_cfg = get_hotlist_config()
    past = float(hot_cfg.get("timetable_recent_past_minutes", 20) or 20)
    future = float(hot_cfg.get("timetable_future_minutes", 240) or 240)
    started = time.perf_counter()
    df = pd.read_sql_query(
        """
        SELECT market_id, market_region, event_name, market_name, start_time_utc,
               MIN(minutes_to_start) AS nearest_minutes_to_start,
               MAX(total_matched) AS latest_total_matched,
               COUNT(DISTINCT selection_id) AS runners_seen,
               MAX(scan_time_utc) AS last_seen_utc
        FROM price_snapshots
        WHERE minutes_to_start BETWEEN ? AND ?
        GROUP BY market_id, market_region, event_name, market_name, start_time_utc
        ORDER BY start_time_utc ASC
        """,
        conn,
        params=(-past, future),
    )
    elapsed = round(time.perf_counter() - started, 4)
    if not df.empty:
        df.to_csv(TIMETABLE_CSV, index=False)
    state = _cache_state()
    state.update({
        "last_timetable_rebuild_utc": utc_now(),
        "last_rebuild_seconds": elapsed,
        "timetable_rows": int(len(df)),
        "last_cache_decision": "MISS_REBUILT",
        "last_refresh_reason": reason,
        "cache_misses": int(state.get("cache_misses", 0) or 0) + 1,
    })
    if reason.startswith("forced") or reason in {"manual", "expired", "missing_cache", "scan_time_changed"}:
        state["forced_rebuilds"] = int(state.get("forced_rebuilds", 0) or 0) + 1
    _save_cache_state(state)
    _append_csv(TIMETABLE_REBUILD_METRICS_CSV, {
        "generated_utc": utc_now(),
        "reason": reason,
        "elapsed_seconds": elapsed,
        "rows": int(len(df)),
        "window_past_minutes": past,
        "window_future_minutes": future,
    })
    _append_csv(CACHE_REFRESH_EVENTS_CSV, {
        "generated_utc": utc_now(),
        "event_type": "TIMETABLE_REBUILT",
        "reason": reason,
        "elapsed_seconds": elapsed,
        "rows": int(len(df)),
    })
    return df


def build_race_timetable_cached(conn: sqlite3.Connection, scan_time_utc: Optional[str] = None, force: bool = False) -> pd.DataFrame:
    hot_cfg = get_hotlist_config()
    if not bool(hot_cfg.get("timetable_cache_enabled", True)):
        return _build_race_timetable_fresh(conn, "cache_disabled")

    state = _cache_state()
    ttl = max(5, int(hot_cfg.get("timetable_cache_ttl_seconds", 180) or 180))
    forced_after = max(ttl, int(hot_cfg.get("timetable_forced_rebuild_seconds", 900) or 900))
    cache_age = _age_seconds(state.get("last_timetable_rebuild_utc"))
    last_scan = state.get("last_scan_time_utc")

    reason = None
    if force:
        reason = "forced_by_caller"
    elif not TIMETABLE_CSV.exists():
        reason = "missing_cache"
    elif cache_age is None:
        reason = "unknown_cache_age"
    elif cache_age > forced_after:
        reason = "forced_reconciliation_expired"
    elif scan_time_utc and last_scan and str(scan_time_utc) != str(last_scan) and cache_age > ttl:
        reason = "scan_time_changed_and_cache_expired"
    elif cache_age > ttl:
        reason = "expired"

    if reason:
        df = _build_race_timetable_fresh(conn, reason)
        state = _cache_state()
        state["last_scan_time_utc"] = str(scan_time_utc) if scan_time_utc else state.get("last_scan_time_utc")
        _save_cache_state(state)
        return df

    df = _load_timetable_csv()
    if df.empty and TIMETABLE_CSV.exists():
        return _build_race_timetable_fresh(conn, "cache_read_empty")

    state.update({
        "last_cache_decision": "HIT_REUSED",
        "cache_hits": int(state.get("cache_hits", 0) or 0) + 1,
        "last_scan_time_utc": str(scan_time_utc) if scan_time_utc else state.get("last_scan_time_utc"),
        "timetable_rows": int(len(df)),
    })
    _save_cache_state(state)
    _append_csv(CACHE_REFRESH_EVENTS_CSV, {
        "generated_utc": utc_now(),
        "event_type": "TIMETABLE_CACHE_HIT",
        "reason": "within_ttl",
        "cache_age_seconds": round(cache_age or 0, 3),
        "rows": int(len(df)),
    })
    return df


def build_race_timetable(conn: sqlite3.Connection) -> pd.DataFrame:
    return build_race_timetable_cached(conn)

def score_runner_memory(group: pd.DataFrame) -> Dict[str, Any]:
    group = group.sort_values("scan_time_utc").copy()
    latest = group.iloc[-1]
    prev = group.iloc[-2] if len(group) >= 2 else None
    first = group.iloc[0]

    current_back = safe_num(latest.get("best_back"))
    previous_back = safe_num(prev.get("best_back")) if prev is not None else current_back
    first_back = safe_num(first.get("best_back"))

    one_scan_ticks = ticks_moved(previous_back, current_back)
    total_ticks = ticks_moved(first_back, current_back)

    time_span_seconds = max(1.0, (latest["scan_time_utc"] - first["scan_time_utc"]).total_seconds()) if len(group) >= 2 else 1.0
    ticks_per_minute = round(total_ticks / (time_span_seconds / 60.0), 3)

    spread_now = safe_num(latest.get("spread_ticks"), 99)
    spread_prev = safe_num(prev.get("spread_ticks"), spread_now) if prev is not None else spread_now
    spread_compression = max(0.0, spread_prev - spread_now)

    back_size = safe_num(latest.get("back_size"))
    lay_size = safe_num(latest.get("lay_size"))
    pressure_ratio = round(back_size / max(lay_size, 0.01), 3)

    total_matched_now = safe_num(latest.get("total_matched"))
    total_matched_first = safe_num(first.get("total_matched"))
    liquidity_growth = max(0.0, total_matched_now - total_matched_first)

    minutes_to_start = safe_num(latest.get("minutes_to_start"), 999)
    hot_cfg = get_hotlist_config()
    sweet = hot_cfg["sweet_zone_min_minutes"] <= minutes_to_start <= hot_cfg["sweet_zone_max_minutes"]

    score = 0.0
    reasons: List[str] = []

    if one_scan_ticks > 0:
        score += min(25, one_scan_ticks * 10)
        reasons.append(f"shortened {one_scan_ticks:g} tick(s) this scan")
    if total_ticks > 0:
        score += min(20, total_ticks * 5)
        reasons.append(f"shortened {total_ticks:g} tick(s) across memory")
    if ticks_per_minute >= 1:
        score += 15
        reasons.append("positive momentum velocity")
    elif ticks_per_minute > 0:
        score += 7
        reasons.append("mild positive velocity")
    if spread_now <= 2:
        score += 12
        reasons.append("tradable spread")
    elif spread_now <= 4:
        score += 5
        reasons.append("watchable spread")
    if spread_compression > 0:
        score += min(10, spread_compression * 5)
        reasons.append("spread compressing")
    if total_matched_now >= 5000:
        score += 12
        reasons.append("decent market liquidity")
    elif total_matched_now >= 1000:
        score += 6
        reasons.append("some market liquidity")
    if liquidity_growth > 0:
        score += min(8, liquidity_growth / 1000)
        reasons.append("liquidity growing")
    if pressure_ratio >= 1.5:
        score += 6
        reasons.append("back/lay pressure imbalance")
    if sweet:
        score += 10
        reasons.append("sweet-zone time window")

    if current_back < 1.5 or current_back > 30:
        score -= 20
        reasons.append("outside broad research odds")
    if minutes_to_start < 2:
        score -= 25
        reasons.append("too close to off")
    if pd.isna(latest.get("best_lay")):
        score -= 25
        reasons.append("missing lay price")

    score = round(max(0.0, min(100.0, score)), 1)

    if score >= float(hot_cfg["candidate_threshold"]):
        tier = "CANDIDATE_READY"
    elif score >= float(hot_cfg["promotion_threshold"]):
        tier = "HOTLIST"
    elif score >= 25:
        tier = "WATCH"
    else:
        tier = "COLD"

    return {
        "generated_utc": utc_now(),
        "scan_time_utc": latest.get("scan_time_utc"),
        "market_id": latest.get("market_id"),
        "selection_id": int(latest.get("selection_id")),
        "market_region": latest.get("market_region", ""),
        "event_name": latest.get("event_name", ""),
        "market_name": latest.get("market_name", ""),
        "runner_name": latest.get("runner_name", ""),
        "start_time_utc": latest.get("start_time_utc"),
        "minutes_to_start": round(minutes_to_start, 2),
        "best_back": current_back,
        "best_lay": safe_num(latest.get("best_lay")),
        "spread_ticks": spread_now,
        "back_size": back_size,
        "lay_size": lay_size,
        "pressure_ratio": pressure_ratio,
        "total_matched": total_matched_now,
        "liquidity_growth": round(liquidity_growth, 2),
        "one_scan_momentum_ticks": round(one_scan_ticks, 2),
        "memory_momentum_ticks": round(total_ticks, 2),
        "momentum_velocity_ticks_per_min": ticks_per_minute,
        "spread_compression_ticks": round(spread_compression, 2),
        "memory_points": int(len(group)),
        "watch_score": score,
        "watch_tier": tier,
        "sweet_zone": bool(sweet),
        "positive_reasons": "; ".join(reasons),
    }


def build_hotlist_from_snapshots(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        pd.DataFrame().to_csv(HOTLIST_MEMORY_CSV, index=False)
        pd.DataFrame().to_csv(HOTLIST_CSV, index=False)
        return pd.DataFrame()

    rows = []
    for (_, _), group in df.groupby(["market_id", "selection_id"], dropna=False):
        try:
            rows.append(score_runner_memory(group))
        except Exception as exc:
            log(f"RUNNER_SCORE_ERROR {exc}")

    out = pd.DataFrame(rows)
    if out.empty:
        return out

    hot_cfg = get_hotlist_config()
    out = out.sort_values(["watch_score", "total_matched"], ascending=[False, False])
    out.to_csv(HOTLIST_MEMORY_CSV, index=False)

    hot = out[out["watch_tier"].isin(["HOTLIST", "CANDIDATE_READY"])].copy()
    if not hot.empty:
        max_runners = int(hot_cfg.get("max_hotlist_runners", 24))
        max_markets = int(hot_cfg.get("max_hotlist_markets", 8))
        selected_markets = hot["market_id"].drop_duplicates().head(max_markets).tolist()
        hot = hot[hot["market_id"].isin(selected_markets)].head(max_runners)
    hot.to_csv(HOTLIST_CSV, index=False)
    return hot


def append_cadence_event(status: Dict[str, Any]) -> None:
    row = pd.DataFrame([{
        "generated_utc": status.get("generated_utc"),
        "recommended_sleep_seconds": status.get("recommended_sleep_seconds"),
        "cadence_reason": status.get("cadence_reason"),
        "hotlist_count": status.get("hotlist_count"),
        "candidate_ready_count": status.get("candidate_ready_count"),
        "sweet_zone_hotlist_count": status.get("sweet_zone_hotlist_count"),
        "api_mode": status.get("api_mode"),
        "timetable_cache_decision": status.get("timetable_cache_decision"),
        "hotlist_update_seconds": status.get("hotlist_update_seconds"),
    }])
    if CADENCE_EVENTS_CSV.exists():
        try:
            old = pd.read_csv(CADENCE_EVENTS_CSV)
            row = pd.concat([old, row], ignore_index=True).tail(5000)
        except Exception:
            pass
    row.to_csv(CADENCE_EVENTS_CSV, index=False)


def recommend_sleep_seconds(hot: pd.DataFrame, cfg: Optional[Dict[str, Any]] = None) -> Tuple[int, str]:
    hot_cfg = cfg or get_hotlist_config()
    base = int(hot_cfg.get("base_interval_seconds", 60))
    normal = int(hot_cfg.get("normal_interval_seconds", base))
    sweet_interval = int(hot_cfg.get("sweet_zone_interval_seconds", 20))
    hot_interval = int(hot_cfg.get("hotlist_interval_seconds", 15))
    minimum = int(hot_cfg.get("minimum_interval_seconds", 12))

    if hot is None or hot.empty:
        return max(minimum, normal), "no_hotlist_candidates"

    candidate_ready = int((hot.get("watch_tier", pd.Series(dtype=str)).astype(str) == "CANDIDATE_READY").sum())
    sweet = int(hot.get("sweet_zone", pd.Series(dtype=bool)).fillna(False).astype(bool).sum())

    if candidate_ready > 0:
        return max(minimum, min(hot_interval, sweet_interval)), "candidate_ready_hotlist"
    if sweet > 0:
        return max(minimum, sweet_interval), "sweet_zone_hotlist"
    return max(minimum, hot_interval), "general_hotlist"


def update_hotlist_from_scan(db_path: str | Path = DB_PATH, scan_time_utc: Optional[str] = None) -> Dict[str, Any]:
    db_path = Path(db_path)
    status: Dict[str, Any] = {
        "generated_utc": utc_now(),
        "mode": "v16_3_hotlist_scanner_intelligence",
        "enabled": bool(get_hotlist_config().get("enabled", True)),
        "api_mode": "COMPLIANT_RESEARCH_ONLY",
        "live_betting": "OFF",
        "order_placement": "DISABLED",
        "aus_paper_trading": "OFF_UNLESS_EXPLICITLY_ENABLED_ELSEWHERE",
        "db_path": str(db_path),
    }

    if not status["enabled"]:
        status.update({"hotlist_count": 0, "candidate_ready_count": 0, "recommended_sleep_seconds": get_hotlist_config().get("base_interval_seconds", 60), "cadence_reason": "hotlist_disabled"})
        HOTLIST_STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
        return status

    if not db_path.exists():
        status.update({"error": f"DB not found: {db_path}", "hotlist_count": 0, "recommended_sleep_seconds": 60, "cadence_reason": "db_missing"})
        HOTLIST_STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
        return status

    started_update = time.perf_counter()
    try:
        with connect(db_path) as conn:
            scan_time = scan_time_utc or latest_scan_time(conn)
            read_started = time.perf_counter()
            df = read_recent_snapshots(conn, scan_time, limit_scans=int(get_hotlist_config().get("snapshot_memory_limit_scans", 3)))
            snapshot_read_seconds = round(time.perf_counter() - read_started, 4)
            timetable = build_race_timetable_cached(conn, scan_time_utc=scan_time)
    except Exception as exc:
        status.update({"error": str(exc), "hotlist_count": 0, "recommended_sleep_seconds": 60, "cadence_reason": "db_read_error"})
        HOTLIST_STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
        log(f"UPDATE_FAILED {exc}")
        return status

    hot = build_hotlist_from_snapshots(df)
    sleep, reason = recommend_sleep_seconds(hot)

    candidate_ready = 0 if hot.empty else int((hot["watch_tier"].astype(str) == "CANDIDATE_READY").sum())
    sweet = 0 if hot.empty else int(hot["sweet_zone"].fillna(False).astype(bool).sum())

    cache_state = _cache_state()
    update_seconds = round(time.perf_counter() - started_update, 4)
    status.update({
        "scan_time_utc": str(scan_time) if scan_time else None,
        "snapshot_rows_scored": int(len(df)),
        "markets_in_memory": int(df["market_id"].nunique()) if not df.empty and "market_id" in df.columns else 0,
        "runners_in_memory": int(df[["market_id", "selection_id"]].drop_duplicates().shape[0]) if not df.empty else 0,
        "race_timetable_rows": int(len(timetable)) if timetable is not None else 0,
        "hotlist_update_seconds": update_seconds,
        "snapshot_read_seconds": snapshot_read_seconds,
        "timetable_cache_decision": cache_state.get("last_cache_decision"),
        "timetable_cache_hits": int(cache_state.get("cache_hits", 0) or 0),
        "timetable_cache_misses": int(cache_state.get("cache_misses", 0) or 0),
        "timetable_last_rebuild_seconds": cache_state.get("last_rebuild_seconds"),
        "hotlist_count": int(len(hot)) if hot is not None else 0,
        "candidate_ready_count": candidate_ready,
        "sweet_zone_hotlist_count": sweet,
        "recommended_sleep_seconds": int(sleep),
        "cadence_reason": reason,
        "hotlist_csv": str(HOTLIST_CSV),
        "memory_csv": str(HOTLIST_MEMORY_CSV),
        "cadence_events_csv": str(CADENCE_EVENTS_CSV),
        "top_hotlist": hot.head(10).to_dict(orient="records") if hot is not None and not hot.empty else [],
    })

    HOTLIST_STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
    append_cadence_event(status)
    _append_csv(SCANNER_TIMING_CSV, {
        "generated_utc": status.get("generated_utc"),
        "scan_time_utc": status.get("scan_time_utc"),
        "hotlist_update_seconds": update_seconds,
        "snapshot_read_seconds": snapshot_read_seconds,
        "timetable_cache_decision": status.get("timetable_cache_decision"),
        "snapshot_rows_scored": status.get("snapshot_rows_scored"),
        "race_timetable_rows": status.get("race_timetable_rows"),
        "recommended_sleep_seconds": status.get("recommended_sleep_seconds"),
    })
    return status


def get_adaptive_sleep_seconds(config_path: str | Path = CONFIG_PATH) -> int:
    started = time.perf_counter()
    hot_cfg = get_hotlist_config()
    try:
        cached_status = _fresh_status_for_sleep(hot_cfg)
        if cached_status is not None:
            sleep = int(cached_status.get("recommended_sleep_seconds") or hot_cfg.get("base_interval_seconds", 60))
            elapsed = round(time.perf_counter() - started, 4)
            _append_csv(CADENCE_QUERY_TIMING_CSV, {
                "generated_utc": utc_now(),
                "decision": "REUSED_FRESH_STATUS",
                "elapsed_seconds": elapsed,
                "recommended_sleep_seconds": sleep,
                "status_age_seconds": round(_age_seconds(cached_status.get("generated_utc")) or 0, 3),
            })
            return sleep

        status = update_hotlist_from_scan()
        sleep = int(status.get("recommended_sleep_seconds") or hot_cfg.get("base_interval_seconds", 60))
        elapsed = round(time.perf_counter() - started, 4)
        _append_csv(CADENCE_QUERY_TIMING_CSV, {
            "generated_utc": utc_now(),
            "decision": "REFRESHED_STATUS",
            "elapsed_seconds": elapsed,
            "recommended_sleep_seconds": sleep,
            "status_age_seconds": 0,
        })
        return sleep
    except Exception as exc:
        elapsed = round(time.perf_counter() - started, 4)
        log(f"ADAPTIVE_SLEEP_FALLBACK {exc}")
        _append_csv(CADENCE_QUERY_TIMING_CSV, {
            "generated_utc": utc_now(),
            "decision": "FALLBACK_ERROR",
            "elapsed_seconds": elapsed,
            "recommended_sleep_seconds": int(hot_cfg.get("base_interval_seconds", 60)),
            "error": str(exc),
        })
        return int(hot_cfg.get("base_interval_seconds", 60))

def build_hotlist_summary() -> Dict[str, Any]:
    try:
        status = update_hotlist_from_scan()
    except Exception:
        status = {}
    hot = pd.DataFrame()
    mem = pd.DataFrame()
    try:
        if HOTLIST_CSV.exists():
            hot = pd.read_csv(HOTLIST_CSV)
    except Exception:
        pass
    try:
        if HOTLIST_MEMORY_CSV.exists():
            mem = pd.read_csv(HOTLIST_MEMORY_CSV)
    except Exception:
        pass
    return {"status": status, "hotlist": hot, "memory": mem}


def main() -> None:
    status = update_hotlist_from_scan()
    print(json.dumps(status, indent=2, default=str))


if __name__ == "__main__":
    main()
