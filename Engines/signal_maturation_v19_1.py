from __future__ import annotations

"""
Betfair Research Platform v19.1 Phase 5
Signal Maturation Intelligence

Research-only layer that models how observed behavioural pressure matures, stalls,
or decays into execution-quality market structure. It does not call Betfair, open
paper trades, place orders, or weaken existing execution gates.
"""

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

ROOT = Path.cwd()
EXPORT_DIR_NAME = "SignalMaturation_v19_1"

STATES_FILE = "signal_maturation_states_v19_1.csv"
EVENTS_FILE = "signal_maturation_transition_events_v19_1.csv"
STATUS_FILE = "signal_maturation_status_v19_1.json"
MODEL_FILE = "signal_maturation_model_summary_v19_1.json"
FALSE_FILE = "false_maturation_diagnostics_v19_1.csv"
READINESS_FILE = "execution_readiness_forecast_v19_1.csv"
HISTORICAL_FILE = "historical_replay_maturation_comparison_v19_1.json"
STATE_MEMORY_FILE = "signal_maturation_state_v19_1.json"

MATURATION_STAGES = [
    "CHAOTIC_EMERGENCE",
    "EARLY_PERSISTENCE",
    "LIQUIDITY_FORMING",
    "SPREAD_COMPRESSING",
    "EXECUTION_ELIGIBLE",
    "EXECUTION_WINDOW",
    "POST_PEAK_DECAY",
    "FALSE_MATURATION",
    "STALLED_SIGNAL",
]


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


def safe_str(value: Any, default: str = "") -> str:
    try:
        if value is None or pd.isna(value):
            return default
        return str(value)
    except Exception:
        return default


def load_json(path: Path) -> Dict[str, Any]:
    try:
        if path.exists() and path.stat().st_size > 0:
            return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def read_csv_first(root: Path, candidates: Iterable[str]) -> pd.DataFrame:
    for rel in candidates:
        path = root / rel
        try:
            if path.exists() and path.stat().st_size > 2:
                return pd.read_csv(path)
        except Exception:
            continue
    return pd.DataFrame()


def append_tail_csv(path: Path, new_rows: pd.DataFrame, tail_rows: int = 50000) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if new_rows is None or new_rows.empty:
        if not path.exists():
            pd.DataFrame().to_csv(path, index=False)
        return
    out = new_rows.copy()
    if path.exists() and path.stat().st_size > 2:
        try:
            old = pd.read_csv(path)
            out = pd.concat([old, out], ignore_index=True)
        except Exception:
            pass
    out.tail(int(max(100, tail_rows))).to_csv(path, index=False)


def load_config(root: Path) -> Dict[str, Any]:
    return load_json(root / "strategy_config.json")


def get_config(root: Path) -> Dict[str, Any]:
    cfg = load_config(root)
    phase_cfg = cfg.get("signal_maturation_v19_1", {}) if isinstance(cfg, dict) else {}
    defaults: Dict[str, Any] = {
        "enabled": True,
        "state_export_tail_rows": 50000,
        "events_export_tail_rows": 50000,
        "max_rows_per_run": 2000,
        "research_only": True,
        "paper_trade_gate_unchanged": True,
        "execution_gate_unchanged": True,
        "min_execution_liquidity": 500.0,
        "min_forming_liquidity": 100.0,
        "min_strong_liquidity": 5000.0,
        "max_execution_spread_ticks": 6.0,
        "max_clean_spread_ticks": 3.0,
        "spread_extreme_ticks": 25.0,
        "liquidity_extreme_low": 75.0,
        "min_execution_minutes": 2.0,
        "max_execution_minutes": 30.0,
        "max_research_minutes": 900.0,
        "chaos_momentum_ticks": 45.0,
        "chaos_velocity_ticks_per_min": 3.0,
        "chaos_pressure_ratio": 20.0,
        "positive_momentum_min_ticks": 1.0,
        "persistence_min_memory_ticks": 3.0,
        "persistence_min_memory_points": 3,
        "false_maturation_chaos_threshold": 60.0,
        "execution_ready_score": 72.0,
        "spread_compressing_score": 58.0,
        "liquidity_forming_score": 45.0,
        "early_persistence_score": 32.0,
        "stalled_memory_points": 8,
        "stalled_score_max": 35.0,
        "confidence_decay_per_hour": 4.0,
        "successful_path_types": ["FAST_CLEAN_TARGET", "TARGET_FIRST", "CLEAN_TARGET"],
        "note": "Research-only maturation modelling. Does not call Betfair or change execution gates.",
    }
    if isinstance(phase_cfg, dict):
        defaults.update(phase_cfg)
    return defaults


