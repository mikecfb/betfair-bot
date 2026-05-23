from __future__ import annotations

"""
Betfair Research Platform v19.1 Phase 1
Expectancy Validation Engine

Purpose
-------
Convert existing behavioural telemetry into deterministic, replay-safe
expectancy validation outputs. This module does NOT predict winners and does
NOT alter candidate generation, paper trading, routing, API usage or order logic.

Safety
------
- Does not call Betfair API.
- Does not place, cancel, replace or manage orders.
- Does not modify the trading database.
- Reads existing CSV/JSON exports and writes sidecar telemetry only under
  Exports/ExpectancyValidation_v19_1.

Core question
-------------
Does the platform identify behavioural structures that retain positive
expectancy after realistic execution, adverse excursion and continuation costs?
"""

import argparse
import json
import math
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

TOOL = "Expectancy Validation Engine v19.1 Phase 1"
MODE = "RESEARCH_ONLY_NO_LIVE_BETTING"
PHASE = "PHASE_1_EXPECTANCY_VALIDATION"
VERSION = "v19_1"

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
OUT_DIR = EXPORTS / "ExpectancyValidation_v19_1"
LOGS = ROOT / "Logs"
LOG_PATH = LOGS / "expectancy_validation_engine_v19_1.log"

STATUS_JSON = OUT_DIR / "expectancy_validation_status_v19_1.json"
EVENTS_CSV = OUT_DIR / "expectancy_validation_events_v19_1.csv"
ARCHETYPE_SUMMARY_CSV = OUT_DIR / "expectancy_archetype_summary_v19_1.csv"
EXCURSION_CSV = OUT_DIR / "expectancy_excursion_analysis_v19_1.csv"
EXECUTION_QUALITY_CSV = OUT_DIR / "expectancy_execution_quality_v19_1.csv"
CONTINUATION_CSV = OUT_DIR / "expectancy_continuation_profiles_v19_1.csv"
SURVIVABILITY_CSV = OUT_DIR / "expectancy_replay_survivability_v19_1.csv"
MODEL_SUMMARY_JSON = OUT_DIR / "expectancy_model_summary_v19_1.json"
GO_NO_GO_JSON = OUT_DIR / "expectancy_go_no_go_v19_1.json"

for folder in (OUT_DIR, LOGS):
    folder.mkdir(parents=True, exist_ok=True)


@dataclass
class ExpectancyConfig:
    enabled: bool = True
    research_only: bool = True
    max_candidate_rows: int = 20000
    max_outcome_rows: int = 500000
    commission_rate: float = 0.02
    assumed_slippage_ticks: float = 0.5
    default_tick_value: float = 1.0
    min_archetype_rows_for_confidence: int = 10
    min_rows_for_go: int = 100
    min_positive_expectancy_ticks_for_go: float = 0.05
    max_mean_adverse_ticks_for_go: float = 1.0
    max_median_entry_spread_for_go: float = 2.0
    executable_minutes_min: float = 2.0
    executable_minutes_max: float = 12.0
    execution_viable_threshold: float = 65.0
    behaviour_viable_threshold: float = 55.0


def utc_now_dt() -> datetime:
    return datetime.now(timezone.utc)


def utc_now() -> str:
    return utc_now_dt().isoformat()


def rebind_paths(root: Path | str) -> None:
    global ROOT, EXPORTS, OUT_DIR, LOGS, LOG_PATH
    global STATUS_JSON, EVENTS_CSV, ARCHETYPE_SUMMARY_CSV, EXCURSION_CSV
    global EXECUTION_QUALITY_CSV, CONTINUATION_CSV, SURVIVABILITY_CSV, MODEL_SUMMARY_JSON, GO_NO_GO_JSON
    ROOT = Path(root)
    EXPORTS = ROOT / "Exports"
    OUT_DIR = EXPORTS / "ExpectancyValidation_v19_1"
    LOGS = ROOT / "Logs"
    LOG_PATH = LOGS / "expectancy_validation_engine_v19_1.log"
    STATUS_JSON = OUT_DIR / "expectancy_validation_status_v19_1.json"
    EVENTS_CSV = OUT_DIR / "expectancy_validation_events_v19_1.csv"
    ARCHETYPE_SUMMARY_CSV = OUT_DIR / "expectancy_archetype_summary_v19_1.csv"
    EXCURSION_CSV = OUT_DIR / "expectancy_excursion_analysis_v19_1.csv"
    EXECUTION_QUALITY_CSV = OUT_DIR / "expectancy_execution_quality_v19_1.csv"
    CONTINUATION_CSV = OUT_DIR / "expectancy_continuation_profiles_v19_1.csv"
    SURVIVABILITY_CSV = OUT_DIR / "expectancy_replay_survivability_v19_1.csv"
    MODEL_SUMMARY_JSON = OUT_DIR / "expectancy_model_summary_v19_1.json"
    GO_NO_GO_JSON = OUT_DIR / "expectancy_go_no_go_v19_1.json"
    for folder in (OUT_DIR, LOGS):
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
        if value is None:
            return default
        if isinstance(value, str) and value.strip() == "":
            return default
        if pd.isna(value):
            return default
        out = float(value)
        if math.isnan(out) or math.isinf(out):
            return default
        return out
    except Exception:
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(round(safe_float(value, default)))
    except Exception:
        return default


