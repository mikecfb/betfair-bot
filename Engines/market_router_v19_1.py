from __future__ import annotations

"""
Betfair Research Platform v19.1 Phase 2
Market Routing & Per-Market Cadence Allocation with Phase 3 Cadence Elasticity

Purpose:
- Consume Phase 1 replay-priority market summaries.
- Decide which discovered markets are due to be polled on the current scanner cycle.
- Preserve the existing single global scanner loop while adding per-market eligibility.
- Enforce explicit cadence budget caps and anti-starvation rules.

Safety:
- Does not call Betfair API.
- Does not place, cancel, replace, or manage orders.
- Does not mutate paper trades or scanner database tables.
- Writes JSON/CSV telemetry only under Exports/MarketRouter_v19_1.
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

# v19.1 Phase 3 cadence elasticity support. Additive and safe: no API calls.
try:
    from Engines.cadence_elasticity_v19_1 import apply_cadence_elasticity, get_elasticity_recommended_sleep_seconds
except Exception:
    apply_cadence_elasticity = None
    get_elasticity_recommended_sleep_seconds = None

TOOL = "Market Router v19.1 Phase 2"
MODE = "RESEARCH_ONLY_NO_LIVE_BETTING"

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
ROUTER_DIR = EXPORTS / "MarketRouter_v19_1"
REPLAY_DIR = EXPORTS / "ReplayPriority_v19_1"
LOGS = ROOT / "Logs"
CONFIG_PATH = ROOT / "strategy_config.json"

STATE_JSON = ROUTER_DIR / "market_router_state_v19_1.json"
STATUS_JSON = ROUTER_DIR / "market_router_status_v19_1.json"
DECISIONS_CSV = ROUTER_DIR / "market_router_decisions_v19_1.csv"
EVENTS_CSV = ROUTER_DIR / "market_router_events_v19_1.csv"
LOG_PATH = LOGS / "market_router_v19_1.log"

REPLAY_MARKET_SUMMARY_CSV = REPLAY_DIR / "replay_priority_market_summary_v19_1.csv"
REPLAY_REPORT_JSON = REPLAY_DIR / "replay_priority_report_v19_1.json"

for folder in (ROUTER_DIR, LOGS):
    folder.mkdir(parents=True, exist_ok=True)


@dataclass
class MarketRouterConfig:
    enabled: bool = True
    safe_mode: bool = False

    # Explicit budget ceilings. These are deliberately conservative because the
    # router is meant to reduce waste, not create a shiny new API bonfire.
    global_market_book_budget_per_cycle: int = 16
    max_hot_replay_markets: int = 6
    max_execution_window_markets: int = 2
    min_discovery_markets_per_cycle: int = 8
    min_watchlist_markets_per_cycle: int = 3

    # Per-tier target cadence. The scanner loop cannot poll faster than its own
    # sleep interval, so these are eligibility intervals, not threads.
    discovery_interval_seconds: int = 180
    watchlist_interval_seconds: int = 45
    hot_replay_interval_seconds: int = 12
    execution_window_interval_seconds: int = 4

    # Execution-window definition is tightened from Phase 1 to stop distant races
    # consuming dense replay budget too early.
    execution_window_min_minutes: float = 2.0
    execution_window_max_minutes: float = 12.0
    hot_replay_soft_max_minutes: float = 120.0

    # Anti-starvation / decay.
    discovery_starvation_seconds: int = 360
    watchlist_starvation_seconds: int = 180
    hot_replay_decay_seconds: int = 600
    execution_window_decay_seconds: int = 120
    saturation_utilisation_threshold_percent: float = 90.0

    # If replay-priority data is stale/missing, fall back to safe discovery-only
    # routing rather than pretending stale intelligence is a revelation from Zeus.
    replay_summary_stale_minutes: float = 30.0
    fallback_poll_all_if_no_replay_priority: bool = True

    # Scanner loop recommendation. Phase 2 keeps one loop, but recommends shorter
    # sleep only when high-priority tiers are occupied.
    base_loop_sleep_seconds: int = 60
    minimum_loop_sleep_seconds: int = 4


def utc_now_dt() -> datetime:
    return datetime.now(timezone.utc)


def utc_now() -> str:
    return utc_now_dt().isoformat()


def log(message: str) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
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


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def load_config(root: Path = ROOT) -> Dict[str, Any]:
    return load_json(root / "strategy_config.json")


def router_config(root: Path = ROOT, runtime_cfg: Optional[Dict[str, Any]] = None) -> MarketRouterConfig:
    merged_source: Dict[str, Any] = {}
    file_cfg = load_config(root)
    if isinstance(file_cfg, dict):
        merged_source.update(file_cfg.get("market_router_v19_1", {}) if isinstance(file_cfg.get("market_router_v19_1"), dict) else {})
    if isinstance(runtime_cfg, dict):
        merged_source.update(runtime_cfg.get("market_router_v19_1", {}) if isinstance(runtime_cfg.get("market_router_v19_1"), dict) else {})

    base = asdict(MarketRouterConfig())
    for key in base:
        if key in merged_source:
            base[key] = merged_source[key]
    try:
        return MarketRouterConfig(**base)
    except Exception as exc:
        log(f"CONFIG_PARSE_FAILED using defaults error={exc}")
        return MarketRouterConfig()


def rebind_paths(root: Path | str) -> None:
    global ROOT, EXPORTS, ROUTER_DIR, REPLAY_DIR, LOGS, CONFIG_PATH
    global STATE_JSON, STATUS_JSON, DECISIONS_CSV, EVENTS_CSV, LOG_PATH
    global REPLAY_MARKET_SUMMARY_CSV, REPLAY_REPORT_JSON
    ROOT = Path(root)
    EXPORTS = ROOT / "Exports"
    ROUTER_DIR = EXPORTS / "MarketRouter_v19_1"
    REPLAY_DIR = EXPORTS / "ReplayPriority_v19_1"
    LOGS = ROOT / "Logs"
    CONFIG_PATH = ROOT / "strategy_config.json"
    STATE_JSON = ROUTER_DIR / "market_router_state_v19_1.json"
    STATUS_JSON = ROUTER_DIR / "market_router_status_v19_1.json"
    DECISIONS_CSV = ROUTER_DIR / "market_router_decisions_v19_1.csv"
    EVENTS_CSV = ROUTER_DIR / "market_router_events_v19_1.csv"
    LOG_PATH = LOGS / "market_router_v19_1.log"
    REPLAY_MARKET_SUMMARY_CSV = REPLAY_DIR / "replay_priority_market_summary_v19_1.csv"
    REPLAY_REPORT_JSON = REPLAY_DIR / "replay_priority_report_v19_1.json"
    for folder in (ROUTER_DIR, LOGS):
        folder.mkdir(parents=True, exist_ok=True)


def market_id_of(market: Any) -> str:
    return str(getattr(market, "market_id", "") or getattr(market, "marketId", "") or "")


def market_start_minutes(market: Any) -> float:
    try:
        start = getattr(market, "market_start_time", None)
        if start is None:
            return 999.0
        if getattr(start, "tzinfo", None) is None:
            start = start.replace(tzinfo=timezone.utc)
        return round((start - utc_now_dt()).total_seconds() / 60.0, 2)
    except Exception:
        return 999.0


def load_replay_market_summary(root: Path = ROOT) -> pd.DataFrame:
    path = root / "Exports" / "ReplayPriority_v19_1" / "replay_priority_market_summary_v19_1.csv"
    if not path.exists():
        return pd.DataFrame()
    try:
        df = pd.read_csv(path)
    except Exception as exc:
        log(f"REPLAY_MARKET_SUMMARY_READ_FAILED path={path} error={exc}")
        return pd.DataFrame()
    if df.empty:
        return df
    if "market_id" in df.columns:
        df["market_id"] = df["market_id"].astype(str)
    for col in ["replay_priority_score", "min_recommended_interval_seconds", "total_matched", "minutes_to_start", "v19_research_value_score"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_state(root: Path = ROOT) -> Dict[str, Any]:
    state_path = root / "Exports" / "MarketRouter_v19_1" / "market_router_state_v19_1.json"
    state = load_json(state_path)
    if not isinstance(state, dict):
        state = {}
    state.setdefault("markets", {})
    state.setdefault("last_generated_utc", None)
    return state


def save_state(state: Dict[str, Any]) -> None:
    write_json(STATE_JSON, state)


def seconds_since(iso_value: Optional[str], default: float = 10**9) -> float:
    if not iso_value:
        return default
    try:
        dt = datetime.fromisoformat(str(iso_value).replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return max(0.0, (utc_now_dt() - dt).total_seconds())
    except Exception:
        return default


def base_tier_from_replay(row: Optional[pd.Series]) -> str:
    if row is None:
        return "DISCOVERY"
    tier = str(row.get("best_tier") or "").upper()
    score = safe_float(row.get("replay_priority_score"))
    minutes = safe_float(row.get("minutes_to_start"), 999.0)
    if 2.0 <= minutes <= 12.0 and score >= 78.0:
        return "EXECUTION_WINDOW"
    if tier == "HOT_REPLAY" and minutes <= 120.0:
        return "HOT_REPLAY"
    if tier == "HOT_REPLAY" and minutes > 120.0:
        # Tightened from Phase 1: distant hot signals stay watchlist until closer.
        return "WATCHLIST"
    if tier in {"WATCHLIST", "WATCH"} or score >= 40.0:
        return "WATCHLIST"
    return "DISCOVERY"


def interval_for_tier(tier: str, cfg: MarketRouterConfig) -> int:
    if tier == "EXECUTION_WINDOW":
        return max(cfg.minimum_loop_sleep_seconds, int(cfg.execution_window_interval_seconds))
    if tier == "HOT_REPLAY":
        return max(cfg.minimum_loop_sleep_seconds, int(cfg.hot_replay_interval_seconds))
    if tier == "WATCHLIST":
        return max(cfg.minimum_loop_sleep_seconds, int(cfg.watchlist_interval_seconds))
    return max(cfg.minimum_loop_sleep_seconds, int(cfg.discovery_interval_seconds))


def data_depth_for_tier(tier: str) -> str:
    return {
        "EXECUTION_WINDOW": "execution_window_replay_grade",
        "HOT_REPLAY": "dense_replay_grade",
        "WATCHLIST": "enhanced_monitoring",
        "DISCOVERY": "sparse_discovery",
    }.get(tier, "sparse_discovery")


def enforce_budget(rows: List[Dict[str, Any]], cfg: MarketRouterConfig) -> List[Dict[str, Any]]:
    """Apply deterministic budget caps and mark demotions visibly."""
    if not rows:
        return rows

    priority_order = {"EXECUTION_WINDOW": 0, "HOT_REPLAY": 1, "WATCHLIST": 2, "DISCOVERY": 3}
    rows.sort(key=lambda r: (priority_order.get(r["proposed_tier"], 9), -safe_float(r.get("replay_priority_score")), safe_float(r.get("minutes_to_start"), 999)))

    exec_seen = 0
    hot_seen = 0
    for row in rows:
        tier = row["proposed_tier"]
        row["tier_before_budget"] = tier
        row["budget_action"] = "KEPT"
        if tier == "EXECUTION_WINDOW":
            exec_seen += 1
            if exec_seen > int(cfg.max_execution_window_markets):
                row["proposed_tier"] = "HOT_REPLAY"
                row["budget_action"] = "DEMOTED_EXECUTION_CAP"
        if row["proposed_tier"] == "HOT_REPLAY":
            hot_seen += 1
            if hot_seen > int(cfg.max_hot_replay_markets):
                row["proposed_tier"] = "WATCHLIST"
                row["budget_action"] = "DEMOTED_HOT_REPLAY_CAP"

    # Recompute intervals/depths after budget demotion.
    for row in rows:
        row["route_tier"] = row["proposed_tier"]
        row["route_interval_seconds"] = interval_for_tier(row["route_tier"], cfg)
        row["recommended_data_depth"] = data_depth_for_tier(row["route_tier"])
    return rows


def build_route_rows(markets: Iterable[Any], replay_summary: pd.DataFrame, state: Dict[str, Any], cfg: MarketRouterConfig) -> List[Dict[str, Any]]:
    summary_map: Dict[str, pd.Series] = {}
    if not replay_summary.empty and "market_id" in replay_summary.columns:
        for _, row in replay_summary.iterrows():
            summary_map[str(row.get("market_id"))] = row

    market_state = state.get("markets", {}) if isinstance(state.get("markets"), dict) else {}
    rows: List[Dict[str, Any]] = []
    now = utc_now()

    for idx, market in enumerate(markets):
        mid = market_id_of(market)
        if not mid:
            continue
        replay_row = summary_map.get(mid)
        tier = base_tier_from_replay(replay_row)
        minutes = market_start_minutes(market)
        score = safe_float(replay_row.get("replay_priority_score")) if replay_row is not None else 0.0

        # Tight execution-window override based on current catalogue start time. This
        # avoids stale Phase 1 minutes_to_start keeping a race hot long after time moved.
        if 2.0 <= minutes <= cfg.execution_window_max_minutes and score >= 70.0:
            tier = "EXECUTION_WINDOW"
        elif minutes > cfg.hot_replay_soft_max_minutes and tier == "HOT_REPLAY":
            tier = "WATCHLIST"

        last = market_state.get(mid, {}) if isinstance(market_state.get(mid), dict) else {}
        last_polled = last.get("last_polled_utc")
        elapsed = seconds_since(last_polled)
        interval = interval_for_tier(tier, cfg)
        due = elapsed >= interval
        reason = "interval_due" if due else "not_due_yet"

        # Anti-starvation protection. Discovery and watchlist still get oxygen,
        # because otherwise the router becomes a replay tunnel with blinkers.
        if tier == "DISCOVERY" and elapsed >= cfg.discovery_starvation_seconds:
            due = True
            reason = "discovery_anti_starvation"
        if tier == "WATCHLIST" and elapsed >= cfg.watchlist_starvation_seconds:
            due = True
            reason = "watchlist_anti_starvation"

        rows.append({
            "generated_utc": now,
            "market_id": mid,
            "event_name": str(replay_row.get("event_name", "")) if replay_row is not None else getattr(getattr(market, "event", None), "name", ""),
            "market_name": str(replay_row.get("market_name", "")) if replay_row is not None else getattr(market, "market_name", ""),
            "market_region": str(replay_row.get("market_region", "")) if replay_row is not None else "",
            "minutes_to_start": minutes,
            "replay_priority_score": score,
            "replay_best_tier": str(replay_row.get("best_tier", "")) if replay_row is not None else "NO_REPLAY_PRIORITY",
            "proposed_tier": tier,
            "route_tier": tier,
            "route_interval_seconds": interval,
            "recommended_data_depth": data_depth_for_tier(tier),
            "last_polled_utc": last_polled,
            "seconds_since_last_poll": round(elapsed, 2),
            "due_this_cycle": bool(due),
            "route_reason": reason,
            "catalogue_order": idx,
            "tier_before_budget": tier,
            "budget_action": "KEPT",
        })
    return enforce_budget(rows, cfg)


def select_due_markets(markets: List[Any], rows: List[Dict[str, Any]], cfg: MarketRouterConfig) -> Tuple[List[Any], List[Dict[str, Any]]]:
    by_id = {market_id_of(m): m for m in markets}
    selected_rows = [r for r in rows if r.get("due_this_cycle")]

    # Preserve minimum discovery coverage even during replay pressure.
    discovery_due = [r for r in rows if r.get("route_tier") == "DISCOVERY" and r not in selected_rows]
    selected_discovery = [r for r in selected_rows if r.get("route_tier") == "DISCOVERY"]
    need_discovery = max(0, int(cfg.min_discovery_markets_per_cycle) - len(selected_discovery))
    if need_discovery > 0:
        selected_rows.extend(discovery_due[:need_discovery])
        for r in discovery_due[:need_discovery]:
            r["due_this_cycle"] = True
            r["route_reason"] = "minimum_discovery_coverage"

    # Preserve watchlist anti-starvation coverage.
    watch_due = [r for r in rows if r.get("route_tier") == "WATCHLIST" and r not in selected_rows]
    selected_watch = [r for r in selected_rows if r.get("route_tier") == "WATCHLIST"]
    need_watch = max(0, int(cfg.min_watchlist_markets_per_cycle) - len(selected_watch))
    if need_watch > 0:
        watch_due.sort(key=lambda r: (-safe_float(r.get("replay_priority_score")), -safe_float(r.get("seconds_since_last_poll"))))
        selected_rows.extend(watch_due[:need_watch])
        for r in watch_due[:need_watch]:
            r["due_this_cycle"] = True
            r["route_reason"] = "minimum_watchlist_coverage"

    selected_rows.sort(key=lambda r: (
        {"EXECUTION_WINDOW": 0, "HOT_REPLAY": 1, "WATCHLIST": 2, "DISCOVERY": 3}.get(r.get("route_tier"), 9),
        -safe_float(r.get("replay_priority_score")),
        safe_float(r.get("minutes_to_start"), 999),
        safe_int(r.get("catalogue_order"), 9999),
    ))

    budget = max(1, int(cfg.global_market_book_budget_per_cycle))
    if len(selected_rows) > budget:
        for r in selected_rows[budget:]:
            r["due_this_cycle"] = False
            r["route_reason"] = "skipped_global_budget_cap"
        selected_rows = selected_rows[:budget]

    selected_markets = [by_id[r["market_id"]] for r in selected_rows if r.get("market_id") in by_id]
    return selected_markets, selected_rows


def append_csv(path: Path, rows: List[Dict[str, Any]], max_rows: int = 10000) -> None:
    if not rows:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    df = pd.DataFrame(rows)
    try:
        if path.exists():
            old = pd.read_csv(path)
            df = pd.concat([old, df], ignore_index=True).tail(max_rows)
        df.to_csv(path, index=False)
    except Exception as exc:
        log(f"CSV_APPEND_FAILED path={path} error={exc}")


def build_status(rows: List[Dict[str, Any]], selected_rows: List[Dict[str, Any]], cfg: MarketRouterConfig) -> Dict[str, Any]:
    total = len(rows)
    selected = len(selected_rows)
    utilisation = round((selected / max(1, int(cfg.global_market_book_budget_per_cycle))) * 100.0, 1)
    tier_counts = pd.Series([r.get("route_tier") for r in rows]).value_counts().to_dict() if rows else {}
    selected_tier_counts = pd.Series([r.get("route_tier") for r in selected_rows]).value_counts().to_dict() if selected_rows else {}
    skipped = max(0, total - selected)
    min_loop = cfg.base_loop_sleep_seconds
    if selected_rows:
        min_loop = min(interval_for_tier(str(r.get("route_tier")), cfg) for r in selected_rows)
    min_loop = max(cfg.minimum_loop_sleep_seconds, int(min_loop))

    saturation = utilisation >= float(cfg.saturation_utilisation_threshold_percent)
    return {
        "tool": TOOL,
        "generated_utc": utc_now(),
        "mode": MODE,
        "phase": "PHASE_2_MARKET_ROUTING_PER_MARKET_CADENCE",
        "enabled": bool(cfg.enabled),
        "safe_mode": bool(cfg.safe_mode),
        "global_market_book_budget_per_cycle": int(cfg.global_market_book_budget_per_cycle),
        "markets_seen": int(total),
        "markets_selected_for_poll": int(selected),
        "markets_skipped_this_cycle": int(skipped),
        "tier_counts": {str(k): int(v) for k, v in tier_counts.items()},
        "selected_tier_counts": {str(k): int(v) for k, v in selected_tier_counts.items()},
        "cadence_utilisation_percent": utilisation,
        "telemetry_saturation": bool(saturation),
        "recommended_loop_sleep_seconds": int(min_loop),
        "execution_window_occupancy": int(selected_tier_counts.get("EXECUTION_WINDOW", 0)),
        "hot_replay_occupancy": int(selected_tier_counts.get("HOT_REPLAY", 0)),
        "routing_protections": {
            "max_hot_replay_markets": int(cfg.max_hot_replay_markets),
            "max_execution_window_markets": int(cfg.max_execution_window_markets),
            "min_discovery_market_coverage": int(cfg.min_discovery_markets_per_cycle),
            "min_watchlist_market_coverage": int(cfg.min_watchlist_markets_per_cycle),
            "automatic_downgrade_during_saturation": True,
            "permanent_hot_replay_prevention": True,
            "execution_window_deadlock_prevention": True,
        },
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_database": False,
            "research_only": True,
        },
        "outputs": {
            "state_json": str(STATE_JSON),
            "status_json": str(STATUS_JSON),
            "decisions_csv": str(DECISIONS_CSV),
            "events_csv": str(EVENTS_CSV),
        },
    }


def update_state_after_selection(state: Dict[str, Any], selected_rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    now = utc_now()
    markets = state.setdefault("markets", {})
    for row in selected_rows:
        mid = str(row.get("market_id"))
        previous = markets.get(mid, {}) if isinstance(markets.get(mid), dict) else {}
        prev_tier = previous.get("last_route_tier")
        new_tier = row.get("route_tier")
        previous.update({
            "market_id": mid,
            "last_polled_utc": now,
            "last_route_tier": new_tier,
            "last_replay_priority_score": row.get("replay_priority_score"),
            "last_route_reason": row.get("route_reason"),
            "last_budget_action": row.get("budget_action"),
            "poll_count": int(previous.get("poll_count", 0) or 0) + 1,
        })
        if prev_tier and prev_tier != new_tier:
            previous["last_transition_utc"] = now
            previous["last_transition"] = f"{prev_tier}->{new_tier}"
        markets[mid] = previous
    state["last_generated_utc"] = now
    return state


def event_rows_from_decisions(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for row in rows:
        action = row.get("budget_action")
        reason = row.get("route_reason")
        tier_before = row.get("tier_before_budget")
        tier_after = row.get("route_tier")
        if action != "KEPT" or reason in {"minimum_discovery_coverage", "minimum_watchlist_coverage", "discovery_anti_starvation", "watchlist_anti_starvation"} or tier_before != tier_after:
            events.append({
                "generated_utc": row.get("generated_utc"),
                "market_id": row.get("market_id"),
                "event_type": action if action != "KEPT" else reason,
                "tier_before": tier_before,
                "tier_after": tier_after,
                "replay_priority_score": row.get("replay_priority_score"),
                "minutes_to_start": row.get("minutes_to_start"),
                "explain": f"{reason}; {action}",
            })
    return events


def route_markets_for_scan(markets: List[Any], runtime_cfg: Optional[Dict[str, Any]] = None, root: Path | str = ROOT) -> Tuple[List[Any], Dict[str, Any]]:
    """Return markets due for market-book polling plus router status.

    This is the scanner insertion point. It must remain deterministic and must
    never raise into the scanner loop unless something truly unrecoverable happens.
    """
    root_path = Path(root)
    rebind_paths(root_path)
    cfg = router_config(root_path, runtime_cfg)

    if not bool(cfg.enabled) or bool(cfg.safe_mode):
        selected = list(markets)
        status = build_status([], [], cfg)
        status.update({
            "enabled": bool(cfg.enabled),
            "safe_mode": bool(cfg.safe_mode),
            "markets_seen": len(selected),
            "markets_selected_for_poll": len(selected),
            "markets_skipped_this_cycle": 0,
            "recommended_loop_sleep_seconds": int(cfg.base_loop_sleep_seconds),
            "fallback_reason": "router_disabled_or_safe_mode_poll_all",
        })
        write_json(STATUS_JSON, status)
        return selected, status

    replay_summary = load_replay_market_summary(root_path)
    if replay_summary.empty and bool(cfg.fallback_poll_all_if_no_replay_priority):
        selected = list(markets)
        status = build_status([], [], cfg)
        status.update({
            "markets_seen": len(selected),
            "markets_selected_for_poll": len(selected),
            "markets_skipped_this_cycle": 0,
            "recommended_loop_sleep_seconds": int(cfg.base_loop_sleep_seconds),
            "fallback_reason": "missing_replay_priority_poll_all",
        })
        write_json(STATUS_JSON, status)
        return selected, status

    state = load_state(root_path)
    rows = build_route_rows(list(markets), replay_summary, state, cfg)

    # v19.1 Phase 3: adaptive cadence elasticity.
    # This adjusts per-market eligibility intervals and continuity telemetry before
    # final market selection. If it fails, Phase 2 routing continues unchanged.
    elasticity_status: Dict[str, Any] = {}
    if apply_cadence_elasticity is not None:
        try:
            rows, elasticity_status = apply_cadence_elasticity(rows, cfg, runtime_cfg, root_path)
        except Exception as exc:
            log(f"CADENCE_ELASTICITY_FAILED continuing_phase2_routing error={exc}")
            elasticity_status = {"error": str(exc), "fallback": "phase2_routing_without_elasticity"}

    selected_markets, selected_rows = select_due_markets(list(markets), rows, cfg)
    state = update_state_after_selection(state, selected_rows)
    save_state(state)

    # Mark selected rows visibly for export.
    selected_ids = {r.get("market_id") for r in selected_rows}
    for row in rows:
        row["selected_for_poll"] = row.get("market_id") in selected_ids
    status = build_status(rows, selected_rows, cfg)
    if elasticity_status:
        status["cadence_elasticity"] = {
            "enabled": bool(elasticity_status.get("enabled", False)),
            "phase": elasticity_status.get("phase"),
            "markets_due_after_elasticity": elasticity_status.get("markets_due_after_elasticity"),
            "elastic_action_counts": elasticity_status.get("elastic_action_counts", {}),
            "continuity_degradation_events": elasticity_status.get("continuity_degradation_events"),
            "avg_snapshot_continuity_density": elasticity_status.get("avg_snapshot_continuity_density"),
            "avg_replay_fragmentation_risk": elasticity_status.get("avg_replay_fragmentation_risk"),
            "burst_markets_this_cycle": elasticity_status.get("burst_markets_this_cycle"),
            "burst_deferred_count": elasticity_status.get("burst_deferred_count"),
            "status_json": str(root_path / "Exports" / "CadenceElasticity_v19_1" / "cadence_elasticity_status_v19_1.json"),
        }
    write_json(STATUS_JSON, status)
    append_csv(DECISIONS_CSV, rows)
    append_csv(EVENTS_CSV, event_rows_from_decisions(rows))
    return selected_markets, status


def get_router_recommended_sleep_seconds(root: Path | str = ROOT, default: int = 60) -> int:
    root_path = Path(root)
    status = load_json(root_path / "Exports" / "MarketRouter_v19_1" / "market_router_status_v19_1.json")
    if not status:
        return int(default)
    router_sleep = safe_int(status.get("recommended_loop_sleep_seconds"), int(default))
    if get_elasticity_recommended_sleep_seconds is not None:
        try:
            return int(get_elasticity_recommended_sleep_seconds(root_path, router_sleep))
        except Exception as exc:
            log(f"ELASTICITY_SLEEP_READ_FAILED error={exc}")
    return router_sleep


def main() -> None:
    # Standalone reporting helper. Real routing is called from betfair_edge_bot.py.
    rebind_paths(Path.cwd())
    status = load_json(STATUS_JSON)
    print(json.dumps(status or {"status": "No router status yet. Run scanner once after Phase 2 patch."}, indent=2, default=str))


if __name__ == "__main__":
    main()