@dataclass
class MaturationScores:
    liquidity_score: float
    spread_score: float
    persistence_score: float
    momentum_quality_score: float
    clean_pressure_score: float
    chaos_score: float
    temporal_score: float
    transition_stability_score: float
    execution_quality_memory_score: float
    maturation_score: float
    execution_readiness_score: float
    stage: str
    reason: str
    false_maturation_warning: str


def clamp(v: float, low: float = 0.0, high: float = 100.0) -> float:
    return round(max(low, min(high, float(v))), 3)


def score_liquidity(total: float, growth: float, back_size: float, lay_size: float, cfg: Dict[str, Any]) -> float:
    score = 0.0
    if total >= cfg["min_strong_liquidity"]:
        score += 55
    elif total >= cfg["min_execution_liquidity"]:
        score += 40
    elif total >= cfg["min_forming_liquidity"]:
        score += 22
    elif total >= cfg["liquidity_extreme_low"]:
        score += 12
    else:
        score += min(8, total / max(1.0, cfg["liquidity_extreme_low"]) * 8)
    score += min(18, max(0.0, growth) / 100.0)
    visible_depth = min(back_size, lay_size)
    if visible_depth >= 50:
        score += 18
    elif visible_depth >= 10:
        score += 10
    elif visible_depth > 0:
        score += 4
    return clamp(score)


def score_spread(spread: float, compression: float, cfg: Dict[str, Any]) -> float:
    if spread <= 1:
        base = 65
    elif spread <= cfg["max_clean_spread_ticks"]:
        base = 55
    elif spread <= cfg["max_execution_spread_ticks"]:
        base = 40
    elif spread <= 12:
        base = 24
    elif spread <= cfg["spread_extreme_ticks"]:
        base = 10
    else:
        base = 0
    base += min(25, max(0.0, compression) * 8)
    return clamp(base)


def score_persistence(memory_ticks: float, one_scan_ticks: float, memory_points: int, velocity: float, cfg: Dict[str, Any]) -> float:
    score = 0.0
    if memory_ticks >= cfg["persistence_min_memory_ticks"]:
        score += min(35, memory_ticks * 2.2)
    if one_scan_ticks > 0:
        score += min(18, one_scan_ticks * 2.0)
    if memory_points >= cfg["persistence_min_memory_points"]:
        score += min(18, memory_points * 2.0)
    if 0 < velocity <= 1.5:
        score += 20
    elif 1.5 < velocity <= cfg["chaos_velocity_ticks_per_min"]:
        score += 10
    elif velocity > cfg["chaos_velocity_ticks_per_min"]:
        score -= 8
    if memory_ticks < 0 or one_scan_ticks < -2:
        score -= 20
    return clamp(score)


def score_momentum_quality(memory_ticks: float, one_scan_ticks: float, velocity: float, cfg: Dict[str, Any]) -> float:
    magnitude = abs(memory_ticks) + abs(one_scan_ticks)
    score = 0.0
    if memory_ticks > 0:
        score += 30
    if one_scan_ticks >= 0:
        score += 15
    if 1 <= memory_ticks <= 20:
        score += 25
    elif 20 < memory_ticks <= cfg["chaos_momentum_ticks"]:
        score += 10
    elif memory_ticks > cfg["chaos_momentum_ticks"]:
        score -= 25
    if 0 < velocity <= 1.25:
        score += 20
    elif velocity > cfg["chaos_velocity_ticks_per_min"]:
        score -= 20
    if magnitude == 0:
        score -= 10
    return clamp(score)


