from __future__ import annotations

"""
Betfair Research Platform v19.1 Phase 4
Candidate Survivability & Progressive Confidence Layer

Research-only layer that observes rejected/non-final candidates and records progressive
candidate states without placing orders, changing paper-trade gates, or mutating the
existing scanner database schema.
"""

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

ROOT = Path.cwd()
DB_DEFAULT = ROOT / "betfair_trading_lab.db"
CONFIG_PATH = ROOT / "strategy_config.json"
EXPORT_DIR = ROOT / "Exports" / "CandidateSurvivability_v19_1"
EXPORT_DIR.mkdir(parents=True, exist_ok=True)

STATUS_JSON = EXPORT_DIR / "candidate_survivability_status_v19_1.json"
STATES_CSV = EXPORT_DIR / "candidate_survivability_states_v19_1.csv"
FILTER_ANALYSIS_JSON = EXPORT_DIR / "candidate_filter_analysis_v19_1.json"
EVENTS_CSV = EXPORT_DIR / "candidate_survivability_events_v19_1.csv"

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


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        if value is None or pd.isna(value):
            return default
        return int(float(value))
    except Exception:
        return default


def load_json(path: Path) -> Dict[str, Any]:
    try:
        if path.exists():
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def load_config(root: Path = ROOT) -> Dict[str, Any]:
    return load_json(root / "strategy_config.json")


def get_phase4_config(root: Path = ROOT) -> Dict[str, Any]:
    cfg = load_config(root)
    phase_cfg = cfg.get("candidate_survivability_v19_1", {}) if isinstance(cfg, dict) else {}
    defaults: Dict[str, Any] = {
        "enabled": True,
        "max_rows_per_scan": 500,
        "state_export_tail_rows": 25000,
        "analysis_lookback_scans": 12,
        "progressive_min_score": 30.0,
        "emerging_min_score": 40.0,
        "viable_watch_min_score": 55.0,
        "execution_shadow_min_score": 70.0,
        "max_shadow_spread_ticks": 8,
        "max_shadow_minutes_to_start": 240.0,
        "min_shadow_total_matched": 250.0,
        "discovery_mode_more_permissive": True,
        "paper_trade_gate_unchanged": True,
        "research_only_note": "Progressive candidate states only. Does not place orders and does not open paper trades.",
    }
    if isinstance(phase_cfg, dict):
        defaults.update(phase_cfg)
    return defaults


def connect(db_path: Path | str) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def nearest_tick(price: float) -> float:
    return min(TICKS, key=lambda t: abs(t - float(price)))


def tick_index(price: float) -> int:
    return TICKS.index(nearest_tick(float(price)))


def ticks_moved(previous: Any, current: Any) -> float:
    try:
        if previous is None or current is None or pd.isna(previous) or pd.isna(current):
            return 0.0
        return float(tick_index(float(previous)) - tick_index(float(current)))
    except Exception:
        return 0.0


def latest_scan_time(conn: sqlite3.Connection) -> Optional[str]:
    if not table_exists(conn, "price_snapshots"):
        return None
    row = conn.execute("SELECT MAX(scan_time_utc) FROM price_snapshots").fetchone()
    return str(row[0]) if row and row[0] else None


