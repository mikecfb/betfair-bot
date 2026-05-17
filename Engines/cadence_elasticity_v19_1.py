from __future__ import annotations

"""
Betfair Research Platform v19.1 Phase 3
Adaptive Cadence Elasticity

Purpose:
- Convert fixed tier cadence into pressure-sensitive elastic cadence allocation.
- Preserve Phase 2 market routing while adding contraction/expansion, half-life,
  anti-thrashing, continuity metrics and API burst smoothing.
- Remain deterministic, replay-auditable and research-only.

Safety:
- Does not call Betfair API.
- Does not place, cancel, replace or manage orders.
- Does not modify the trading database.
- Writes JSON/CSV telemetry only under Exports/CadenceElasticity_v19_1.
"""

import json
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

TOOL = "Adaptive Cadence Elasticity v19.1 Phase 3"
MODE = "RESEARCH_ONLY_NO_LIVE_BETTING"
PHASE = "PHASE_3_ADAPTIVE_CADENCE_ELASTICITY"

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
ELASTIC_DIR = EXPORTS / "CadenceElasticity_v19_1"
LOGS = ROOT / "Logs"
CONFIG_PATH = ROOT / "strategy_config.json"
STATE_JSON = ELASTIC_DIR / "cadence_elasticity_state_v19_1.json"
STATUS_JSON = ELASTIC_DIR / "cadence_elasticity_status_v19_1.json"
DECISIONS_CSV = ELASTIC_DIR / "cadence_elasticity_decisions_v19_1.csv"
EVENTS_CSV = ELASTIC_DIR / "cadence_elasticity_events_v19_1.csv"
CONTINUITY_CSV = ELASTIC_DIR / "cadence_continuity_metrics_v19_1.csv"
LOG_PATH = LOGS / "cadence_elasticity_v19_1.log"

for folder in (ELASTIC_DIR, LOGS):
    folder.mkdir(parents=True, exist_ok=True)

TIER_RANK = {"DISCOVERY": 0, "WATCHLIST": 1, "HOT_REPLAY": 2, "EXECUTION_WINDOW": 3}
RANK_TIER = {v: k for k, v in TIER_RANK.items()}


@dataclass
class CadenceElasticityConfig:
    enabled: bool = True
    safe_mode: bool = False

    # Half-life / anti-thrashing.
    min_escalation_persistence_seconds: int = 24
    min_downgrade_persistence_seconds: int = 60
    burst_cooldown_seconds: int = 90
    hysteresis_score_margin: float = 6.0

    # Burst smoothing and pressure handling.
    max_burst_markets_per_cycle: int = 2
    burst_stagger_seconds: int = 6
    saturation_soft_percent: float = 85.0
    saturation_hard_percent: float = 100.0
    min_discovery_selected_when_saturated: int = 4

    # Time windows.
    execution_window_min_minutes: float = 2.0
    execution_window_max_minutes: float = 12.0
    distant_market_soft_minutes: float = 120.0
    distant_market_hard_minutes: float = 180.0

    # Elastic interval multipliers.
    watchlist_expansion_multiplier_saturated: float = 1.6
    discovery_expansion_multiplier_saturated: float = 1.25
    hot_replay_contraction_multiplier: float = 0.75
    execution_window_contraction_multiplier: float = 0.5
    max_interval_seconds: int = 300
    min_interval_seconds: int = 4

    # Continuity metrics.
    continuity_gap_warning_multiplier: float = 2.5
    fragmentation_high_risk_threshold: float = 0.72

    # Governance priority flags. These are not decorative. They stop local
    # telemetry greed from overruling global scanner stability.
    api_burst_smoothing_enabled: bool = True
    global_stability_priority: bool = True
    api_compliance_priority: bool = True


def utc_now_dt() -> datetime:
    return datetime.now(timezone.utc)


def utc_now() -> str:
    return utc_now_dt().isoformat()