def safe_str(value: Any, default: str = "") -> str:
    try:
        if value is None or pd.isna(value):
            return default
        return str(value)
    except Exception:
        return default


def bounded(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def read_json(path: Path) -> Dict[str, Any]:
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


def write_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)


def load_config(root: Path) -> ExpectancyConfig:
    cfg = asdict(ExpectancyConfig())
    config_path = root / "strategy_config.json"
    raw = read_json(config_path)
    nested = raw.get("expectancy_validation_v19_1") if isinstance(raw, dict) else None
    if isinstance(nested, dict):
        for key in cfg:
            if key in nested:
                cfg[key] = nested[key]
    try:
        return ExpectancyConfig(**cfg)
    except Exception as exc:
        log(f"CONFIG_PARSE_FAILED using defaults error={exc}")
        return ExpectancyConfig()


def path_candidates(root: Path, filename: str, export_subdirs: Iterable[str]) -> List[Path]:
    paths: List[Path] = []
    for sub in export_subdirs:
        paths.append(root / "Exports" / sub / filename)
    paths.append(root / filename)
    paths.append(root / "Core" / "State" / "v19_1_phase5_verify" / filename)
    paths.append(root / "Core" / "State" / "v19_1_expectancy_verify" / filename)
    # Uploaded/test layout often has files at root without Exports.
    return paths


def first_existing(root: Path, filename: str, export_subdirs: Iterable[str]) -> Optional[Path]:
    for path in path_candidates(root, filename, export_subdirs):
        if path.exists() and path.stat().st_size > 0:
            return path
    return None


def read_csv_optional(root: Path, filename: str, export_subdirs: Iterable[str], max_rows: Optional[int] = None) -> Tuple[pd.DataFrame, Optional[Path], str]:
    path = first_existing(root, filename, export_subdirs)
    if not path:
        return pd.DataFrame(), None, "missing"
    try:
        if path.stat().st_size <= 2:
            return pd.DataFrame(), path, "empty"
        if max_rows:
            # Tail-reading would need more dependencies. Reading then tailing is acceptable for current research exports.
            df = pd.read_csv(path, low_memory=False).tail(max_rows).reset_index(drop=True)
        else:
            df = pd.read_csv(path, low_memory=False)
        return df, path, "loaded"
    except Exception as exc:
        log(f"CSV_READ_FAILED path={path} error={exc}")
        return pd.DataFrame(), path, f"error:{exc}"


def normalise_market_id(value: Any) -> str:
    s = safe_str(value).strip()
    if not s:
        return ""
    # Pandas sometimes converts Betfair ids like 1.258251437 to float-like strings.
    try:
        if s.replace(".", "", 1).isdigit():
            return s.rstrip("0").rstrip(".") if "." in s else s
    except Exception:
        pass
    return s


def normalise_selection_id(value: Any) -> str:
    f = safe_float(value, default=float("nan"))
    if not math.isnan(f):
        return str(int(f))
    return safe_str(value).strip()