def score_temporal(minutes: float, cfg: Dict[str, Any]) -> float:
    if cfg["min_execution_minutes"] <= minutes <= cfg["max_execution_minutes"]:
        return 100.0
    if 30 < minutes <= 90:
        return 72.0
    if 90 < minutes <= 180:
        return 48.0
    if 180 < minutes <= 360:
        return 22.0
    if minutes > 360:
        return 8.0
    if minutes < cfg["min_execution_minutes"]:
        return 15.0
    return 25.0


def score_chaos(row: Dict[str, Any], cfg: Dict[str, Any]) -> float:
    spread = safe_float(row.get("spread_ticks"), 999)
    total = safe_float(row.get("total_matched"))
    back = safe_float(row.get("best_back"))
    lay = safe_float(row.get("best_lay"))
    one = abs(safe_float(row.get("one_scan_momentum_ticks")))
    mem = abs(safe_float(row.get("memory_momentum_ticks")))
    velocity = abs(safe_float(row.get("momentum_velocity_ticks_per_min")))
    pressure = safe_float(row.get("pressure_ratio"))
    blockers = safe_str(row.get("hard_blockers"))
    score = 0.0
    if spread >= cfg["spread_extreme_ticks"]:
        score += 30
    elif spread > cfg["max_execution_spread_ticks"]:
        score += 12
    if total < cfg["liquidity_extreme_low"]:
        score += 28
    elif total < cfg["min_forming_liquidity"]:
        score += 10
    if back <= 1.05 or back > 60 or lay > 200:
        score += 20
    if one >= cfg["chaos_momentum_ticks"] or mem >= cfg["chaos_momentum_ticks"]:
        score += 18
    if velocity >= cfg["chaos_velocity_ticks_per_min"]:
        score += 12
    if pressure >= cfg["chaos_pressure_ratio"]:
        score += 10
    if "odds_extreme" in blockers:
        score += 8
    return clamp(score)