def read_recent_snapshot_memory(conn: sqlite3.Connection, scan_time_utc: Optional[str], lookback_scans: int) -> pd.DataFrame:
    if not table_exists(conn, "price_snapshots"):
        return pd.DataFrame()
    if not scan_time_utc:
        scan_time_utc = latest_scan_time(conn)
    if not scan_time_utc:
        return pd.DataFrame()

    scans = pd.read_sql_query(
        "SELECT DISTINCT scan_time_utc FROM price_snapshots WHERE scan_time_utc <= ? ORDER BY scan_time_utc DESC LIMIT ?",
        conn,
        params=(scan_time_utc, int(max(1, lookback_scans))),
    )
    if scans.empty:
        return pd.DataFrame()
    values = scans["scan_time_utc"].astype(str).tolist()
    placeholders = ",".join(["?"] * len(values))
    df = pd.read_sql_query(
        f"SELECT * FROM price_snapshots WHERE scan_time_utc IN ({placeholders}) ORDER BY market_id, selection_id, scan_time_utc",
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
    return df.dropna(subset=["scan_time_utc", "market_id", "selection_id"])


def load_aux_csv(root: Path, rel: str) -> pd.DataFrame:
    path = root / rel
    try:
        if path.exists() and path.stat().st_size > 2:
            return pd.read_csv(path)
    except Exception:
        pass
    return pd.DataFrame()


def build_aux_maps(root: Path) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, Dict[str, Any]]]:
    router = load_aux_csv(root, "Exports/MarketRouter_v19_1/market_router_decisions_v19_1.csv")
    elasticity = load_aux_csv(root, "Exports/CadenceElasticity_v19_1/cadence_elasticity_decisions_v19_1.csv")
    router_map: Dict[str, Dict[str, Any]] = {}
    elasticity_map: Dict[str, Dict[str, Any]] = {}
    if not router.empty and "market_id" in router.columns:
        for _, row in router.tail(5000).iterrows():
            router_map[str(row.get("market_id"))] = row.to_dict()
    if not elasticity.empty and "market_id" in elasticity.columns:
        for _, row in elasticity.tail(5000).iterrows():
            elasticity_map[str(row.get("market_id"))] = row.to_dict()
    return router_map, elasticity_map


def assess_filter_pressure(row: Dict[str, Any], cfg: Dict[str, Any]) -> Tuple[List[str], List[str]]:
    """Return hard blockers and soft warnings for progressive research states."""
    blockers: List[str] = []
    warnings: List[str] = []

    best_back = safe_float(row.get("best_back"))
    best_lay = safe_float(row.get("best_lay"))
    spread = safe_float(row.get("spread_ticks"), 999)
    total = safe_float(row.get("total_matched"))
    back_size = safe_float(row.get("back_size"))
    lay_size = safe_float(row.get("lay_size"))
    minutes = safe_float(row.get("minutes_to_start"), 999)

    if best_back <= 0 or best_lay <= 0:
        blockers.append("missing_back_or_lay")
    if best_back < 1.3 or best_back > 60:
        blockers.append("odds_extreme")
    elif best_back > 30:
        warnings.append("odds_wide_research")
    if spread > safe_float(cfg.get("max_shadow_spread_ticks", 8), 8):
        blockers.append("spread_extreme")
    elif spread > 4:
        warnings.append("spread_watch_only")
    if total < safe_float(cfg.get("min_shadow_total_matched", 250), 250):
        blockers.append("liquidity_extreme_low")
    elif total < 1000:
        warnings.append("liquidity_low_watch_only")
    if back_size <= 0 or lay_size <= 0:
        blockers.append("visible_depth_missing")
    if minutes < 1.0:
        blockers.append("too_close_to_off_for_discovery")
    elif minutes < 3:
        warnings.append("near_off_only")
    if minutes > safe_float(cfg.get("max_shadow_minutes_to_start", 240), 240):
        warnings.append("distant_race")

    return blockers, warnings


