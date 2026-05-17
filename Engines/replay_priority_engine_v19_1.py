from __future__ import annotations

"""
Betfair Research Platform v19.1 Phase 1
Replay Priority Scoring Layer

Purpose:
- Convert existing scanner snapshots, v16.3 hotlist memory, and v19 acquisition plan
  into replay-priority telemetry.
- Identify markets/runners that deserve richer future cadence routing.
- Remain research-only and non-invasive.

Safety:
- Does not call Betfair API.
- Does not place, cancel, replace, or manage orders.
- Does not alter paper trades.
- Does not mutate scanner behaviour.
- Does not require database schema changes.
- Reads SQLite using WAL/busy-timeout settings and writes CSV/JSON exports only.
"""

import json
import sqlite3
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

TOOL = "Replay Priority Scoring Layer v19.1 Phase 1"
MODE = "RESEARCH_ONLY_NO_LIVE_BETTING"

ROOT = Path(__file__).resolve().parent.parent
DB_DEFAULT = ROOT / "betfair_trading_lab.db"
EXPORTS = ROOT / "Exports"
ACQ_EXPORTS = EXPORTS / "Acquisition_v19"
LOGS = ROOT / "Logs"
CONFIG_PATH = ROOT / "strategy_config.json"

OUT_DIR = EXPORTS / "ReplayPriority_v19_1"
OUT_PRIORITY_CSV = OUT_DIR / "replay_priority_scores_v19_1.csv"
OUT_MARKET_CSV = OUT_DIR / "replay_priority_market_summary_v19_1.csv"
OUT_REPORT_JSON = OUT_DIR / "replay_priority_report_v19_1.json"
OUT_EVENTS_CSV = OUT_DIR / "replay_priority_generation_events_v19_1.csv"
LOG_PATH = LOGS / "replay_priority_engine_v19_1.log"

HOTLIST_MEMORY_CSV = EXPORTS / "candidate_memory_v16_3.csv"
HOTLIST_CSV = EXPORTS / "hotlist_candidates_v16_3.csv"
ACQUISITION_PLAN_CSV = ACQ_EXPORTS / "adaptive_market_acquisition_plan_v19.csv"
ACQUISITION_REPORT_JSON = ACQ_EXPORTS / "api_acquisition_report_v19.json"
ROOT_ACQUISITION_PLAN_CSV = ROOT / "adaptive_market_acquisition_plan_v19.csv"
ROOT_ACQUISITION_REPORT_JSON = ROOT / "api_acquisition_report_v19.json"

for folder in (OUT_DIR, LOGS):
    folder.mkdir(parents=True, exist_ok=True)


@dataclass
class ReplayPriorityConfig:
    recent_scan_limit: int = 8
    stale_market_minutes: float = 360.0
    discovery_threshold: float = 0.0
    watchlist_threshold: float = 40.0
    hot_replay_threshold: float = 62.0
    execution_window_threshold: float = 78.0
    execution_window_min_minutes: float = 2.0
    execution_window_max_minutes: float = 12.0
    hot_replay_max_markets: int = 8
    execution_window_max_markets: int = 4
    min_recommended_interval_seconds: int = 2
    discovery_interval_seconds: int = 120
    watchlist_interval_seconds: int = 30
    hot_replay_interval_seconds: int = 8
    execution_window_interval_seconds: int = 2


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def log(message: str) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(f"{utc_now()} | {message}\n")
    except Exception:
        # Logging must never break the scanner/research pipeline.
        pass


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
    if not path.exists():
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        log(f"JSON_READ_FAILED path={path} error={exc}")
        return {}


def load_config(root: Path = ROOT) -> Dict[str, Any]:
    path = root / "strategy_config.json"
    if not path.exists():
        return {}
    return load_json(path)


def replay_priority_config(root: Path = ROOT) -> ReplayPriorityConfig:
    raw = load_config(root)
    cfg = ReplayPriorityConfig()
    section = raw.get("replay_priority_v19_1", {}) if isinstance(raw, dict) else {}
    if not isinstance(section, dict):
        return cfg
    merged = asdict(cfg)
    for key in merged:
        if key in section:
            merged[key] = section[key]
    try:
        return ReplayPriorityConfig(**merged)
    except Exception as exc:
        log(f"CONFIG_PARSE_FAILED using defaults error={exc}")
        return cfg