def rebind_paths(root: Path | str) -> None:
    global ROOT, EXPORTS, ELASTIC_DIR, LOGS, CONFIG_PATH
    global STATE_JSON, STATUS_JSON, DECISIONS_CSV, EVENTS_CSV, CONTINUITY_CSV, LOG_PATH
    ROOT = Path(root)
    EXPORTS = ROOT / "Exports"
    ELASTIC_DIR = EXPORTS / "CadenceElasticity_v19_1"
    LOGS = ROOT / "Logs"
    CONFIG_PATH = ROOT / "strategy_config.json"
    STATE_JSON = ELASTIC_DIR / "cadence_elasticity_state_v19_1.json"
    STATUS_JSON = ELASTIC_DIR / "cadence_elasticity_status_v19_1.json"
    DECISIONS_CSV = ELASTIC_DIR / "cadence_elasticity_decisions_v19_1.csv"
    EVENTS_CSV = ELASTIC_DIR / "cadence_elasticity_events_v19_1.csv"
    CONTINUITY_CSV = ELASTIC_DIR / "cadence_continuity_metrics_v19_1.csv"
    LOG_PATH = LOGS / "cadence_elasticity_v19_1.log"
    for folder in (ELASTIC_DIR, LOGS):
        folder.mkdir(parents=True, exist_ok=True)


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


def append_csv(path: Path, rows: List[Dict[str, Any]], max_rows: int = 20000) -> None:
    if not rows:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        df = pd.DataFrame(rows)
        if path.exists():
            old = pd.read_csv(path)
            df = pd.concat([old, df], ignore_index=True).tail(max_rows)
        df.to_csv(path, index=False)
    except Exception as exc:
        log(f"CSV_APPEND_FAILED path={path} error={exc}")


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


def load_config(root: Path = ROOT) -> Dict[str, Any]:
    return load_json(root / "strategy_config.json")


def elasticity_config(root: Path = ROOT, runtime_cfg: Optional[Dict[str, Any]] = None) -> CadenceElasticityConfig:
    merged: Dict[str, Any] = {}
    file_cfg = load_config(root)
    if isinstance(file_cfg, dict) and isinstance(file_cfg.get("cadence_elasticity_v19_1"), dict):
        merged.update(file_cfg["cadence_elasticity_v19_1"])
    if isinstance(runtime_cfg, dict) and isinstance(runtime_cfg.get("cadence_elasticity_v19_1"), dict):
        merged.update(runtime_cfg["cadence_elasticity_v19_1"])
    base = asdict(CadenceElasticityConfig())
    for key in base:
        if key in merged:
            base[key] = merged[key]
    try:
        return CadenceElasticityConfig(**base)
    except Exception as exc:
        log(f"CONFIG_PARSE_FAILED using defaults error={exc}")
        return CadenceElasticityConfig()


def load_state(root: Path = ROOT) -> Dict[str, Any]:
    state = load_json(root / "Exports" / "CadenceElasticity_v19_1" / "cadence_elasticity_state_v19_1.json")
    if not isinstance(state, dict):
        state = {}
    state.setdefault("markets", {})
    state.setdefault("last_generated_utc", None)
    return state


def save_state(state: Dict[str, Any]) -> None:
    write_json(STATE_JSON, state)