def score_progressive_state(group: pd.DataFrame, router_map: Dict[str, Dict[str, Any]], elasticity_map: Dict[str, Dict[str, Any]], cfg: Dict[str, Any]) -> Dict[str, Any]:
    group = group.sort_values("scan_time_utc")
    latest = group.iloc[-1].to_dict()
    first = group.iloc[0].to_dict()
    prev = group.iloc[-2].to_dict() if len(group) >= 2 else latest

    market_id = str(latest.get("market_id"))
    selection_id = safe_int(latest.get("selection_id"))
    current = safe_float(latest.get("best_back"))
    previous = safe_float(prev.get("best_back"), current)
    first_price = safe_float(first.get("best_back"), current)
    one_scan_ticks = ticks_moved(previous, current)
    memory_ticks = ticks_moved(first_price, current)

    time_span = 1.0
    try:
        time_span = max(1.0, (latest["scan_time_utc"] - first["scan_time_utc"]).total_seconds())
    except Exception:
        pass
    velocity = memory_ticks / (time_span / 60.0)

    spread = safe_float(latest.get("spread_ticks"), 999)
    total = safe_float(latest.get("total_matched"))
    back_size = safe_float(latest.get("back_size"))
    lay_size = safe_float(latest.get("lay_size"))
    minutes = safe_float(latest.get("minutes_to_start"), 999)
    pressure_ratio = round(back_size / max(lay_size, 0.01), 3)
    liquidity_growth = max(0.0, total - safe_float(first.get("total_matched")))
    spread_prev = safe_float(prev.get("spread_ticks"), spread)
    spread_compression = max(0.0, spread_prev - spread)

    router = router_map.get(market_id, {})
    elasticity = elasticity_map.get(market_id, {})
    route_tier = str(router.get("route_tier") or router.get("selected_tier") or router.get("tier") or "UNKNOWN")
    route_reason = str(router.get("route_reason") or router.get("decision_reason") or "")
    elastic_action = str(elasticity.get("elastic_action") or elasticity.get("action") or "")

    score = 0.0
    reasons: List[str] = []

    if one_scan_ticks > 0:
        score += min(18, one_scan_ticks * 8)
        reasons.append(f"shortened_{one_scan_ticks:g}_ticks_this_scan")
    if memory_ticks > 0:
        score += min(22, memory_ticks * 4)
        reasons.append(f"shortened_{memory_ticks:g}_ticks_across_memory")
    if velocity > 0:
        score += min(12, velocity * 120)
        reasons.append("positive_momentum_velocity")
    if spread <= 1:
        score += 14
        reasons.append("one_tick_spread")
    elif spread <= 2:
        score += 10
        reasons.append("tradable_spread")
    elif spread <= 4:
        score += 4
        reasons.append("watchable_spread")
    if spread_compression > 0:
        score += min(10, spread_compression * 5)
        reasons.append("spread_compressing")
    if total >= 10000:
        score += 14
        reasons.append("strong_liquidity")
    elif total >= 2500:
        score += 9
        reasons.append("usable_liquidity")
    elif total >= 500:
        score += 4
        reasons.append("early_liquidity")
    if liquidity_growth > 0:
        score += min(10, liquidity_growth / 2500)
        reasons.append("liquidity_growth")
    if pressure_ratio >= 1.5:
        score += 6
        reasons.append("back_lay_pressure_imbalance")
    if 3 <= minutes <= 30:
        score += 12
        reasons.append("execution_discovery_window")
    elif 30 < minutes <= 90:
        score += 7
        reasons.append("pre_execution_watch_window")
    elif 90 < minutes <= 180:
        score += 3
        reasons.append("early_watch_window")
    if route_tier in {"HOT_REPLAY", "EXECUTION_WINDOW"}:
        score += 10
        reasons.append(f"router_{route_tier.lower()}")
    elif route_tier == "WATCHLIST":
        score += 5
        reasons.append("router_watchlist")
    if "anti_starvation" in route_reason:
        score += 2
        reasons.append("discovery_preserved")
    if elastic_action in {"CONTRACT", "BURST"}:
        score += 8
        reasons.append("elasticity_pressure")

    blockers, warnings = assess_filter_pressure(latest, cfg)
    if blockers:
        score -= min(35, 14 * len(blockers))
    if warnings:
        score -= min(12, 3 * len(warnings))

    score = round(max(0.0, min(100.0, score)), 1)

    if blockers:
        state = "QUALITY_BLOCKED"
    elif score >= safe_float(cfg.get("execution_shadow_min_score", 70), 70):
        state = "EXECUTION_READY_SHADOW"
    elif score >= safe_float(cfg.get("viable_watch_min_score", 55), 55):
        state = "VIABLE_WATCH"
    elif score >= safe_float(cfg.get("emerging_min_score", 40), 40):
        state = "EMERGING"
    elif score >= safe_float(cfg.get("progressive_min_score", 30), 30):
        state = "OBSERVED_PRESSURE"
    else:
        state = "OBSERVED_NOISE"

    return {
        "generated_utc": utc_now(),
        "scan_time_utc": str(latest.get("scan_time_utc")),
        "market_id": market_id,
        "selection_id": selection_id,
        "market_region": latest.get("market_region", ""),
        "event_name": latest.get("event_name", ""),
        "market_name": latest.get("market_name", ""),
        "runner_name": latest.get("runner_name", ""),
        "start_time_utc": str(latest.get("start_time_utc")),
        "minutes_to_start": round(minutes, 2),
        "best_back": current,
        "best_lay": safe_float(latest.get("best_lay")),
        "spread_ticks": spread,
        "back_size": back_size,
        "lay_size": lay_size,
        "total_matched": total,
        "liquidity_growth": round(liquidity_growth, 2),
        "one_scan_momentum_ticks": round(one_scan_ticks, 2),
        "memory_momentum_ticks": round(memory_ticks, 2),
        "momentum_velocity_ticks_per_min": round(velocity, 4),
        "spread_compression_ticks": round(spread_compression, 2),
        "pressure_ratio": pressure_ratio,
        "memory_points": int(len(group)),
        "router_tier": route_tier,
        "router_reason": route_reason,
        "elastic_action": elastic_action,
        "progressive_score": score,
        "progressive_state": state,
        "hard_blockers": ";".join(blockers),
        "soft_warnings": ";".join(warnings),
        "positive_reasons": ";".join(reasons),
        "paper_trade_allowed": False,
        "research_only": True,
    }