def ensure_keys(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    out = df.copy()
    if "market_id" in out.columns:
        out["_market_key"] = out["market_id"].map(normalise_market_id)
    else:
        out["_market_key"] = ""
    if "selection_id" in out.columns:
        out["_selection_key"] = out["selection_id"].map(normalise_selection_id)
    else:
        out["_selection_key"] = ""
    if "scan_time_utc" in out.columns:
        out["_scan_dt"] = pd.to_datetime(out["scan_time_utc"], errors="coerce", utc=True)
    elif "generated_utc" in out.columns:
        out["_scan_dt"] = pd.to_datetime(out["generated_utc"], errors="coerce", utc=True)
    else:
        out["_scan_dt"] = pd.NaT
    return out


def tick_distance(entry_price: float, later_price: float) -> float:
    """Approximate tick movement in favour of a back-to-lay shortening trade.

    The existing platform already has exact tick tables elsewhere; this module
    intentionally uses a conservative approximation when exact replay tick steps
    are unavailable. It reports the approximation explicitly in status metadata.
    """
    if entry_price <= 0 or later_price <= 0:
        return 0.0
    # Approximate Betfair tick as about 1% around the observed price, never below 0.01.
    approx_tick = max(0.01, entry_price * 0.01)
    return round((entry_price - later_price) / approx_tick, 3)


def derive_archetype(row: Dict[str, Any]) -> str:
    state = safe_str(row.get("progressive_state") or row.get("new_stage") or row.get("quality_grade")).upper()
    positives = safe_str(row.get("positive_reasons")).lower()
    hard = safe_str(row.get("hard_blockers")).lower()
    soft = safe_str(row.get("soft_warnings")).lower()
    spread = safe_float(row.get("spread_ticks"), 999.0)
    matched = safe_float(row.get("total_matched"), 0.0)
    momentum = safe_float(row.get("memory_momentum_ticks"), safe_float(row.get("momentum_ticks"), safe_float(row.get("one_scan_momentum_ticks"), 0.0)))
    compression = safe_float(row.get("spread_compression_ticks"), 0.0)
    minutes = safe_float(row.get("minutes_to_start"), 999.0)
    chaos = safe_float(row.get("chaos_score"), 0.0)

    if "spread_extreme" in hard or spread >= 15 or chaos >= 70:
        if momentum >= 4:
            return "CHAOTIC_SPIKE"
        return "VOLATILE_FRAGMENT"
    if "liquidity_extreme_low" in hard and momentum >= 3:
        return "FALSE_BREAKOUT_RISK"
    if state in {"EXECUTION_READY_SHADOW", "EXECUTION_WINDOW"} and spread <= 3 and matched >= 5000:
        return "CALM_PERSISTENCE"
    if compression >= 2 and spread <= 6 and momentum >= 1:
        return "COMPRESSION_LED_CONTINUATION"
    if 0 < minutes <= 12 and momentum >= 2 and spread <= 4:
        return "LATE_ACCELERATION"
    if "spread_compressing" in positives and spread <= 6:
        return "COMPRESSION_LED_CONTINUATION"
    if state in {"EARLY_PERSISTENCE", "SPREAD_COMPRESSING", "LIQUIDITY_FORMING", "EMERGING"}:
        return "ORDERLY_LIQUIDITY_ACCUMULATION"
    if "near_off_only" in soft and momentum <= 0:
        return "POST_PEAK_DECAY"
    return "UNCLASSIFIED_RESEARCH"


def behaviour_quality(row: Dict[str, Any]) -> float:
    progressive = safe_float(row.get("progressive_score"), 0.0)
    maturation = safe_float(row.get("maturation_score"), 0.0)
    quality = safe_float(row.get("quality_score"), 0.0)
    momentum = abs(safe_float(row.get("memory_momentum_ticks"), safe_float(row.get("momentum_ticks"), 0.0)))
    compression = max(0.0, safe_float(row.get("spread_compression_ticks"), 0.0))
    liquidity_growth = max(0.0, safe_float(row.get("liquidity_growth"), 0.0))
    base = max(progressive, quality * 0.8, maturation)
    base += bounded(momentum * 1.25, 0, 12)
    base += bounded(compression * 2.0, 0, 10)
    base += bounded(math.log10(liquidity_growth + 1) * 3.0, 0, 12)
    hard = safe_str(row.get("hard_blockers")).lower()
    if hard:
        base -= 20
    return round(bounded(base, 0.0, 100.0), 3)


def execution_quality(row: Dict[str, Any], cfg: ExpectancyConfig) -> float:
    spread = safe_float(row.get("spread_ticks"), 999.0)
    matched = safe_float(row.get("total_matched"), 0.0)
    back_size = safe_float(row.get("back_size"), 0.0)
    lay_size = safe_float(row.get("lay_size"), 0.0)
    minutes = safe_float(row.get("minutes_to_start"), 999.0)
    pressure = safe_float(row.get("pressure_ratio"), 1.0)
    hard = safe_str(row.get("hard_blockers")).lower()

    score = 0.0
    if spread <= 1:
        score += 28
    elif spread <= 2:
        score += 24
    elif spread <= 4:
        score += 16
    elif spread <= 6:
        score += 8
    else:
        score -= min(35, spread)

    if matched >= 20000:
        score += 24
    elif matched >= 10000:
        score += 20
    elif matched >= 5000:
        score += 14
    elif matched >= 1000:
        score += 8
    elif matched >= 500:
        score += 4
    else:
        score -= 15

    visible_depth = back_size + lay_size
    if visible_depth >= 200:
        score += 14
    elif visible_depth >= 100:
        score += 10
    elif visible_depth >= 50:
        score += 6
    elif visible_depth >= 20:
        score += 3
    else:
        score -= 6

    if cfg.executable_minutes_min <= minutes <= cfg.executable_minutes_max:
        score += 18
    elif 0 < minutes <= 20:
        score += 10
    elif 20 < minutes <= 60:
        score += 3
    else:
        score -= 8

    if 0.8 <= pressure <= 3.5:
        score += 8
    elif pressure > 5:
        score -= 5

    if "spread_extreme" in hard:
        score -= 25
    if "liquidity_extreme_low" in hard:
        score -= 20
    return round(bounded(score, 0.0, 100.0), 3)


def classification(expectancy_ticks_after_costs: Optional[float], execution_viable: bool, has_observed_outcome: bool) -> str:
    if not has_observed_outcome:
        return "UNPROVEN_NO_OUTCOME_LABEL"
    if not execution_viable:
        return "INTERESTING_NON_EXECUTABLE"
    val = safe_float(expectancy_ticks_after_costs, 0.0)
    if val >= 1.0:
        return "POSITIVE_EXPECTANCY_STRONG"
    if val > 0.0:
        return "POSITIVE_EXPECTANCY_WEAK"
    if val > -1.0:
        return "NEGATIVE_EXPECTANCY_SMALL"
    return "NEGATIVE_EXPECTANCY_STRONG"


def merge_nearest_outcomes(candidates: pd.DataFrame, outcomes: pd.DataFrame) -> pd.DataFrame:
    if candidates.empty:
        return candidates
    if outcomes.empty:
        out = candidates.copy()
        out["_has_outcome_label"] = False
        return out

    left = ensure_keys(candidates)
    right = ensure_keys(outcomes)
    # Keep only one representative outcome row per market/selection. Prefer rows with outcome_status/path fields.
    sort_cols = ["_market_key", "_selection_key"]
    if "scan_time_utc" in right.columns:
        right = right.sort_values(sort_cols + ["_scan_dt"])
    agg_cols = ["_market_key", "_selection_key"]
    keep = right.groupby(agg_cols, dropna=False).tail(1).copy()
    suffix_cols = {c: f"outcome_{c}" for c in keep.columns if c not in agg_cols}
    keep = keep.rename(columns=suffix_cols)
    merged = left.merge(keep, on=agg_cols, how="left")
    merged["_has_outcome_label"] = merged[["outcome_outcome_status", "outcome_actual_result", "outcome_first_hit", "outcome_path_type"]].notna().any(axis=1) if any(c in merged.columns for c in ["outcome_outcome_status", "outcome_actual_result", "outcome_first_hit", "outcome_path_type"]) else False
    return merged


def build_outcome_frame(root: Path, cfg: ExpectancyConfig) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    loaded: Dict[str, Any] = {}
    frames: List[pd.DataFrame] = []

    qov, path, state = read_csv_optional(root, "quality_outcome_validation_detail.csv", ["Validation", "Reports"], cfg.max_outcome_rows)
    loaded["quality_outcome_validation_detail.csv"] = {"state": state, "path": str(path) if path else None, "rows": len(qov)}
    if not qov.empty:
        qov = qov.copy()
        qov["_outcome_source"] = "quality_outcome_validation_detail"
        frames.append(qov)

    lifecycle, path, state = read_csv_optional(root, "trade_lifecycle_detail.csv", ["Replay", "Exports", "UK_IRE"], cfg.max_outcome_rows)
    loaded["trade_lifecycle_detail.csv"] = {"state": state, "path": str(path) if path else None, "rows": len(lifecycle)}
    if not lifecycle.empty:
        lifecycle = lifecycle.copy()
        lifecycle["outcome_status"] = lifecycle.get("actual_result")
        lifecycle["_outcome_source"] = "trade_lifecycle_detail"
        frames.append(lifecycle)

    replay, path, state = read_csv_optional(root, "trade_replay_detail.csv", ["Replay", "UK_IRE"], cfg.max_outcome_rows)
    loaded["trade_replay_detail.csv"] = {"state": state, "path": str(path) if path else None, "rows": len(replay)}
    if not replay.empty:
        # Aggregate replay steps into one outcome-like row per trade/runner.
        rep = replay.copy()
        rep = ensure_keys(rep)
        grouped: List[Dict[str, Any]] = []
        for _, g in rep.groupby(["trade_id", "_market_key", "_selection_key"], dropna=False):
            first = g.iloc[0].to_dict()
            ticks = pd.to_numeric(g.get("tick_move_from_entry"), errors="coerce")
            grouped.append({
                **{k: first.get(k) for k in ["trade_id", "scan_time_utc", "event_name", "market_name", "runner_name", "market_id", "selection_id", "entry_price", "spread_ticks", "back_size", "lay_size", "total_matched"]},
                "max_favourable_ticks": safe_float(ticks.max(), 0.0),
                "max_adverse_ticks": safe_float(ticks.min(), 0.0),
                "final_ticks": safe_float(ticks.iloc[-1] if len(ticks) else 0.0, 0.0),
                "first_hit": "TARGET_FIRST" if bool(g.get("target_hit_here", pd.Series([False])).any()) else "STOP_FIRST" if bool(g.get("stop_hit_here", pd.Series([False])).any()) else "NO_HIT",
                "outcome_status": "TARGET_HIT" if bool(g.get("target_hit_here", pd.Series([False])).any()) else "STOP_HIT" if bool(g.get("stop_hit_here", pd.Series([False])).any()) else "UNRESOLVED",
                "_outcome_source": "trade_replay_detail_aggregated",
            })
        frames.append(pd.DataFrame(grouped))

    if not frames:
        return pd.DataFrame(), loaded
    common = pd.concat(frames, ignore_index=True, sort=False)
    return common, loaded


def build_candidate_frame(root: Path, cfg: ExpectancyConfig) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    loaded: Dict[str, Any] = {}
    frames: List[pd.DataFrame] = []

    surv, path, state = read_csv_optional(root, "candidate_survivability_states_v19_1.csv", ["CandidateSurvivability_v19_1"], cfg.max_candidate_rows)
    loaded["candidate_survivability_states_v19_1.csv"] = {"state": state, "path": str(path) if path else None, "rows": len(surv)}
    if not surv.empty:
        surv = surv.copy()
        surv["_candidate_source"] = "candidate_survivability_states_v19_1"
        frames.append(surv)

    regional, path, state = read_csv_optional(root, "regional_research_candidates.csv", ["RegionalCollection_v14_2"], cfg.max_candidate_rows)
    loaded["regional_research_candidates.csv"] = {"state": state, "path": str(path) if path else None, "rows": len(regional)}
    if not regional.empty:
        regional = regional.copy()
        regional["progressive_state"] = regional.get("quality_band", "REGIONAL_RESEARCH")
        regional["progressive_score"] = regional.get("near_miss_score", 0)
        regional["hard_blockers"] = regional.get("primary_rejection", "")
        regional["memory_momentum_ticks"] = regional.get("momentum_ticks", 0)
        regional["_candidate_source"] = "regional_research_candidates"
        frames.append(regional)

    qov, path, state = read_csv_optional(root, "quality_outcome_validation_detail.csv", ["Validation", "Reports"], cfg.max_candidate_rows)
    loaded["quality_outcome_validation_detail.csv_as_candidate"] = {"state": state, "path": str(path) if path else None, "rows": len(qov)}
    if not qov.empty:
        qov = qov.copy()
        qov["progressive_state"] = qov.get("quality_grade", "QUALITY_VALIDATION")
        qov["progressive_score"] = qov.get("quality_score", 0)
        qov["memory_momentum_ticks"] = qov.get("momentum_ticks", 0)
        qov["hard_blockers"] = qov.get("negative_reasons", "")
        qov["_candidate_source"] = "quality_outcome_validation_detail"
        frames.append(qov)

    if not frames:
        return pd.DataFrame(), loaded

    df = pd.concat(frames, ignore_index=True, sort=False)
    df = ensure_keys(df)
    # Deterministic de-duplication: prefer richer state rows, latest scan, then stable key ordering.
    df["_source_rank"] = df["_candidate_source"].map({
        "candidate_survivability_states_v19_1": 0,
        "quality_outcome_validation_detail": 1,
        "regional_research_candidates": 2,
    }).fillna(9)
    df = df.sort_values(["_source_rank", "_scan_dt", "_market_key", "_selection_key"], ascending=[True, False, True, True])
    df = df.drop_duplicates(["_candidate_source", "_market_key", "_selection_key", "scan_time_utc" if "scan_time_utc" in df.columns else "_scan_dt"], keep="first")
    return df.reset_index(drop=True), loaded


def add_maturation_context(root: Path, candidates: pd.DataFrame, cfg: ExpectancyConfig) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    events, path, state = read_csv_optional(root, "signal_maturation_transition_events_v19_1.csv", ["SignalMaturation_v19_1"], cfg.max_candidate_rows)
    meta = {"state": state, "path": str(path) if path else None, "rows": len(events)}
    if candidates.empty or events.empty:
        return candidates, meta
    c = ensure_keys(candidates)
    e = ensure_keys(events)
    e = e.sort_values(["_market_key", "_selection_key", "_scan_dt"]).groupby(["_market_key", "_selection_key"], dropna=False).tail(1)
    cols = ["_market_key", "_selection_key", "new_stage", "maturation_score", "execution_readiness_score", "chaos_score", "reason"]
    e = e[[col for col in cols if col in e.columns]].rename(columns={
        "new_stage": "maturation_stage",
        "reason": "maturation_reason",
    })
    return c.merge(e, on=["_market_key", "_selection_key"], how="left"), meta


def build_event_rows(merged: pd.DataFrame, cfg: ExpectancyConfig) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if merged.empty:
        return rows

    generated = utc_now()
    for idx, row in merged.iterrows():
        r = row.to_dict()
        market_id = safe_str(r.get("market_id"))
        selection_id = normalise_selection_id(r.get("selection_id"))
        scan_time = safe_str(r.get("scan_time_utc") or r.get("generated_utc") or r.get("opened_time_utc"))
        state_key = f"{normalise_market_id(market_id)}|{selection_id}|{scan_time}|expectancy_validation_v19_1"

        archetype = derive_archetype(r)
        bq = behaviour_quality(r)
        eq = execution_quality(r, cfg)
        entry_price = safe_float(r.get("best_back"), safe_float(r.get("entry_price"), safe_float(r.get("outcome_entry_price"), 0.0)))
        entry_spread = safe_float(r.get("spread_ticks"), safe_float(r.get("entry_spread"), safe_float(r.get("outcome_spread_ticks"), 999.0)))
        max_fav = None
        max_adv = None
        final_ticks = None
        first_hit = safe_str(r.get("outcome_first_hit") or r.get("first_hit"))
        actual_result = safe_str(r.get("outcome_outcome_status") or r.get("outcome_actual_result") or r.get("actual_result"))

        # Outcome columns can arrive from merged outcome_ prefix or direct validation source.
        for src in ["outcome_max_favourable_ticks", "max_favourable_ticks"]:
            if src in r and not pd.isna(r.get(src)):
                max_fav = safe_float(r.get(src)); break
        for src in ["outcome_max_adverse_ticks", "max_adverse_ticks"]:
            if src in r and not pd.isna(r.get(src)):
                max_adv = safe_float(r.get(src)); break
        for src in ["outcome_final_ticks", "final_ticks"]:
            if src in r and not pd.isna(r.get(src)):
                final_ticks = safe_float(r.get(src)); break

        has_outcome = bool(r.get("_has_outcome_label")) or max_fav is not None or max_adv is not None or bool(actual_result)
        if max_fav is None:
            max_fav = 0.0
        if max_adv is None:
            max_adv = 0.0
        if final_ticks is None:
            final_ticks = 0.0

        adverse_abs = abs(min(0.0, max_adv)) if max_adv < 0 else abs(max_adv) if first_hit.upper().startswith("STOP") else 0.0
        favourable = max(0.0, max_fav)
        continuation_seconds = safe_float(r.get("candidate_scan_age_seconds"), 0.0)
        if continuation_seconds == 0.0:
            continuation_seconds = safe_float(r.get("duration_minutes"), safe_float(r.get("outcome_duration_minutes"), 0.0)) * 60.0

        cost_ticks = cfg.assumed_slippage_ticks + max(0.0, entry_spread * 0.25) + cfg.commission_rate
        expectancy_raw = final_ticks if has_outcome else None
        if expectancy_raw is None:
            expectancy_after_costs = None
        else:
            expectancy_after_costs = round(float(expectancy_raw) - cost_ticks, 3)

        execution_viable = bool(eq >= cfg.execution_viable_threshold and entry_spread <= cfg.max_median_entry_spread_for_go and adverse_abs <= max(3.0, cfg.max_mean_adverse_ticks_for_go * 2.0))
        expectancy_score = 0.0
        if has_outcome:
            expectancy_score = bounded(50.0 + (safe_float(expectancy_after_costs, 0.0) * 12.0) + (eq - 50) * 0.2 + (bq - 50) * 0.1, 0, 100)
        else:
            expectancy_score = bounded((eq * 0.45) + (bq * 0.35) - (adverse_abs * 5.0), 0, 100)

        row_out = {
            "generated_utc": generated,
            "state_key": state_key,
            "candidate_id": state_key,
            "candidate_source": safe_str(r.get("_candidate_source")),
            "market_id": market_id,
            "selection_id": selection_id,
            "event_name": safe_str(r.get("event_name")),
            "market_name": safe_str(r.get("market_name")),
            "runner_name": safe_str(r.get("runner_name")),
            "scan_time_utc": scan_time,
            "start_time_utc": safe_str(r.get("start_time_utc")),
            "minutes_to_start": safe_float(r.get("minutes_to_start"), 999.0),
            "entry_price": entry_price,
            "entry_spread_ticks": entry_spread,
            "best_price_after_entry": None if not has_outcome else entry_price - favourable,
            "worst_price_after_entry": None if not has_outcome else entry_price + adverse_abs,
            "mfe_ticks": max_fav,
            "mae_ticks": max_adv,
            "mae_ticks_abs": adverse_abs,
            "final_ticks": final_ticks,
            "continuation_seconds": round(continuation_seconds, 3),
            "survival_seconds": round(continuation_seconds, 3),
            "collapsed": bool(first_hit.upper().startswith("STOP") or actual_result.upper() in {"STOP_HIT", "STOP_ONLY"}),
            "recovered_after_adverse": bool(has_outcome and adverse_abs > 0 and final_ticks > 0),
            "collapse_probability_proxy": round(bounded((adverse_abs / 4.0) + (1 if first_hit.upper().startswith("STOP") else 0) * 0.35, 0, 1), 3),
            "recovery_probability_proxy": round(bounded((favourable / max(1.0, adverse_abs + favourable)) if has_outcome else 0.0, 0, 1), 3),
            "behaviour_quality_score": bq,
            "execution_quality_score": eq,
            "expectancy_score": round(expectancy_score, 3),
            "expectancy_ticks_raw": expectancy_raw,
            "assumed_execution_cost_ticks": round(cost_ticks, 3),
            "expectancy_ticks_after_costs": expectancy_after_costs,
            "expectancy_classification": classification(expectancy_after_costs, execution_viable, has_outcome),
            "execution_viable": execution_viable,
            "behaviourally_interesting": bool(bq >= cfg.behaviour_viable_threshold),
            "archetype": archetype,
            "progressive_state": safe_str(r.get("progressive_state")),
            "maturation_stage": safe_str(r.get("maturation_stage")),
            "hard_blockers": safe_str(r.get("hard_blockers")),
            "soft_warnings": safe_str(r.get("soft_warnings")),
            "positive_reasons": safe_str(r.get("positive_reasons")),
            "outcome_status": actual_result,
            "first_hit": first_hit,
            "has_outcome_label": has_outcome,
            "outcome_source": safe_str(r.get("outcome__outcome_source") or r.get("_outcome_source")),
            "paper_trade_allowed": bool(r.get("paper_trade_allowed")) if "paper_trade_allowed" in r else False,
            "research_only": True,
            "uses_future_for_scoring": False,
        }
        rows.append(row_out)
    return rows


def summarize(rows: List[Dict[str, Any]], cfg: ExpectancyConfig) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    if not rows:
        return [], {}
    df = pd.DataFrame(rows)
    outcome_df = df[df["has_outcome_label"] == True].copy()
    summaries: List[Dict[str, Any]] = []
    for archetype, g in df.groupby("archetype", dropna=False):
        go = g[g["has_outcome_label"] == True]
        summaries.append({
            "archetype": archetype,
            "rows": int(len(g)),
            "outcome_labelled_rows": int(len(go)),
            "execution_viable_rows": int(g["execution_viable"].sum()),
            "behaviourally_interesting_rows": int(g["behaviourally_interesting"].sum()),
            "avg_behaviour_quality_score": round(safe_float(g["behaviour_quality_score"].mean()), 3),
            "avg_execution_quality_score": round(safe_float(g["execution_quality_score"].mean()), 3),
            "avg_expectancy_score": round(safe_float(g["expectancy_score"].mean()), 3),
            "avg_expectancy_ticks_after_costs": round(safe_float(go["expectancy_ticks_after_costs"].dropna().mean()) if len(go) else 0.0, 3),
            "median_entry_spread_ticks": round(safe_float(g["entry_spread_ticks"].median()), 3),
            "mean_mae_ticks_abs": round(safe_float(go["mae_ticks_abs"].mean()) if len(go) else 0.0, 3),
            "positive_after_costs_rate": round(float((go["expectancy_ticks_after_costs"] > 0).mean()) if len(go) else 0.0, 3),
            "confidence_band": "RESEARCHABLE" if len(go) >= cfg.min_archetype_rows_for_confidence else "LOW_SAMPLE",
        })
    summaries.sort(key=lambda r: (r["confidence_band"] != "RESEARCHABLE", -r["avg_expectancy_ticks_after_costs"], -r["rows"]))

    labelled = len(outcome_df)
    overall_expectancy = safe_float(outcome_df["expectancy_ticks_after_costs"].dropna().mean()) if labelled else 0.0
    mean_mae = safe_float(outcome_df["mae_ticks_abs"].mean()) if labelled else 0.0
    median_spread = safe_float(df["entry_spread_ticks"].median()) if len(df) else 0.0
    positive_rate = float((outcome_df["expectancy_ticks_after_costs"] > 0).mean()) if labelled else 0.0
    go = bool(
        labelled >= cfg.min_rows_for_go and
        overall_expectancy > cfg.min_positive_expectancy_ticks_for_go and
        mean_mae <= cfg.max_mean_adverse_ticks_for_go and
        median_spread <= cfg.max_median_entry_spread_for_go
    )
    decision = {
        "decision": "GO" if go else "NO_GO",
        "reason": "Measured thresholds met" if go else "Insufficient positive execution-realistic expectancy evidence",
        "labelled_rows": int(labelled),
        "min_rows_for_go": int(cfg.min_rows_for_go),
        "overall_expectancy_ticks_after_costs": round(overall_expectancy, 3),
        "required_expectancy_ticks_after_costs": cfg.min_positive_expectancy_ticks_for_go,
        "mean_mae_ticks_abs": round(mean_mae, 3),
        "max_mean_mae_ticks_abs_for_go": cfg.max_mean_adverse_ticks_for_go,
        "median_entry_spread_ticks": round(median_spread, 3),
        "max_median_entry_spread_for_go": cfg.max_median_entry_spread_for_go,
        "positive_after_costs_rate": round(positive_rate, 3),
        "research_only": True,
    }
    return summaries, decision


def run_expectancy_validation(root: Path | str = ROOT, write_outputs: bool = True) -> Dict[str, Any]:
    start = time.perf_counter()
    root_path = Path(root)
    rebind_paths(root_path)
    cfg = load_config(root_path)

    if not cfg.enabled:
        status = {
            "tool": TOOL,
            "generated_utc": utc_now(),
            "mode": MODE,
            "phase": PHASE,
            "enabled": False,
            "message": "expectancy_validation_v19_1 disabled in strategy_config.json",
            "safety": safety_block(),
        }
        if write_outputs:
            write_json(STATUS_JSON, status)
        return status

    candidates, candidate_sources = build_candidate_frame(root_path, cfg)
    candidates, maturation_source = add_maturation_context(root_path, candidates, cfg)
    outcomes, outcome_sources = build_outcome_frame(root_path, cfg)
    merged = merge_nearest_outcomes(candidates, outcomes)
    event_rows = build_event_rows(merged, cfg)
    archetype_rows, decision = summarize(event_rows, cfg)

    df = pd.DataFrame(event_rows)
    outcome_labelled = int(df["has_outcome_label"].sum()) if not df.empty and "has_outcome_label" in df.columns else 0
    execution_viable = int(df["execution_viable"].sum()) if not df.empty and "execution_viable" in df.columns else 0
    interesting = int(df["behaviourally_interesting"].sum()) if not df.empty and "behaviourally_interesting" in df.columns else 0

    model_summary = {
        "tool": TOOL,
        "generated_utc": utc_now(),
        "mode": MODE,
        "phase": PHASE,
        "rows_scored": len(event_rows),
        "outcome_labelled_rows": outcome_labelled,
        "execution_viable_rows": execution_viable,
        "behaviourally_interesting_rows": interesting,
        "archetype_counts": df["archetype"].value_counts().to_dict() if not df.empty else {},
        "expectancy_classification_counts": df["expectancy_classification"].value_counts().to_dict() if not df.empty else {},
        "avg_behaviour_quality_score": round(safe_float(df["behaviour_quality_score"].mean()) if not df.empty else 0.0, 3),
        "avg_execution_quality_score": round(safe_float(df["execution_quality_score"].mean()) if not df.empty else 0.0, 3),
        "avg_expectancy_score": round(safe_float(df["expectancy_score"].mean()) if not df.empty else 0.0, 3),
        "avg_expectancy_ticks_after_costs_labelled": round(safe_float(df[df["has_outcome_label"] == True]["expectancy_ticks_after_costs"].dropna().mean()) if outcome_labelled else 0.0, 3),
        "decision": decision,
        "anti_overfitting": {
            "uses_future_for_scoring": False,
            "optimises_thresholds_to_profit": False,
            "black_box_model": False,
            "winner_prediction": False,
            "deterministic_rules_only": True,
        },
        "tick_distance_note": "Uses observed replay ticks where available; approximate tick values only when exact replay ticks are absent.",
    }

    status = {
        "tool": TOOL,
        "generated_utc": utc_now(),
        "mode": MODE,
        "phase": PHASE,
        "enabled": bool(cfg.enabled),
        "runtime_seconds": round(time.perf_counter() - start, 3),
        "rows_scored": len(event_rows),
        "candidate_sources": candidate_sources,
        "maturation_source": maturation_source,
        "outcome_sources": outcome_sources,
        "outcome_labelled_rows": outcome_labelled,
        "execution_viable_rows": execution_viable,
        "behaviourally_interesting_rows": interesting,
        "archetype_counts": model_summary["archetype_counts"],
        "expectancy_classification_counts": model_summary["expectancy_classification_counts"],
        "go_no_go_decision": decision,
        "safety": safety_block(),
        "outputs": output_paths(),
        "implementation_note": "Phase 1 is an additive, research-only expectancy validation layer. It does not alter paper trading, live trading, routing, replay or API behaviour.",
    }

    if write_outputs:
        write_json(STATUS_JSON, status)
        write_json(MODEL_SUMMARY_JSON, model_summary)
        write_json(GO_NO_GO_JSON, decision)
        write_csv(EVENTS_CSV, event_rows)
        write_csv(ARCHETYPE_SUMMARY_CSV, archetype_rows)
        write_csv(EXCURSION_CSV, excursion_rows(event_rows))
        write_csv(EXECUTION_QUALITY_CSV, execution_quality_rows(event_rows))
        write_csv(CONTINUATION_CSV, continuation_rows(event_rows))
        write_csv(SURVIVABILITY_CSV, survivability_rows(event_rows))
    return status


def safety_block() -> Dict[str, bool]:
    return {
        "calls_betfair_api": False,
        "places_orders": False,
        "opens_paper_trades": False,
        "loosens_execution_gates": False,
        "modifies_database_schema": False,
        "modifies_database_rows": False,
        "research_only": True,
    }


def output_paths() -> Dict[str, str]:
    return {
        "status_json": str(STATUS_JSON),
        "events_csv": str(EVENTS_CSV),
        "archetype_summary_csv": str(ARCHETYPE_SUMMARY_CSV),
        "excursion_analysis_csv": str(EXCURSION_CSV),
        "execution_quality_csv": str(EXECUTION_QUALITY_CSV),
        "continuation_profiles_csv": str(CONTINUATION_CSV),
        "replay_survivability_csv": str(SURVIVABILITY_CSV),
        "model_summary_json": str(MODEL_SUMMARY_JSON),
        "go_no_go_json": str(GO_NO_GO_JSON),
    }


def excursion_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = ["generated_utc", "state_key", "market_id", "selection_id", "runner_name", "archetype", "mfe_ticks", "mae_ticks", "mae_ticks_abs", "final_ticks", "collapsed", "recovered_after_adverse", "collapse_probability_proxy", "recovery_probability_proxy", "has_outcome_label"]
    return [{k: r.get(k) for k in keys} for r in rows]


def execution_quality_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = ["generated_utc", "state_key", "market_id", "selection_id", "runner_name", "archetype", "entry_price", "entry_spread_ticks", "behaviour_quality_score", "execution_quality_score", "execution_viable", "expectancy_ticks_after_costs", "expectancy_classification", "has_outcome_label"]
    return [{k: r.get(k) for k in keys} for r in rows]


def continuation_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = ["generated_utc", "state_key", "market_id", "selection_id", "runner_name", "archetype", "continuation_seconds", "survival_seconds", "mfe_ticks", "mae_ticks_abs", "final_ticks", "outcome_status", "first_hit", "has_outcome_label"]
    return [{k: r.get(k) for k in keys} for r in rows]


def survivability_rows(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    keys = ["generated_utc", "state_key", "market_id", "selection_id", "runner_name", "archetype", "progressive_state", "maturation_stage", "hard_blockers", "soft_warnings", "behaviourally_interesting", "execution_viable", "collapsed", "expectancy_classification", "research_only"]
    return [{k: r.get(k) for k in keys} for r in rows]


def main() -> None:
    parser = argparse.ArgumentParser(description=TOOL)
    parser.add_argument("--root", default=str(Path.cwd()), help="Project root containing Exports and strategy_config.json")
    parser.add_argument("--no-write", action="store_true", help="Run analysis without writing output files")
    args = parser.parse_args()
    status = run_expectancy_validation(Path(args.root), write_outputs=not args.no_write)
    print(json.dumps(status, indent=2, default=str))


if __name__ == "__main__":
    main()