def classify_stage(row: Dict[str, Any], cfg: Dict[str, Any]) -> MaturationScores:
    spread = safe_float(row.get("spread_ticks"), 999)
    total = safe_float(row.get("total_matched"))
    growth = safe_float(row.get("liquidity_growth"))
    back_size = safe_float(row.get("back_size"))
    lay_size = safe_float(row.get("lay_size"))
    mem_ticks = safe_float(row.get("memory_momentum_ticks"))
    one_ticks = safe_float(row.get("one_scan_momentum_ticks"))
    velocity = safe_float(row.get("momentum_velocity_ticks_per_min"))
    compression = safe_float(row.get("spread_compression_ticks"))
    pressure = safe_float(row.get("pressure_ratio"))
    minutes = safe_float(row.get("minutes_to_start"), 999)
    memory_points = safe_int(row.get("memory_points"))
    progressive_score = safe_float(row.get("progressive_score"))
    router_tier = safe_str(row.get("router_tier"))
    hard_blockers = safe_str(row.get("hard_blockers"))

    liquidity = score_liquidity(total, growth, back_size, lay_size, cfg)
    spread_score = score_spread(spread, compression, cfg)
    persistence = score_persistence(mem_ticks, one_ticks, memory_points, velocity, cfg)
    momentum_quality = score_momentum_quality(mem_ticks, one_ticks, velocity, cfg)
    temporal = score_temporal(minutes, cfg)
    chaos = score_chaos(row, cfg)

    clean_pressure = clamp((liquidity * 0.28) + (spread_score * 0.28) + (persistence * 0.22) + (momentum_quality * 0.16) + (temporal * 0.06) - (chaos * 0.35))
    transition_stability = clamp((persistence * 0.35) + (spread_score * 0.25) + (liquidity * 0.25) + min(15, memory_points * 1.5) - max(0, chaos - 45) * 0.5)
    execution_memory = 0.0
    if router_tier in {"HOT_REPLAY", "EXECUTION_WINDOW"}:
        execution_memory += 18
    if spread <= cfg["max_execution_spread_ticks"]:
        execution_memory += 22
    if total >= cfg["min_execution_liquidity"]:
        execution_memory += 22
    if mem_ticks > 0 and one_ticks >= -1:
        execution_memory += 15
    if cfg["min_execution_minutes"] <= minutes <= cfg["max_execution_minutes"]:
        execution_memory += 18
    execution_memory = clamp(execution_memory - max(0, chaos - 50) * 0.6)

    maturation = clamp((clean_pressure * 0.34) + (transition_stability * 0.26) + (execution_memory * 0.20) + (progressive_score * 0.12) + (temporal * 0.08) - (chaos * 0.25))
    readiness = clamp((execution_memory * 0.40) + (clean_pressure * 0.30) + (temporal * 0.20) + (spread_score * 0.10) - (chaos * 0.30))

    has_positive_behaviour = (mem_ticks >= cfg["persistence_min_memory_ticks"] or one_ticks >= cfg["positive_momentum_min_ticks"] or velocity > 0 or compression > 0)
    execution_eligible = spread <= cfg["max_execution_spread_ticks"] and total >= cfg["min_execution_liquidity"] and hard_blockers.strip() in {"", "nan"}
    execution_window = execution_eligible and cfg["min_execution_minutes"] <= minutes <= cfg["max_execution_minutes"]
    false_warning = ""
    reason = ""

    if execution_window:
        stage = "EXECUTION_WINDOW"
        reason = "execution_quality_market_inside_time_window"
    elif execution_eligible and readiness >= cfg["execution_ready_score"]:
        stage = "EXECUTION_ELIGIBLE"
        reason = "mature_liquidity_and_spread_with_clean_pressure"
    elif chaos >= cfg["false_maturation_chaos_threshold"] and maturation < cfg["liquidity_forming_score"]:
        stage = "FALSE_MATURATION"
        reason = "dramatic_movement_but_chaotic_market_structure"
        false_warning = "chaos_overwhelms_maturation_signal"
    elif has_positive_behaviour and chaos >= 45 and (spread > cfg["spread_extreme_ticks"] or total < cfg["liquidity_extreme_low"]):
        stage = "CHAOTIC_EMERGENCE"
        reason = "behavioural_pressure_present_but_execution_structure_immature"
        false_warning = "retain_for_research_only_do_not_execute"
    elif spread_score >= cfg["spread_compressing_score"] and compression > 0 and liquidity >= 25:
        stage = "SPREAD_COMPRESSING"
        reason = "spread_quality_improving_with_some_liquidity_support"
    elif liquidity >= cfg["liquidity_forming_score"] and (growth > 0 or total >= cfg["min_execution_liquidity"]):
        stage = "LIQUIDITY_FORMING"
        reason = "liquidity_support_forming_before_full_execution_quality"
    elif persistence >= cfg["early_persistence_score"] and has_positive_behaviour:
        stage = "EARLY_PERSISTENCE"
        reason = "repeat_behavioural_pressure_without_mature_execution_structure"
    elif memory_points >= cfg["stalled_memory_points"] and maturation <= cfg["stalled_score_max"]:
        stage = "STALLED_SIGNAL"
        reason = "signal_has_memory_but_no_clean_maturation"
    elif mem_ticks < 0 or one_ticks < -3:
        stage = "POST_PEAK_DECAY"
        reason = "adverse_or_decaying_momentum_after_prior_observation"
    else:
        stage = "STALLED_SIGNAL"
        reason = "insufficient_maturation_evidence"

    return MaturationScores(
        liquidity_score=liquidity,
        spread_score=spread_score,
        persistence_score=persistence,
        momentum_quality_score=momentum_quality,
        clean_pressure_score=clean_pressure,
        chaos_score=chaos,
        temporal_score=temporal,
        transition_stability_score=transition_stability,
        execution_quality_memory_score=execution_memory,
        maturation_score=maturation,
        execution_readiness_score=readiness,
        stage=stage,
        reason=reason,
        false_maturation_warning=false_warning,
    )