def append_events(status: Dict[str, Any]) -> None:
    row = pd.DataFrame([{
        "generated_utc": status.get("generated_utc"),
        "scan_time_utc": status.get("scan_time_utc"),
        "rows_scored": status.get("rows_scored"),
        "state_counts_json": json.dumps(status.get("progressive_state_counts", {}), sort_keys=True),
        "conversion_candidates": status.get("survivability_candidates", 0),
        "quality_blocked": status.get("quality_blocked", 0),
        "research_only": True,
    }])
    if EVENTS_CSV.exists():
        try:
            old = pd.read_csv(EVENTS_CSV)
            row = pd.concat([old, row], ignore_index=True).tail(10000)
        except Exception:
            pass
    row.to_csv(EVENTS_CSV, index=False)


def analyse_filter_pressure(states: pd.DataFrame, rejection_stats: Dict[str, Any]) -> Dict[str, Any]:
    hard_counts: Dict[str, int] = {}
    warning_counts: Dict[str, int] = {}
    if not states.empty:
        for raw in states.get("hard_blockers", pd.Series(dtype=str)).fillna("").astype(str):
            for item in [x for x in raw.split(";") if x]:
                hard_counts[item] = hard_counts.get(item, 0) + 1
        for raw in states.get("soft_warnings", pd.Series(dtype=str)).fillna("").astype(str):
            for item in [x for x in raw.split(";") if x]:
                warning_counts[item] = warning_counts.get(item, 0) + 1
    return {
        "generated_utc": utc_now(),
        "existing_rejection_stats": rejection_stats,
        "progressive_hard_blockers": hard_counts,
        "progressive_soft_warnings": warning_counts,
        "interpretation": {
            "hard_blockers": "Remain protective research gates; do not open paper trades.",
            "soft_warnings": "Useful for progressive discovery states; should not erase behavioural telemetry.",
            "phase4_intent": "Retain behavioural signal before binary candidate rejection while leaving execution gates unchanged.",
        },
    }