def connect_readonly(db_path: Path = DB_DEFAULT) -> sqlite3.Connection:
    """Open SQLite safely for research reads.

    SQLite PRAGMAs are connection scoped. WAL and busy_timeout keep this compatible
    with the existing scanner's write pattern, while this engine does no schema
    mutation and no table writes.
    """
    conn = sqlite3.connect(str(db_path), timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    try:
        row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
        return row is not None
    except Exception:
        return False


def read_recent_price_snapshots(db_path: Path, scan_limit: int) -> pd.DataFrame:
    if not db_path.exists():
        log(f"DB_MISSING {db_path}")
        return pd.DataFrame()
    try:
        with connect_readonly(db_path) as conn:
            if not table_exists(conn, "price_snapshots"):
                return pd.DataFrame()
            scans = pd.read_sql_query(
                "SELECT DISTINCT scan_time_utc FROM price_snapshots ORDER BY scan_time_utc DESC LIMIT ?",
                conn,
                params=(int(scan_limit),),
            )
            if scans.empty:
                return pd.DataFrame()
            scan_values = scans["scan_time_utc"].astype(str).tolist()
            placeholders = ",".join(["?"] * len(scan_values))
            df = pd.read_sql_query(
                f"""
                SELECT *
                FROM price_snapshots
                WHERE scan_time_utc IN ({placeholders})
                ORDER BY market_id, selection_id, scan_time_utc
                """,
                conn,
                params=scan_values,
            )
    except Exception as exc:
        log(f"SNAPSHOT_READ_FAILED error={exc}")
        return pd.DataFrame()

    return normalise_snapshot_frame(df)


def normalise_snapshot_frame(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    for col in ["scan_time_utc", "start_time_utc"]:
        if col in out.columns:
            out[col] = pd.to_datetime(out[col], utc=True, errors="coerce")
    numeric_cols = [
        "selection_id", "minutes_to_start", "best_back", "best_lay", "spread_ticks",
        "back_size", "lay_size", "total_matched",
    ]
    for col in numeric_cols:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    required = [c for c in ["scan_time_utc", "market_id", "selection_id"] if c in out.columns]
    if required:
        out = out.dropna(subset=required)
    return out.sort_values([c for c in ["market_id", "selection_id", "scan_time_utc"] if c in out.columns])


def read_csv_if_exists(paths: Iterable[Path]) -> pd.DataFrame:
    for path in paths:
        if path.exists():
            try:
                return pd.read_csv(path)
            except Exception as exc:
                log(f"CSV_READ_FAILED path={path} error={exc}")
    return pd.DataFrame()


def load_hotlist_memory(root: Path = ROOT) -> pd.DataFrame:
    candidates = [root / "Exports" / "candidate_memory_v16_3.csv", root / "candidate_memory_v16_3.csv", HOTLIST_MEMORY_CSV]
    df = read_csv_if_exists(candidates)
    if df.empty:
        return df
    if "scan_time_utc" in df.columns:
        df["scan_time_utc"] = pd.to_datetime(df["scan_time_utc"], utc=True, errors="coerce")
    for col in [
        "selection_id", "minutes_to_start", "best_back", "best_lay", "spread_ticks",
        "back_size", "lay_size", "pressure_ratio", "total_matched", "liquidity_growth",
        "one_scan_momentum_ticks", "memory_momentum_ticks", "momentum_velocity_ticks_per_min",
        "spread_compression_ticks", "memory_points", "watch_score",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_acquisition_plan(root: Path = ROOT) -> pd.DataFrame:
    candidates = [
        root / "Exports" / "Acquisition_v19" / "adaptive_market_acquisition_plan_v19.csv",
        root / "adaptive_market_acquisition_plan_v19.csv",
        ACQUISITION_PLAN_CSV,
        ROOT_ACQUISITION_PLAN_CSV,
    ]
    df = read_csv_if_exists(candidates)
    if df.empty:
        return df
    for col in ["recommended_interval_seconds", "research_value_score"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def latest_snapshot_features(df: pd.DataFrame) -> pd.DataFrame:
    """Build runner-level memory from raw price snapshots.

    Used when v16.3 memory CSV is missing or incomplete. This keeps Phase 1 useful
    without requiring the live scanner to be running.
    """
    if df.empty or "market_id" not in df.columns or "selection_id" not in df.columns:
        return pd.DataFrame()

    rows: List[Dict[str, Any]] = []
    for (_, _), group in df.groupby(["market_id", "selection_id"], dropna=False):
        g = group.sort_values("scan_time_utc").copy()
        if g.empty:
            continue
        latest = g.iloc[-1]
        first = g.iloc[0]
        prev = g.iloc[-2] if len(g) > 1 else latest

        current_back = safe_float(latest.get("best_back"))
        previous_back = safe_float(prev.get("best_back"), current_back)
        first_back = safe_float(first.get("best_back"), current_back)
        one_scan_momentum = max(0.0, previous_back - current_back)
        memory_momentum = max(0.0, first_back - current_back)

        span_seconds = 1.0
        try:
            span_seconds = max(1.0, (latest["scan_time_utc"] - first["scan_time_utc"]).total_seconds())
        except Exception:
            pass
        velocity = memory_momentum / (span_seconds / 60.0)

        spread_now = safe_float(latest.get("spread_ticks"), 99.0)
        spread_prev = safe_float(prev.get("spread_ticks"), spread_now)
        spread_compression = max(0.0, spread_prev - spread_now)
        back_size = safe_float(latest.get("back_size"))
        lay_size = safe_float(latest.get("lay_size"))
        pressure = round(back_size / max(lay_size, 0.01), 3)
        liquidity_growth = max(0.0, safe_float(latest.get("total_matched")) - safe_float(first.get("total_matched")))

        rows.append({
            "generated_utc": utc_now(),
            "scan_time_utc": latest.get("scan_time_utc"),
            "market_id": latest.get("market_id"),
            "selection_id": safe_int(latest.get("selection_id")),
            "market_region": latest.get("market_region", ""),
            "event_name": latest.get("event_name", ""),
            "market_name": latest.get("market_name", ""),
            "runner_name": latest.get("runner_name", ""),
            "start_time_utc": latest.get("start_time_utc"),
            "minutes_to_start": safe_float(latest.get("minutes_to_start"), 999.0),
            "best_back": current_back,
            "best_lay": safe_float(latest.get("best_lay")),
            "spread_ticks": spread_now,
            "back_size": back_size,
            "lay_size": lay_size,
            "pressure_ratio": pressure,
            "total_matched": safe_float(latest.get("total_matched")),
            "liquidity_growth": round(liquidity_growth, 3),
            "one_scan_momentum_ticks": round(one_scan_momentum, 3),
            "memory_momentum_ticks": round(memory_momentum, 3),
            "momentum_velocity_ticks_per_min": round(velocity, 3),
            "spread_compression_ticks": round(spread_compression, 3),
            "memory_points": int(len(g)),
            "watch_score": 0.0,
            "watch_tier": "UNKNOWN_FROM_SNAPSHOTS",
            "sweet_zone": False,
            "positive_reasons": "derived from price_snapshots fallback",
        })
    return pd.DataFrame(rows)


def combine_runner_inputs(snapshot_df: pd.DataFrame, memory_df: pd.DataFrame) -> pd.DataFrame:
    if not memory_df.empty:
        base = memory_df.copy()
    else:
        base = latest_snapshot_features(snapshot_df)
    if base.empty:
        return base
    # Ensure expected columns exist for stable scoring/export.
    expected_defaults: Dict[str, Any] = {
        "market_id": "", "selection_id": 0, "event_name": "", "market_name": "", "runner_name": "",
        "market_region": "", "minutes_to_start": 999.0, "best_back": 0.0, "best_lay": 0.0,
        "spread_ticks": 99.0, "back_size": 0.0, "lay_size": 0.0, "pressure_ratio": 0.0,
        "total_matched": 0.0, "liquidity_growth": 0.0, "one_scan_momentum_ticks": 0.0,
        "memory_momentum_ticks": 0.0, "momentum_velocity_ticks_per_min": 0.0,
        "spread_compression_ticks": 0.0, "memory_points": 0, "watch_score": 0.0,
        "watch_tier": "UNKNOWN", "sweet_zone": False, "positive_reasons": "",
    }
    for col, default in expected_defaults.items():
        if col not in base.columns:
            base[col] = default
    return base


def attach_acquisition_plan(runners: pd.DataFrame, plan: pd.DataFrame) -> pd.DataFrame:
    if runners.empty:
        return runners
    out = runners.copy()
    if plan.empty or "market_id" not in plan.columns:
        out["v19_acquisition_tier"] = "UNKNOWN"
        out["v19_recommended_interval_seconds"] = pd.NA
        out["v19_research_value_score"] = pd.NA
        out["v19_api_budget_level"] = "UNKNOWN"
        return out

    keep_cols = [c for c in [
        "market_id", "tier", "recommended_interval_seconds", "research_value_score",
        "api_budget_level", "snapshot_usefulness", "recommended_data_depth",
    ] if c in plan.columns]
    market_plan = plan[keep_cols].drop_duplicates(subset=["market_id"], keep="first")
    merged = out.merge(market_plan, on="market_id", how="left", suffixes=("", "_v19_plan"))
    rename = {
        "tier": "v19_acquisition_tier",
        "recommended_interval_seconds": "v19_recommended_interval_seconds",
        "research_value_score": "v19_research_value_score",
        "api_budget_level": "v19_api_budget_level",
        "snapshot_usefulness": "v19_snapshot_usefulness",
        "recommended_data_depth": "v19_recommended_data_depth",
    }
    merged = merged.rename(columns={k: v for k, v in rename.items() if k in merged.columns})
    for col, default in {
        "v19_acquisition_tier": "UNKNOWN",
        "v19_recommended_interval_seconds": pd.NA,
        "v19_research_value_score": pd.NA,
        "v19_api_budget_level": "UNKNOWN",
        "v19_snapshot_usefulness": "UNKNOWN",
        "v19_recommended_data_depth": "UNKNOWN",
    }.items():
        if col not in merged.columns:
            merged[col] = default
    return merged


def score_replay_priority(row: pd.Series, cfg: ReplayPriorityConfig) -> Tuple[float, str, int, str, str]:
    score = 0.0
    reasons: List[str] = []

    watch_score = safe_float(row.get("watch_score"))
    score += min(30.0, watch_score * 0.30)
    if watch_score >= 70:
        reasons.append("v16.3 candidate-ready watch score")
    elif watch_score >= 45:
        reasons.append("v16.3 hotlist-grade watch score")

    momentum = safe_float(row.get("memory_momentum_ticks"))
    one_scan = safe_float(row.get("one_scan_momentum_ticks"))
    velocity = safe_float(row.get("momentum_velocity_ticks_per_min"))
    if momentum > 0:
        score += min(14.0, momentum * 4.0)
        reasons.append("persistent positive momentum")
    if one_scan > 0:
        score += min(10.0, one_scan * 5.0)
        reasons.append("fresh shortening pressure")
    if velocity > 0:
        score += min(10.0, velocity * 8.0)
        reasons.append("positive momentum velocity")

    spread = safe_float(row.get("spread_ticks"), 99.0)
    spread_comp = safe_float(row.get("spread_compression_ticks"))
    if spread <= 1:
        score += 12.0
        reasons.append("one-tick spread")
    elif spread <= 2:
        score += 9.0
        reasons.append("tight spread")
    elif spread <= 4:
        score += 4.0
        reasons.append("watchable spread")
    if spread_comp > 0:
        score += min(8.0, spread_comp * 4.0)
        reasons.append("spread compressing")

    total_matched = safe_float(row.get("total_matched"))
    liquidity_growth = safe_float(row.get("liquidity_growth"))
    if total_matched >= 10000:
        score += 10.0
        reasons.append("strong liquidity")
    elif total_matched >= 5000:
        score += 7.0
        reasons.append("decent liquidity")
    elif total_matched >= 1000:
        score += 4.0
        reasons.append("some liquidity")
    if liquidity_growth > 0:
        score += min(8.0, liquidity_growth / 1000.0)
        reasons.append("liquidity growing")

    pressure = safe_float(row.get("pressure_ratio"))
    if pressure >= 2.0:
        score += 5.0
        reasons.append("strong back/lay pressure imbalance")
    elif pressure >= 1.4:
        score += 3.0
        reasons.append("back/lay pressure imbalance")

    minutes = safe_float(row.get("minutes_to_start"), 999.0)
    in_execution_window = cfg.execution_window_min_minutes <= minutes <= cfg.execution_window_max_minutes
    if in_execution_window:
        score += 12.0
        reasons.append("inside execution-window timing")
    elif 12 < minutes <= 30:
        score += 6.0
        reasons.append("approaching execution window")
    elif 30 < minutes <= 90:
        score += 3.0
        reasons.append("medium-term monitoring window")
    elif minutes > cfg.stale_market_minutes:
        score -= 15.0
        reasons.append("too early/stale for dense replay")

    acquisition_tier = str(row.get("v19_acquisition_tier") or "UNKNOWN")
    research_value = safe_float(row.get("v19_research_value_score"))
    if acquisition_tier == "HOT_REPLAY_CAPTURE":
        score += 12.0
        reasons.append("v19 acquisition already marked hot replay")
    elif acquisition_tier == "ACTIVE_TRACKING":
        score += 7.0
        reasons.append("v19 acquisition active tracking")
    elif acquisition_tier == "LOW_VALUE_DISCOVERY":
        score -= 5.0
        reasons.append("v19 acquisition low-value discovery")
    if research_value > 0:
        score += min(8.0, research_value / 12.5)

    watch_tier = str(row.get("watch_tier") or "")
    if watch_tier == "CANDIDATE_READY":
        score += 8.0
        reasons.append("candidate-ready tier")
    elif watch_tier == "HOTLIST":
        score += 5.0
        reasons.append("hotlist tier")
    elif watch_tier == "WATCH":
        score += 2.0

    score = round(max(0.0, min(100.0, score)), 1)

    if score >= cfg.execution_window_threshold and in_execution_window:
        tier = "EXECUTION_WINDOW"
        interval = cfg.execution_window_interval_seconds
        depth = "replay_grade_ladder_plus_state"
    elif score >= cfg.hot_replay_threshold:
        tier = "HOT_REPLAY"
        interval = cfg.hot_replay_interval_seconds
        depth = "dense_ladder_and_queue_proxy"
    elif score >= cfg.watchlist_threshold:
        tier = "WATCHLIST"
        interval = cfg.watchlist_interval_seconds
        depth = "enhanced_best_prices"
    else:
        tier = "DISCOVERY"
        interval = cfg.discovery_interval_seconds
        depth = "sparse_catalogue_or_best_prices"

    interval = max(cfg.min_recommended_interval_seconds, int(interval))
    reason_text = "; ".join(reasons[:12]) if reasons else "low replay priority"
    return score, tier, interval, depth, reason_text


def build_replay_priority_scores(root: Path = ROOT, db_path: Path = DB_DEFAULT) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    cfg = replay_priority_config(root)
    snapshot_df = read_recent_price_snapshots(db_path, cfg.recent_scan_limit)
    memory_df = load_hotlist_memory(root)
    plan_df = load_acquisition_plan(root)
    runners = combine_runner_inputs(snapshot_df, memory_df)
    runners = attach_acquisition_plan(runners, plan_df)

    generated = utc_now()
    if runners.empty:
        priority = pd.DataFrame()
        market_summary = pd.DataFrame()
    else:
        scored = []
        for _, row in runners.iterrows():
            score, tier, interval, depth, reason = score_replay_priority(row, cfg)
            rec = row.to_dict()
            rec.update({
                "generated_utc": generated,
                "replay_priority_score": score,
                "replay_priority_tier": tier,
                "replay_recommended_interval_seconds": interval,
                "replay_recommended_data_depth": depth,
                "replay_priority_reason": reason,
                "research_only": True,
            })
            scored.append(rec)
        priority = pd.DataFrame(scored)
        priority = priority.sort_values(["replay_priority_score", "total_matched"], ascending=[False, False])

        # Enforce reporting caps for the most expensive future tiers without deleting discovery rows.
        # The cap is advisory telemetry only; Phase 2 will use it to route per-market cadence.
        priority["tier_budget_status"] = "WITHIN_PHASE1_REPORT"
        hot_mask = priority["replay_priority_tier"].eq("HOT_REPLAY")
        exec_mask = priority["replay_priority_tier"].eq("EXECUTION_WINDOW")
        if exec_mask.sum() > cfg.execution_window_max_markets:
            demote_idx = priority[exec_mask].index[cfg.execution_window_max_markets:]
            priority.loc[demote_idx, "tier_budget_status"] = "ABOVE_EXECUTION_WINDOW_REPORT_CAP"
        if hot_mask.sum() > cfg.hot_replay_max_markets:
            demote_idx = priority[hot_mask].index[cfg.hot_replay_max_markets:]
            priority.loc[demote_idx, "tier_budget_status"] = "ABOVE_HOT_REPLAY_REPORT_CAP"

        market_summary = (
            priority.groupby(["market_id", "event_name", "market_name", "market_region"], dropna=False)
            .agg(
                replay_priority_score=("replay_priority_score", "max"),
                runners_scored=("selection_id", "count"),
                best_runner=("runner_name", "first"),
                best_tier=("replay_priority_tier", "first"),
                min_recommended_interval_seconds=("replay_recommended_interval_seconds", "min"),
                total_matched=("total_matched", "max"),
                minutes_to_start=("minutes_to_start", "min"),
                v19_acquisition_tier=("v19_acquisition_tier", "first"),
                v19_research_value_score=("v19_research_value_score", "max"),
            )
            .reset_index()
            .sort_values(["replay_priority_score", "total_matched"], ascending=[False, False])
        )

    counts: Dict[str, int] = {}
    if not priority.empty and "replay_priority_tier" in priority.columns:
        counts = {str(k): int(v) for k, v in priority["replay_priority_tier"].value_counts().to_dict().items()}

    report = {
        "tool": TOOL,
        "generated_utc": generated,
        "mode": MODE,
        "phase": "PHASE_1_REPLAY_PRIORITY_SCORING_ONLY",
        "inputs": {
            "db_path": str(db_path),
            "price_snapshot_rows": int(len(snapshot_df)),
            "hotlist_memory_rows": int(len(memory_df)),
            "acquisition_plan_rows": int(len(plan_df)),
            "runner_rows_scored": int(len(priority)),
            "market_rows_scored": int(len(market_summary)),
        },
        "tier_counts": counts,
        "top_markets": market_summary.head(12).to_dict(orient="records") if not market_summary.empty else [],
        "recommended_next_step": "Use Phase 2 market router to consume these scores for per-market cadence allocation.",
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_database": False,
            "modifies_scanner_behaviour": False,
            "research_only": True,
        },
        "outputs": {
            "priority_csv": str(OUT_PRIORITY_CSV),
            "market_summary_csv": str(OUT_MARKET_CSV),
            "report_json": str(OUT_REPORT_JSON),
        },
    }
    return priority, market_summary, report


def append_generation_event(report: Dict[str, Any]) -> None:
    row = pd.DataFrame([{
        "generated_utc": report.get("generated_utc"),
        "runner_rows_scored": report.get("inputs", {}).get("runner_rows_scored"),
        "market_rows_scored": report.get("inputs", {}).get("market_rows_scored"),
        "tier_counts_json": json.dumps(report.get("tier_counts", {}), sort_keys=True),
        "mode": report.get("mode"),
    }])
    try:
        if OUT_EVENTS_CSV.exists():
            old = pd.read_csv(OUT_EVENTS_CSV)
            row = pd.concat([old, row], ignore_index=True).tail(5000)
        row.to_csv(OUT_EVENTS_CSV, index=False)
    except Exception as exc:
        log(f"GENERATION_EVENT_WRITE_FAILED error={exc}")


def run(root: Path | str = ROOT, db_path: Path | str | None = None) -> Dict[str, Any]:
    root_path = Path(root)
    selected_db = Path(db_path) if db_path is not None else root_path / "betfair_trading_lab.db"
    global ROOT, EXPORTS, ACQ_EXPORTS, LOGS, CONFIG_PATH, OUT_DIR
    global OUT_PRIORITY_CSV, OUT_MARKET_CSV, OUT_REPORT_JSON, OUT_EVENTS_CSV, LOG_PATH

    # Rebind output paths when called from a test directory.
    ROOT = root_path
    EXPORTS = ROOT / "Exports"
    ACQ_EXPORTS = EXPORTS / "Acquisition_v19"
    LOGS = ROOT / "Logs"
    CONFIG_PATH = ROOT / "strategy_config.json"
    OUT_DIR = EXPORTS / "ReplayPriority_v19_1"
    OUT_PRIORITY_CSV = OUT_DIR / "replay_priority_scores_v19_1.csv"
    OUT_MARKET_CSV = OUT_DIR / "replay_priority_market_summary_v19_1.csv"
    OUT_REPORT_JSON = OUT_DIR / "replay_priority_report_v19_1.json"
    OUT_EVENTS_CSV = OUT_DIR / "replay_priority_generation_events_v19_1.csv"
    LOG_PATH = LOGS / "replay_priority_engine_v19_1.log"
    for folder in (OUT_DIR, LOGS):
        folder.mkdir(parents=True, exist_ok=True)

    priority, market_summary, report = build_replay_priority_scores(root_path, selected_db)
    try:
        priority.to_csv(OUT_PRIORITY_CSV, index=False)
        market_summary.to_csv(OUT_MARKET_CSV, index=False)
        OUT_REPORT_JSON.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
        append_generation_event(report)
    except Exception as exc:
        log(f"OUTPUT_WRITE_FAILED error={exc}")
        raise
    return report


def main() -> None:
    report = run(Path.cwd())
    print(json.dumps(report, indent=2, default=str))


if __name__ == "__main__":
    main()