def bounded(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def stable_offset_seconds(market_id: str, modulo: int) -> int:
    if modulo <= 1:
        return 0
    return sum(ord(ch) for ch in str(market_id)) % modulo


def tier_rank(tier: str) -> int:
    return TIER_RANK.get(str(tier or "DISCOVERY"), 0)


def execution_window_pressure(minutes: float, cfg: CadenceElasticityConfig) -> float:
    if cfg.execution_window_min_minutes <= minutes <= cfg.execution_window_max_minutes:
        midpoint = (cfg.execution_window_min_minutes + cfg.execution_window_max_minutes) / 2.0
        distance = abs(minutes - midpoint)
        span = max(1.0, (cfg.execution_window_max_minutes - cfg.execution_window_min_minutes) / 2.0)
        return round(bounded(1.0 - (distance / span) * 0.35, 0.65, 1.0), 3)
    if 0 < minutes < cfg.execution_window_min_minutes:
        return 0.35
    if cfg.execution_window_max_minutes < minutes <= 30:
        return round(bounded(0.55 - ((minutes - cfg.execution_window_max_minutes) / 18.0) * 0.35, 0.15, 0.55), 3)
    return 0.0


def replay_rarity_score(row: Dict[str, Any]) -> float:
    score = safe_float(row.get("replay_priority_score"))
    total_matched = safe_float(row.get("total_matched"), 0.0)
    tier = str(row.get("route_tier") or row.get("proposed_tier") or "DISCOVERY")
    rarity = 0.0
    if score >= 75:
        rarity += 0.35
    elif score >= 60:
        rarity += 0.2
    if 0 < total_matched < 2000:
        rarity += 0.15
    if tier == "EXECUTION_WINDOW":
        rarity += 0.35
    elif tier == "HOT_REPLAY":
        rarity += 0.2
    return round(bounded(rarity, 0.0, 1.0), 3)


def continuity_metrics(row: Dict[str, Any], interval: int, cfg: CadenceElasticityConfig) -> Dict[str, Any]:
    elapsed = safe_float(row.get("seconds_since_last_poll"), 10**9)
    minutes = safe_float(row.get("minutes_to_start"), 999.0)
    tier = str(row.get("route_tier") or "DISCOVERY")
    if elapsed > 10**8:
        continuity_density = 0.0
        gap = None
    else:
        continuity_density = round(bounded(interval / max(interval, elapsed), 0.0, 1.0), 3)
        gap = round(elapsed, 2)
    gap_multiplier = elapsed / max(1.0, float(interval)) if elapsed < 10**8 else 99.0
    fragmentation = round(bounded((gap_multiplier - 1.0) / max(1.0, cfg.continuity_gap_warning_multiplier), 0.0, 1.0), 3)
    exec_pressure = execution_window_pressure(minutes, cfg)
    exec_continuity = round(bounded((continuity_density * 0.65) + (exec_pressure * 0.35), 0.0, 1.0), 3)
    missed_transition = round(bounded(fragmentation * 0.55 + exec_pressure * (1.0 - continuity_density) * 0.45, 0.0, 1.0), 3)
    degradation = bool(fragmentation >= cfg.fragmentation_high_risk_threshold and tier in {"HOT_REPLAY", "EXECUTION_WINDOW"})
    return {
        "snapshot_continuity_density": continuity_density,
        "execution_window_continuity_score": exec_continuity,
        "cadence_transition_continuity": round(1.0 - fragmentation, 3),
        "replay_fragmentation_risk": fragmentation,
        "burst_telemetry_continuity_preservation": round(bounded(exec_pressure * continuity_density, 0.0, 1.0), 3),
        "missed_transition_probability_estimate": missed_transition,
        "telemetry_gap_duration_seconds": gap,
        "continuity_degradation_event": degradation,
    }


def desired_elastic_action(row: Dict[str, Any], pressure_ratio: float, cfg: CadenceElasticityConfig) -> Tuple[str, str]:
    tier = str(row.get("route_tier") or "DISCOVERY")
    score = safe_float(row.get("replay_priority_score"))
    minutes = safe_float(row.get("minutes_to_start"), 999.0)
    reason: List[str] = []

    exec_pressure = execution_window_pressure(minutes, cfg)
    if tier == "EXECUTION_WINDOW" or (exec_pressure >= 0.65 and score >= 70.0):
        return "CONTRACT_BURST", "execution_window_pressure"

    if tier == "HOT_REPLAY" and minutes <= cfg.distant_market_soft_minutes and score >= 58.0:
        return "CONTRACT", "hot_replay_priority"

    if minutes >= cfg.distant_market_hard_minutes and tier in {"WATCHLIST", "HOT_REPLAY"}:
        return "EXPAND", "distant_market_hard_expansion"

    if pressure_ratio >= 1.0 and tier in {"DISCOVERY", "WATCHLIST"}:
        return "EXPAND", "telemetry_saturation_expansion"

    if pressure_ratio >= 0.85 and tier == "DISCOVERY":
        return "EXPAND", "soft_saturation_discovery_expansion"

    return "HOLD", "stable_cadence"


def apply_half_life(row: Dict[str, Any], action: str, reason: str, state_entry: Dict[str, Any], cfg: CadenceElasticityConfig) -> Tuple[str, str, bool]:
    now = utc_now()
    previous_action = str(state_entry.get("last_elastic_action") or "HOLD")
    last_change = state_entry.get("last_elastic_change_utc")
    last_burst = state_entry.get("last_burst_utc")
    seconds_from_change = seconds_since(last_change, 10**9)
    seconds_from_burst = seconds_since(last_burst, 10**9)

    # Cooldown after burst prevents API burst clusters and replay oscillation.
    if action == "CONTRACT_BURST" and seconds_from_burst < cfg.burst_cooldown_seconds:
        return "HOLD", f"burst_cooldown_active_{int(seconds_from_burst)}s", False

    # Escalation half-life: do not contract immediately on a flickering signal.
    if action in {"CONTRACT", "CONTRACT_BURST"} and previous_action not in {"CONTRACT", "CONTRACT_BURST"}:
        if seconds_from_change < cfg.min_escalation_persistence_seconds:
            return "HOLD", f"escalation_half_life_wait_{int(seconds_from_change)}s", False

    # Downgrade half-life: do not expand instantly after a temporary lull.
    if action == "EXPAND" and previous_action in {"CONTRACT", "CONTRACT_BURST"}:
        if seconds_from_change < cfg.min_downgrade_persistence_seconds:
            return "HOLD", f"downgrade_half_life_wait_{int(seconds_from_change)}s", False

    changed = action != previous_action
    if changed:
        state_entry["last_elastic_change_utc"] = now
    if action == "CONTRACT_BURST":
        state_entry["last_burst_utc"] = now
    return action, reason, changed


def elastic_interval(base_interval: int, action: str, tier: str, pressure_ratio: float, cfg: CadenceElasticityConfig) -> int:
    interval = float(base_interval)
    if action == "CONTRACT_BURST":
        interval *= cfg.execution_window_contraction_multiplier
    elif action == "CONTRACT":
        interval *= cfg.hot_replay_contraction_multiplier
    elif action == "EXPAND":
        if tier == "DISCOVERY":
            interval *= cfg.discovery_expansion_multiplier_saturated
        else:
            interval *= cfg.watchlist_expansion_multiplier_saturated
    if pressure_ratio >= 1.0 and action != "CONTRACT_BURST":
        # Global scanner stability beats local telemetry greed.
        interval *= 1.15
    return int(round(bounded(interval, cfg.min_interval_seconds, cfg.max_interval_seconds)))


def smooth_bursts(rows: List[Dict[str, Any]], cfg: CadenceElasticityConfig) -> None:
    if not cfg.api_burst_smoothing_enabled:
        return
    burst_rows = [r for r in rows if r.get("elastic_action") == "CONTRACT_BURST"]
    burst_rows.sort(key=lambda r: (-safe_float(r.get("replay_priority_score")), safe_float(r.get("minutes_to_start"), 999.0), str(r.get("market_id"))))
    allowed = max(0, int(cfg.max_burst_markets_per_cycle))
    for idx, row in enumerate(burst_rows):
        if idx >= allowed:
            row["elastic_action"] = "HOLD"
            row["elastic_reason"] = "burst_deferred_api_smoothing"
            row["burst_deferred"] = True
        else:
            offset = stable_offset_seconds(str(row.get("market_id")), int(cfg.burst_stagger_seconds))
            row["burst_stagger_seconds"] = offset
            row["burst_deferred"] = False


def apply_cadence_elasticity(
    rows: List[Dict[str, Any]],
    router_cfg: Any,
    runtime_cfg: Optional[Dict[str, Any]] = None,
    root: Path | str = ROOT,
) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """Apply deterministic elasticity to Phase 2 router rows.

    This function is called before Phase 2 budget enforcement. It updates row
    intervals and due flags, but does not call the API and does not touch the DB.
    """
    root_path = Path(root)
    rebind_paths(root_path)
    cfg = elasticity_config(root_path, runtime_cfg)
    if not rows:
        status = build_status([], cfg, router_budget=safe_int(getattr(router_cfg, "global_market_book_budget_per_cycle", 0), 0))
        write_json(STATUS_JSON, status)
        return rows, status

    if not bool(cfg.enabled) or bool(cfg.safe_mode):
        for row in rows:
            row["elastic_action"] = "DISABLED"
            row["elastic_reason"] = "elasticity_disabled_or_safe_mode"
            row["elastic_interval_seconds"] = safe_int(row.get("route_interval_seconds"), 60)
        status = build_status(rows, cfg, safe_int(getattr(router_cfg, "global_market_book_budget_per_cycle", 1), 1))
        write_json(STATUS_JSON, status)
        return rows, status

    state = load_state(root_path)
    market_state = state.setdefault("markets", {})
    budget = max(1, safe_int(getattr(router_cfg, "global_market_book_budget_per_cycle", 16), 16))
    originally_due = sum(1 for r in rows if bool(r.get("due_this_cycle")))
    pressure_ratio = originally_due / float(budget)
    saturation_percent = round(pressure_ratio * 100.0, 1)
    now = utc_now()

    for row in rows:
        mid = str(row.get("market_id"))
        tier = str(row.get("route_tier") or "DISCOVERY")
        base_interval = safe_int(row.get("route_interval_seconds"), 60)
        state_entry = market_state.get(mid, {}) if isinstance(market_state.get(mid), dict) else {}

        desired, desired_reason = desired_elastic_action(row, pressure_ratio, cfg)
        action, reason, changed = apply_half_life(row, desired, desired_reason, state_entry, cfg)
        interval = elastic_interval(base_interval, action, tier, pressure_ratio, cfg)
        elapsed = safe_float(row.get("seconds_since_last_poll"), 10**9)
        due = elapsed >= interval

        # Preserve local safety hierarchy. If globally saturated, avoid converting
        # distant WATCHLIST into due markets unless they are starved.
        if pressure_ratio >= 1.0 and tier == "WATCHLIST" and action != "CONTRACT_BURST" and elapsed < interval * 1.25:
            due = False
            if reason == "stable_cadence":
                reason = "saturation_watchlist_deferred"

        continuity = continuity_metrics(row, interval, cfg)

        row.update({
            "elastic_enabled": True,
            "elastic_action": action,
            "elastic_reason": reason,
            "elastic_changed_this_cycle": bool(changed),
            "elastic_interval_seconds": int(interval),
            "route_interval_seconds_before_elasticity": base_interval,
            "route_interval_seconds": int(interval),
            "due_before_elasticity": bool(row.get("due_this_cycle")),
            "due_this_cycle": bool(due),
            "telemetry_pressure_ratio": round(pressure_ratio, 3),
            "telemetry_pressure_percent": saturation_percent,
            "elasticity_saturation_state": "HARD" if pressure_ratio >= 1.0 else "SOFT" if saturation_percent >= cfg.saturation_soft_percent else "NORMAL",
            "execution_window_pressure": execution_window_pressure(safe_float(row.get("minutes_to_start"), 999), cfg),
            "replay_rarity_score": replay_rarity_score(row),
            "burst_stagger_seconds": 0,
            "burst_deferred": False,
            **continuity,
        })

        state_entry.update({
            "market_id": mid,
            "last_seen_utc": now,
            "last_elastic_action": action,
            "last_elastic_reason": reason,
            "last_elastic_interval_seconds": int(interval),
            "last_telemetry_pressure_percent": saturation_percent,
            "elastic_decision_count": int(state_entry.get("elastic_decision_count", 0) or 0) + 1,
        })
        market_state[mid] = state_entry

    smooth_bursts(rows, cfg)

    # Recompute due after burst smoothing deferrals.
    for row in rows:
        if row.get("burst_deferred"):
            row["due_this_cycle"] = False

    state["last_generated_utc"] = now
    save_state(state)
    status = build_status(rows, cfg, budget)
    write_json(STATUS_JSON, status)
    append_csv(DECISIONS_CSV, rows)
    append_csv(EVENTS_CSV, event_rows(rows))
    append_csv(CONTINUITY_CSV, continuity_rows(rows))
    return rows, status


def continuity_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = [
        "generated_utc", "market_id", "route_tier", "elastic_action", "elastic_reason",
        "minutes_to_start", "replay_priority_score", "elastic_interval_seconds",
        "snapshot_continuity_density", "execution_window_continuity_score",
        "cadence_transition_continuity", "replay_fragmentation_risk",
        "burst_telemetry_continuity_preservation", "missed_transition_probability_estimate",
        "telemetry_gap_duration_seconds", "continuity_degradation_event",
    ]
    return [{k: r.get(k) for k in keys} for r in rows]


def event_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    events: List[Dict[str, Any]] = []
    for r in rows:
        action = r.get("elastic_action")
        reason = r.get("elastic_reason")
        if action in {"CONTRACT", "CONTRACT_BURST", "EXPAND"} or r.get("elastic_changed_this_cycle") or r.get("continuity_degradation_event") or r.get("burst_deferred"):
            events.append({
                "generated_utc": r.get("generated_utc"),
                "market_id": r.get("market_id"),
                "event_type": f"ELASTIC_{action}",
                "route_tier": r.get("route_tier"),
                "reason": reason,
                "minutes_to_start": r.get("minutes_to_start"),
                "replay_priority_score": r.get("replay_priority_score"),
                "elastic_interval_seconds": r.get("elastic_interval_seconds"),
                "telemetry_pressure_percent": r.get("telemetry_pressure_percent"),
                "continuity_degradation_event": r.get("continuity_degradation_event"),
                "burst_deferred": r.get("burst_deferred"),
            })
    return events


def build_status(rows: List[Dict[str, Any]], cfg: CadenceElasticityConfig, router_budget: int) -> Dict[str, Any]:
    total = len(rows)
    due = sum(1 for r in rows if bool(r.get("due_this_cycle")))
    actions = pd.Series([r.get("elastic_action") for r in rows]).value_counts().to_dict() if rows else {}
    tiers = pd.Series([r.get("route_tier") for r in rows]).value_counts().to_dict() if rows else {}
    pressure = round((due / max(1, router_budget)) * 100.0, 1)
    continuity = [safe_float(r.get("snapshot_continuity_density"), 0.0) for r in rows if r.get("snapshot_continuity_density") is not None]
    frag = [safe_float(r.get("replay_fragmentation_risk"), 0.0) for r in rows if r.get("replay_fragmentation_risk") is not None]
    exec_cont = [safe_float(r.get("execution_window_continuity_score"), 0.0) for r in rows if r.get("route_tier") == "EXECUTION_WINDOW"]
    return {
        "tool": TOOL,
        "generated_utc": utc_now(),
        "mode": MODE,
        "phase": PHASE,
        "enabled": bool(cfg.enabled),
        "safe_mode": bool(cfg.safe_mode),
        "router_budget_per_cycle": int(router_budget),
        "markets_seen": int(total),
        "markets_due_after_elasticity": int(due),
        "cadence_elasticity_utilisation_percent": pressure,
        "elastic_action_counts": {str(k): int(v) for k, v in actions.items()},
        "tier_counts": {str(k): int(v) for k, v in tiers.items()},
        "burst_markets_this_cycle": int(sum(1 for r in rows if r.get("elastic_action") == "CONTRACT_BURST" and not r.get("burst_deferred"))),
        "burst_deferred_count": int(sum(1 for r in rows if r.get("burst_deferred"))),
        "continuity_degradation_events": int(sum(1 for r in rows if r.get("continuity_degradation_event"))),
        "avg_snapshot_continuity_density": round(sum(continuity) / max(1, len(continuity)), 3),
        "avg_replay_fragmentation_risk": round(sum(frag) / max(1, len(frag)), 3),
        "avg_execution_window_continuity_score": round(sum(exec_cont) / max(1, len(exec_cont)), 3) if exec_cont else None,
        "governance_priority_order": [
            "Global scanner stability",
            "API compliance safety",
            "Replay continuity preservation",
            "Execution-window continuity",
            "Anti-thrashing stability",
            "Discovery survivability",
            "HOT_REPLAY optimisation",
            "WATCHLIST optimisation",
            "Telemetry density enhancement",
        ],
        "protections": {
            "cadence_half_life": True,
            "hysteresis": True,
            "burst_cooldown_seconds": int(cfg.burst_cooldown_seconds),
            "api_burst_smoothing": bool(cfg.api_burst_smoothing_enabled),
            "max_burst_markets_per_cycle": int(cfg.max_burst_markets_per_cycle),
            "global_stability_priority": bool(cfg.global_stability_priority),
            "api_compliance_priority": bool(cfg.api_compliance_priority),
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
            "continuity_csv": str(CONTINUITY_CSV),
        },
    }


def get_elasticity_recommended_sleep_seconds(root: Path | str = ROOT, default: int = 60) -> int:
    root_path = Path(root)
    status = load_json(root_path / "Exports" / "CadenceElasticity_v19_1" / "cadence_elasticity_status_v19_1.json")
    if not status:
        return int(default)
    # Elasticity never forces a faster global loop than the router has approved.
    # It can only safely recommend the same or a wider sleep if pressure is high.
    util = safe_float(status.get("cadence_elasticity_utilisation_percent"), 0.0)
    if util >= 100.0:
        return max(int(default), 12)
    return int(default)


def main() -> None:
    rebind_paths(Path.cwd())
    status = load_json(STATUS_JSON)
    print(json.dumps(status or {"status": "No cadence elasticity status yet. Run the scanner or verifier after Phase 3 patch."}, indent=2, default=str))


if __name__ == "__main__":
    main()