def run_candidate_survivability(
    root: Path | str = ROOT,
    db_path: Path | str = DB_DEFAULT,
    scan_time_utc: Optional[str] = None,
) -> Dict[str, Any]:
    root = Path(root)
    db_path = Path(db_path)
    export_dir = root / "Exports" / "CandidateSurvivability_v19_1"
    export_dir.mkdir(parents=True, exist_ok=True)
    global EXPORT_DIR, STATUS_JSON, STATES_CSV, FILTER_ANALYSIS_JSON, EVENTS_CSV
    EXPORT_DIR = export_dir
    STATUS_JSON = EXPORT_DIR / "candidate_survivability_status_v19_1.json"
    STATES_CSV = EXPORT_DIR / "candidate_survivability_states_v19_1.csv"
    FILTER_ANALYSIS_JSON = EXPORT_DIR / "candidate_filter_analysis_v19_1.json"
    EVENTS_CSV = EXPORT_DIR / "candidate_survivability_events_v19_1.csv"

    phase_cfg = get_phase4_config(root)
    status: Dict[str, Any] = {
        "tool": "Candidate Survivability & Progressive Confidence v19.1 Phase 4",
        "generated_utc": utc_now(),
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "phase": "PHASE_4_CANDIDATE_SURVIVABILITY_PROGRESSIVE_CONFIDENCE",
        "enabled": bool(phase_cfg.get("enabled", True)),
        "db_path": str(db_path),
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "opens_paper_trades": False,
            "modifies_database_schema": False,
            "research_only": True,
        },
    }

    if not status["enabled"]:
        status.update({"rows_scored": 0, "cadence": "disabled"})
        STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
        return status
    if not db_path.exists():
        status.update({"error": f"DB not found: {db_path}", "rows_scored": 0})
        STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
        return status

    try:
        with connect(db_path) as conn:
            scan_time = scan_time_utc or latest_scan_time(conn)
            memory = read_recent_snapshot_memory(conn, scan_time, safe_int(phase_cfg.get("analysis_lookback_scans", 12), 12))
    except Exception as exc:
        status.update({"error": str(exc), "rows_scored": 0})
        STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
        return status

    router_map, elasticity_map = build_aux_maps(root)
    rows: List[Dict[str, Any]] = []
    if not memory.empty:
        for (_, _), group in memory.groupby(["market_id", "selection_id"], dropna=False):
            try:
                rows.append(score_progressive_state(group, router_map, elasticity_map, phase_cfg))
            except Exception:
                continue

    states = pd.DataFrame(rows)
    if not states.empty:
        states = states.sort_values(["progressive_score", "total_matched"], ascending=[False, False])
        states = states.head(safe_int(phase_cfg.get("max_rows_per_scan", 500), 500))

    if STATES_CSV.exists():
        try:
            old = pd.read_csv(STATES_CSV)
            states_out = pd.concat([old, states], ignore_index=True).tail(safe_int(phase_cfg.get("state_export_tail_rows", 25000), 25000))
        except Exception:
            states_out = states
    else:
        states_out = states
    states_out.to_csv(STATES_CSV, index=False)

    rejection_stats = load_json(root / "rejection_stats.json")
    filter_analysis = analyse_filter_pressure(states, rejection_stats)
    FILTER_ANALYSIS_JSON.write_text(json.dumps(filter_analysis, indent=2, default=str), encoding="utf-8")

    state_counts = states["progressive_state"].value_counts().to_dict() if not states.empty and "progressive_state" in states.columns else {}
    survivability_states = {"OBSERVED_PRESSURE", "EMERGING", "VIABLE_WATCH", "EXECUTION_READY_SHADOW"}
    survivability_candidates = int(states[states["progressive_state"].isin(survivability_states)].shape[0]) if not states.empty else 0
    quality_blocked = int((states.get("progressive_state", pd.Series(dtype=str)) == "QUALITY_BLOCKED").sum()) if not states.empty else 0

    status.update({
        "scan_time_utc": str(scan_time) if scan_time else None,
        "snapshot_memory_rows": int(len(memory)),
        "rows_scored": int(len(states)),
        "progressive_state_counts": state_counts,
        "survivability_candidates": survivability_candidates,
        "quality_blocked": quality_blocked,
        "top_progressive_states": states.head(12).to_dict(orient="records") if not states.empty else [],
        "outputs": {
            "states_csv": str(STATES_CSV),
            "status_json": str(STATUS_JSON),
            "filter_analysis_json": str(FILTER_ANALYSIS_JSON),
            "events_csv": str(EVENTS_CSV),
        },
        "implementation_note": "Phase 4 is a shadow/progressive confidence layer. Existing paper-trade and candidate gates remain unchanged.",
    })

    STATUS_JSON.write_text(json.dumps(status, indent=2, default=str), encoding="utf-8")
    append_events(status)
    return status


def main() -> None:
    status = run_candidate_survivability()
    print(json.dumps(status, indent=2, default=str))


if __name__ == "__main__":
    main()