def load_inputs(root: Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    survivability = read_csv_first(root, [
        "Exports/CandidateSurvivability_v19_1/candidate_survivability_states_v19_1.csv",
        "candidate_survivability_states_v19_1.csv",
    ])
    memory = read_csv_first(root, [
        "Exports/candidate_memory_v16_3.csv",
        "candidate_memory_v16_3.csv",
    ])
    router = read_csv_first(root, [
        "Exports/MarketRouter_v19_1/market_router_decisions_v19_1.csv",
        "market_router_decisions_v19_1.csv",
    ])
    elasticity = read_csv_first(root, [
        "Exports/CadenceElasticity_v19_1/cadence_elasticity_decisions_v19_1.csv",
        "cadence_elasticity_decisions_v19_1.csv",
    ])
    lifecycle = read_csv_first(root, [
        "Exports/trade_lifecycle_detail.csv",
        "trade_lifecycle_detail.csv",
    ])
    behaviour_link = read_csv_first(root, [
        "Exports/paper_trade_entry_behaviour_link.csv",
        "paper_trade_entry_behaviour_link.csv",
    ])
    return survivability, memory, router, elasticity, lifecycle, behaviour_link


def latest_rows(df: pd.DataFrame, max_rows: int) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    if "scan_time_utc" in out.columns:
        out["_scan_time_sort"] = pd.to_datetime(out["scan_time_utc"], utc=True, errors="coerce")
        out = out.sort_values("_scan_time_sort")
        out = out.drop(columns=["_scan_time_sort"])
    return out.tail(int(max(1, max_rows))).copy()


def build_state_rows(root: Path, cfg: Dict[str, Any]) -> pd.DataFrame:
    survivability, memory, router, elasticity, lifecycle, behaviour_link = load_inputs(root)
    base = survivability if not survivability.empty else memory
    if base.empty:
        return pd.DataFrame()
    base = latest_rows(base, int(cfg.get("max_rows_per_run", 2000)))
    generated = utc_now()
    rows: List[Dict[str, Any]] = []
    for _, raw in base.iterrows():
        record = raw.to_dict()
        scores = classify_stage(record, cfg)
        out = {
            "generated_utc": generated,
            "scan_time_utc": record.get("scan_time_utc"),
            "market_id": safe_str(record.get("market_id")),
            "selection_id": safe_int(record.get("selection_id")),
            "market_region": record.get("market_region", ""),
            "event_name": record.get("event_name", ""),
            "market_name": record.get("market_name", ""),
            "runner_name": record.get("runner_name", ""),
            "start_time_utc": record.get("start_time_utc", ""),
            "minutes_to_start": safe_float(record.get("minutes_to_start"), 999),
            "best_back": safe_float(record.get("best_back")),
            "best_lay": safe_float(record.get("best_lay")),
            "spread_ticks": safe_float(record.get("spread_ticks"), 999),
            "back_size": safe_float(record.get("back_size")),
            "lay_size": safe_float(record.get("lay_size")),
            "total_matched": safe_float(record.get("total_matched")),
            "liquidity_growth": safe_float(record.get("liquidity_growth")),
            "one_scan_momentum_ticks": safe_float(record.get("one_scan_momentum_ticks")),
            "memory_momentum_ticks": safe_float(record.get("memory_momentum_ticks")),
            "momentum_velocity_ticks_per_min": safe_float(record.get("momentum_velocity_ticks_per_min")),
            "spread_compression_ticks": safe_float(record.get("spread_compression_ticks")),
            "pressure_ratio": safe_float(record.get("pressure_ratio")),
            "memory_points": safe_int(record.get("memory_points")),
            "phase4_progressive_state": record.get("progressive_state", ""),
            "phase4_progressive_score": safe_float(record.get("progressive_score")),
            "hard_blockers": safe_str(record.get("hard_blockers")),
            "soft_warnings": safe_str(record.get("soft_warnings")),
            "positive_reasons": safe_str(record.get("positive_reasons")),
            "router_tier": record.get("router_tier", ""),
            "router_reason": record.get("router_reason", ""),
            "elastic_action": record.get("elastic_action", ""),
            "liquidity_maturation_score": scores.liquidity_score,
            "spread_maturation_score": scores.spread_score,
            "temporal_persistence_score": scores.persistence_score,
            "momentum_quality_score": scores.momentum_quality_score,
            "clean_pressure_score": scores.clean_pressure_score,
            "chaos_score": scores.chaos_score,
            "temporal_score": scores.temporal_score,
            "transition_stability_score": scores.transition_stability_score,
            "execution_quality_memory_score": scores.execution_quality_memory_score,
            "maturation_score": scores.maturation_score,
            "execution_readiness_score": scores.execution_readiness_score,
            "maturation_stage": scores.stage,
            "maturation_reason": scores.reason,
            "false_maturation_warning": scores.false_maturation_warning,
            "execution_gate_unchanged": True,
            "paper_trade_allowed_by_phase5": False,
            "research_only": True,
        }
        rows.append(out)
    return pd.DataFrame(rows)


def build_events(root: Path, states: pd.DataFrame, cfg: Dict[str, Any]) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    export_dir = root / "Exports" / EXPORT_DIR_NAME
    memory_path = export_dir / STATE_MEMORY_FILE
    memory = load_json(memory_path)
    previous = memory.get("markets", {}) if isinstance(memory.get("markets", {}), dict) else {}
    events: List[Dict[str, Any]] = []
    new_memory: Dict[str, Any] = {"markets": {}, "last_generated_utc": utc_now()}
    generated = utc_now()
    if not states.empty:
        for _, row in states.iterrows():
            key = f"{row.get('market_id')}::{row.get('selection_id')}"
            stage = safe_str(row.get("maturation_stage"))
            prev = previous.get(key, {}) if isinstance(previous.get(key, {}), dict) else {}
            prev_stage = safe_str(prev.get("last_maturation_stage"))
            transition = "INITIAL" if not prev_stage else ("UNCHANGED" if prev_stage == stage else f"{prev_stage}->{stage}")
            if transition != "UNCHANGED":
                events.append({
                    "generated_utc": generated,
                    "market_id": row.get("market_id"),
                    "selection_id": row.get("selection_id"),
                    "event_name": row.get("event_name"),
                    "market_name": row.get("market_name"),
                    "runner_name": row.get("runner_name"),
                    "previous_stage": prev_stage,
                    "new_stage": stage,
                    "transition": transition,
                    "maturation_score": row.get("maturation_score"),
                    "execution_readiness_score": row.get("execution_readiness_score"),
                    "chaos_score": row.get("chaos_score"),
                    "reason": row.get("maturation_reason"),
                    "research_only": True,
                })
            new_memory["markets"][key] = {
                "market_id": safe_str(row.get("market_id")),
                "selection_id": safe_int(row.get("selection_id")),
                "last_seen_utc": generated,
                "last_maturation_stage": stage,
                "last_maturation_score": safe_float(row.get("maturation_score")),
                "last_execution_readiness_score": safe_float(row.get("execution_readiness_score")),
                "last_chaos_score": safe_float(row.get("chaos_score")),
                "last_transition": transition,
                "decision_count": safe_int(prev.get("decision_count"), 0) + 1,
            }
    write_json(memory_path, new_memory)
    return pd.DataFrame(events), new_memory


def historical_summary(root: Path) -> Dict[str, Any]:
    _, _, _, _, lifecycle, behaviour_link = load_inputs(root)
    summary: Dict[str, Any] = {
        "generated_utc": utc_now(),
        "inputs_available": {
            "trade_lifecycle_detail": not lifecycle.empty,
            "paper_trade_entry_behaviour_link": not behaviour_link.empty,
        },
        "interpretation": "Successful historical trades are used as descriptive reference only. Phase 5 does not activate or loosen execution gates.",
    }
    if not lifecycle.empty:
        df = lifecycle.copy()
        for col in ["actual_net_profit", "entry_spread_ticks_seen", "entry_total_matched_seen", "max_adverse_ticks", "max_favourable_ticks", "duration_minutes"]:
            if col in df.columns:
                df[col] = pd.to_numeric(df[col], errors="coerce")
        if "actual_result" in df.columns:
            wins = df[df["actual_result"].astype(str).str.contains("TARGET|WIN", case=False, na=False)]
        else:
            wins = df[df.get("actual_net_profit", 0) > 0]
        summary["trade_lifecycle_rows"] = int(len(df))
        summary["winning_rows"] = int(len(wins))
        if len(wins) > 0:
            summary["winning_reference_profile"] = {
                "avg_entry_spread_ticks_seen": round(float(wins.get("entry_spread_ticks_seen", pd.Series(dtype=float)).mean()), 3) if "entry_spread_ticks_seen" in wins else None,
                "avg_entry_total_matched_seen": round(float(wins.get("entry_total_matched_seen", pd.Series(dtype=float)).mean()), 3) if "entry_total_matched_seen" in wins else None,
                "avg_max_adverse_ticks": round(float(wins.get("max_adverse_ticks", pd.Series(dtype=float)).mean()), 3) if "max_adverse_ticks" in wins else None,
                "path_type_counts": wins.get("path_type", pd.Series(dtype=str)).astype(str).value_counts().head(10).to_dict() if "path_type" in wins else {},
            }
    if not behaviour_link.empty:
        b = behaviour_link.copy()
        for col in ["composite_behaviour_score", "candidate_false_positive_risk_score", "entry_spread", "entry_momentum_ticks", "entry_total_matched"]:
            if col in b.columns:
                b[col] = pd.to_numeric(b[col], errors="coerce")
        summary["entry_behaviour_rows"] = int(len(b))
        summary["behaviour_type_counts"] = b.get("composite_behaviour_type", pd.Series(dtype=str)).astype(str).value_counts().head(10).to_dict() if "composite_behaviour_type" in b else {}
        clean = b[b.get("composite_behaviour_type", pd.Series(dtype=str)).astype(str).str.contains("CLEAN|ELITE", case=False, na=False)] if "composite_behaviour_type" in b else pd.DataFrame()
        if not clean.empty:
            summary["clean_execution_reference_profile"] = {
                "rows": int(len(clean)),
                "avg_entry_spread": round(float(clean.get("entry_spread", pd.Series(dtype=float)).mean()), 3) if "entry_spread" in clean else None,
                "avg_entry_total_matched": round(float(clean.get("entry_total_matched", pd.Series(dtype=float)).mean()), 3) if "entry_total_matched" in clean else None,
                "avg_behaviour_score": round(float(clean.get("composite_behaviour_score", pd.Series(dtype=float)).mean()), 3) if "composite_behaviour_score" in clean else None,
            }
    return summary


def model_summary(states: pd.DataFrame, events: pd.DataFrame, historical: Dict[str, Any]) -> Dict[str, Any]:
    if states.empty:
        return {"generated_utc": utc_now(), "rows_scored": 0, "interpretation": "No maturation inputs available."}
    stage_counts = states["maturation_stage"].astype(str).value_counts().to_dict()
    blocker_counts: Dict[str, int] = {}
    for raw in states.get("hard_blockers", pd.Series(dtype=str)).fillna("").astype(str):
        for part in [p.strip() for p in raw.split(";") if p.strip() and p.strip().lower() != "nan"]:
            blocker_counts[part] = blocker_counts.get(part, 0) + 1
    return {
        "generated_utc": utc_now(),
        "tool": "Signal Maturation Intelligence v19.1 Phase 5",
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "rows_scored": int(len(states)),
        "maturation_stage_counts": stage_counts,
        "transition_events_this_run": int(len(events)),
        "avg_maturation_score": round(float(pd.to_numeric(states["maturation_score"], errors="coerce").mean()), 3),
        "avg_execution_readiness_score": round(float(pd.to_numeric(states["execution_readiness_score"], errors="coerce").mean()), 3),
        "avg_chaos_score": round(float(pd.to_numeric(states["chaos_score"], errors="coerce").mean()), 3),
        "hard_blocker_counts": blocker_counts,
        "execution_readiness_candidates": int((pd.to_numeric(states["execution_readiness_score"], errors="coerce") >= 72).sum()),
        "false_maturation_warnings": int(states.get("false_maturation_warning", pd.Series(dtype=str)).fillna("").astype(str).ne("").sum()),
        "historical_reference": historical,
        "phase5_interpretation": "Models signal maturation without changing execution gates. Chaotic emergence is retained for research but remains non-executable.",
    }


def run_signal_maturation(root: Path | str = ROOT, scan_time_utc: Optional[str] = None) -> Dict[str, Any]:
    root = Path(root)
    cfg = get_config(root)
    export_dir = root / "Exports" / EXPORT_DIR_NAME
    export_dir.mkdir(parents=True, exist_ok=True)
    status_path = export_dir / STATUS_FILE
    states_path = export_dir / STATES_FILE
    events_path = export_dir / EVENTS_FILE
    model_path = export_dir / MODEL_FILE
    false_path = export_dir / FALSE_FILE
    readiness_path = export_dir / READINESS_FILE
    historical_path = export_dir / HISTORICAL_FILE

    status: Dict[str, Any] = {
        "tool": "Signal Maturation Intelligence v19.1 Phase 5",
        "generated_utc": utc_now(),
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "phase": "PHASE_5_SIGNAL_MATURATION_INTELLIGENCE",
        "enabled": bool(cfg.get("enabled", True)),
        "scan_time_utc": scan_time_utc,
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "opens_paper_trades": False,
            "loosens_execution_gates": False,
            "modifies_database_schema": False,
            "research_only": True,
        },
    }
    if not status["enabled"]:
        status.update({"rows_scored": 0, "maturation_stage_counts": {}, "message": "Phase 5 disabled in config."})
        write_json(status_path, status)
        return status

    try:
        states = build_state_rows(root, cfg)
        events, _memory = build_events(root, states, cfg)
        historical = historical_summary(root)
        model = model_summary(states, events, historical)

        append_tail_csv(states_path, states, int(cfg.get("state_export_tail_rows", 50000)))
        append_tail_csv(events_path, events, int(cfg.get("events_export_tail_rows", 50000)))
        false_diag = states[states.get("false_maturation_warning", pd.Series(dtype=str)).fillna("").astype(str).ne("")].copy() if not states.empty else pd.DataFrame()
        readiness = states[pd.to_numeric(states.get("execution_readiness_score", pd.Series(dtype=float)), errors="coerce") >= float(cfg.get("execution_ready_score", 72.0))].copy() if not states.empty else pd.DataFrame()
        if not false_diag.empty:
            false_diag.sort_values(["chaos_score", "maturation_score"], ascending=[False, False]).to_csv(false_path, index=False)
        else:
            pd.DataFrame().to_csv(false_path, index=False)
        if not readiness.empty:
            readiness.sort_values(["execution_readiness_score", "maturation_score"], ascending=False).to_csv(readiness_path, index=False)
        else:
            pd.DataFrame().to_csv(readiness_path, index=False)
        write_json(model_path, model)
        write_json(historical_path, historical)

        stage_counts = {} if states.empty else states["maturation_stage"].astype(str).value_counts().to_dict()
        status.update({
            "rows_scored": int(len(states)),
            "maturation_stage_counts": stage_counts,
            "transition_events_this_run": int(len(events)),
            "execution_readiness_candidates": int(len(readiness)),
            "false_maturation_warnings": int(len(false_diag)),
            "avg_maturation_score": model.get("avg_maturation_score"),
            "avg_execution_readiness_score": model.get("avg_execution_readiness_score"),
            "avg_chaos_score": model.get("avg_chaos_score"),
            "outputs": {
                "states_csv": str(states_path),
                "events_csv": str(events_path),
                "status_json": str(status_path),
                "model_summary_json": str(model_path),
                "false_maturation_diagnostics_csv": str(false_path),
                "execution_readiness_forecast_csv": str(readiness_path),
                "historical_replay_comparison_json": str(historical_path),
            },
            "implementation_note": "Phase 5 is research-only maturation modelling. Existing execution/paper-trade gates remain unchanged.",
        })
    except Exception as exc:
        status.update({"error": str(exc), "rows_scored": 0, "maturation_stage_counts": {}})
    write_json(status_path, status)
    return status


def main() -> None:
    status = run_signal_maturation(Path.cwd())
    print(json.dumps(status, indent=2, default=str))


if __name__ == "__main__":
    main()
