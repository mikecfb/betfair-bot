
"""
Forward Stability Validation v19.1

Research-only additive analysis layer.

Purpose:
- test whether promoted/provisional behavioural families survive forward-like validation
- compare discovery vs forward slices deterministically
- measure region and market-regime robustness
- produce promotion retention / demotion recommendations
- create a forward shadow candidate log

This module:
- does not call Betfair API
- does not place orders
- does not open paper trades
- does not modify database rows or schema
- does not alter scanner, router, cadence, execution, strategy config, or gates
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd


VERSION = "v19_1"
TOOL_NAME = "Forward Stability Validation v19.1"
EXPORT_DIR = Path("Exports") / "ForwardStabilityValidation_v19_1"

INPUT_PATHS = {
    "unclassified_decomposition_detail": Path("Exports/StructuralClassificationExpansion_v19_1/unclassified_decomposition_detail_v19_1.csv"),
    "sub_archetype_expectancy_summary": Path("Exports/StructuralClassificationExpansion_v19_1/sub_archetype_expectancy_summary_v19_1.csv"),
    "archetype_promotion_recommendations": Path("Exports/StructuralClassificationExpansion_v19_1/archetype_promotion_recommendations_v19_1.csv"),
    "classification_coverage_report": Path("Exports/StructuralClassificationExpansion_v19_1/classification_coverage_report_v19_1.csv"),
    "scale_frontier_detail": Path("Exports/SurvivableScaleExpansion_v19_1/scale_frontier_detail_v19_1.csv"),
    "continuation_quality": Path("Exports/ContinuationEntryOptimisation_v19_1/continuation_quality_scores_v19_1.csv"),
    "expectancy_events": Path("Exports/ExpectancyValidation_v19_1/expectancy_validation_events_v19_1.csv"),
    "friction_archetype": Path("Exports/ExecutionFriction_v19_1/archetype_execution_survivability_v19_1.csv"),
    "regional_candidates": Path("regional_research_candidates.csv"),
}

REQUIRED_EXPORTS = [
    "forward_stability_status_v19_1.json",
    "forward_holdout_summary_v19_1.csv",
    "forward_holdout_detail_v19_1.csv",
    "forward_expectancy_decay_report_v19_1.csv",
    "forward_sample_confidence_report_v19_1.csv",
    "family_forward_stability_summary_v19_1.csv",
    "family_forward_stability_detail_v19_1.csv",
    "family_drift_warning_report_v19_1.csv",
    "family_stability_rankings_v19_1.csv",
    "region_stability_summary_v19_1.csv",
    "market_regime_stability_summary_v19_1.csv",
    "family_by_region_matrix_v19_1.csv",
    "family_by_regime_matrix_v19_1.csv",
    "regime_failure_warning_report_v19_1.csv",
    "family_promotion_retention_recommendations_v19_1.csv",
    "family_demotion_warning_report_v19_1.csv",
    "forward_shadow_candidate_log_v19_1.csv",
    "forward_shadow_candidate_summary_v19_1.csv",
    "forward_shadow_near_miss_report_v19_1.csv",
    "forward_stability_model_summary_v19_1.json",
    "forward_validation_go_no_go_v19_1.json",
]

TARGET_FAMILIES = [
    "TIGHT_SPREAD_PERSISTENCE",
    "LOW_MAE_CONTINUATION",
    "QUIET_ACCUMULATION",
    "MFE_DOMINANT_CONTINUATION",
    "LATENT_CALM_PRESSURE",
    "SPREAD_LED_STRUCTURE",
    "UNKNOWN_POSITIVE_CORE",
    "UNKNOWN_NOISE_RESIDUE",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_read_csv(path: Path, max_rows: Optional[int] = None) -> Tuple[pd.DataFrame, Dict[str, object]]:
    meta = {"path": str(path), "exists": path.exists(), "rows": 0, "loaded": False, "error": None}
    if not path.exists():
        return pd.DataFrame(), meta
    try:
        df = pd.read_csv(path, low_memory=False)
        if max_rows is not None and len(df) > max_rows:
            df = df.tail(max_rows).copy()
            meta["truncated_to_tail_rows"] = max_rows
        meta["rows"] = int(len(df))
        meta["loaded"] = True
        return df, meta
    except Exception as exc:
        meta["error"] = repr(exc)
        return pd.DataFrame(), meta


def _first_existing_col(df: pd.DataFrame, names: Iterable[str]) -> Optional[str]:
    lower = {str(c).lower(): c for c in df.columns}
    for name in names:
        if name in df.columns:
            return name
        if str(name).lower() in lower:
            return lower[str(name).lower()]
    return None


def _numeric(df: pd.DataFrame, names: Iterable[str], default: float = 0.0) -> pd.Series:
    col = _first_existing_col(df, names)
    if col is None:
        return pd.Series([default] * len(df), index=df.index, dtype="float64")
    return pd.to_numeric(df[col], errors="coerce").fillna(default).astype("float64")


def _string(df: pd.DataFrame, names: Iterable[str], default: str = "") -> pd.Series:
    col = _first_existing_col(df, names)
    if col is None:
        return pd.Series([default] * len(df), index=df.index, dtype="object")
    return df[col].fillna(default).astype(str)


def _event_id(row: pd.Series, idx: int) -> str:
    raw = "|".join([
        str(row.get("event_id", "")),
        str(row.get("market_id", "")),
        str(row.get("selection_id", "")),
        str(row.get("scan_time_utc", "")),
        str(idx),
        VERSION,
    ])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _normalise_family(value: object) -> str:
    text = str(value).strip().upper().replace(" ", "_").replace("-", "_")
    if not text or text in {"NAN", "NONE", "NULL"}:
        return "UNKNOWN_POSITIVE_CORE"
    if text in TARGET_FAMILIES:
        return text
    if "TIGHT" in text and "SPREAD" in text:
        return "TIGHT_SPREAD_PERSISTENCE"
    if "LOW" in text and "MAE" in text:
        return "LOW_MAE_CONTINUATION"
    if "QUIET" in text or "ACCUMULATION" in text:
        return "QUIET_ACCUMULATION"
    if "MFE" in text:
        return "MFE_DOMINANT_CONTINUATION"
    if "LATENT" in text or "CALM" in text:
        return "LATENT_CALM_PRESSURE"
    if "SPREAD" in text:
        return "SPREAD_LED_STRUCTURE"
    if "NOISE" in text:
        return "UNKNOWN_NOISE_RESIDUE"
    return "UNKNOWN_POSITIVE_CORE"


def _prepare_dataset(inputs: Dict[str, pd.DataFrame]) -> Tuple[pd.DataFrame, Dict[str, object]]:
    source = "unclassified_decomposition_detail"
    df = inputs.get(source, pd.DataFrame()).copy()

    if df.empty:
        for name in ["scale_frontier_detail", "continuation_quality", "expectancy_events", "regional_candidates"]:
            if not inputs.get(name, pd.DataFrame()).empty:
                df = inputs[name].copy()
                source = name
                break

    if df.empty:
        source = "deterministic_fallback"
        df = pd.DataFrame([
            {"event_id":"fb1","provisional_sub_archetype":"TIGHT_SPREAD_PERSISTENCE","expectancy_score":45.0,"mae_ticks":0.2,"entry_spread_ticks":1,"continuation_quality_score":88,"mfe_mae_ratio":20,"entry_readiness_state":"ENTRY_CANDIDATE_SHADOW","minutes_to_off":8,"region":"UK_IE","liquidity_percentile":0.8},
            {"event_id":"fb2","provisional_sub_archetype":"TIGHT_SPREAD_PERSISTENCE","expectancy_score":39.0,"mae_ticks":0.5,"entry_spread_ticks":1,"continuation_quality_score":85,"mfe_mae_ratio":15,"entry_readiness_state":"ENTRY_CANDIDATE_SHADOW","minutes_to_off":9,"region":"AUS","liquidity_percentile":0.7},
            {"event_id":"fb3","provisional_sub_archetype":"LOW_MAE_CONTINUATION","expectancy_score":28.0,"mae_ticks":0.0,"entry_spread_ticks":3,"continuation_quality_score":80,"mfe_mae_ratio":10,"entry_readiness_state":"WATCH_ENTRY","minutes_to_off":12,"region":"AUS","liquidity_percentile":0.6},
            {"event_id":"fb4","provisional_sub_archetype":"UNKNOWN_NOISE_RESIDUE","expectancy_score":-5.0,"mae_ticks":6,"entry_spread_ticks":5,"continuation_quality_score":30,"mfe_mae_ratio":0.2,"entry_readiness_state":"FORWARD_REJECT","minutes_to_off":25,"region":"UNKNOWN_REGION","liquidity_percentile":0.1},
        ])

    if len(df) > 100000:
        df = df.tail(100000).copy()

    out = pd.DataFrame(index=df.index)
    out["event_id"] = _string(df, ["event_id"], "")
    missing = out["event_id"].astype(str).str.len() == 0
    out.loc[missing, "event_id"] = [_event_id(df.iloc[i], i) for i in range(int(missing.sum()))]

    out["source"] = source
    out["family"] = _string(df, ["provisional_sub_archetype", "family", "sub_archetype", "archetype"], "UNKNOWN_POSITIVE_CORE").map(_normalise_family)
    out["expectancy_score"] = _numeric(df, ["expectancy_score", "expectancy_after_costs", "mean_expectancy", "net_expectancy_ticks"], 0.0)
    out["mae_ticks"] = _numeric(df, ["mae_ticks", "mean_mae_ticks", "max_adverse_ticks_after_signal"], 3.0).abs()
    out["entry_spread_ticks"] = _numeric(df, ["entry_spread_ticks", "median_spread_ticks", "spread_ticks", "spread"], 4.0)
    out["continuation_quality_score"] = _numeric(df, ["continuation_quality_score", "mean_continuation_quality"], 50.0)
    out["mfe_mae_ratio"] = _numeric(df, ["mfe_mae_ratio", "mean_mfe_mae_ratio"], 1.0)
    out["entry_readiness_state"] = _string(df, ["entry_readiness_state", "readiness_state"], "NOT_READY")
    out["minutes_to_off"] = _numeric(df, ["minutes_to_off", "minutes_to_start", "time_to_off_minutes"], 999.0)
    out["region"] = _string(df, ["region", "market_region", "country_bucket"], "UNKNOWN_REGION").str.upper().replace({"UK": "UK_IE", "IRE": "UK_IE", "IRELAND": "UK_IE"})
    out.loc[~out["region"].isin(["UK_IE", "AUS", "OTHER", "UNKNOWN_REGION"]), "region"] = "OTHER"
    out["liquidity_percentile"] = _numeric(df, ["liquidity_percentile"], 0.5).clip(0, 1)

    if "scan_time_utc" in df.columns:
        out["scan_time_utc"] = _string(df, ["scan_time_utc"], "")
    elif "generated_utc" in df.columns:
        out["scan_time_utc"] = _string(df, ["generated_utc"], "")
    else:
        out["scan_time_utc"] = ""

    out["row_order"] = range(len(out))
    out["split"] = "discovery"
    if len(out) >= 10:
        cutoff = int(len(out) * 0.70)
        out.loc[out["row_order"] >= cutoff, "split"] = "forward"
    else:
        out.loc[out["row_order"] >= max(len(out)-1, 0), "split"] = "forward"

    out["liquidity_regime"] = out["liquidity_percentile"].map(_liquidity_regime)
    out["volatility_regime"] = out["continuation_quality_score"].map(_volatility_regime_from_quality)
    out["time_regime"] = out["minutes_to_off"].map(_time_regime)
    out["combined_regime"] = out["liquidity_regime"] + "|" + out["volatility_regime"] + "|" + out["time_regime"]
    out["positive_after_costs"] = out["expectancy_score"] > 0

    meta = {"selected_source": source, "rows": int(len(out)), "columns": list(out.columns)}
    return out.reset_index(drop=True), meta


def _liquidity_regime(v: float) -> str:
    if v >= 0.70:
        return "HIGH_LIQUIDITY"
    if v >= 0.35:
        return "MEDIUM_LIQUIDITY"
    return "LOW_LIQUIDITY"


def _volatility_regime_from_quality(q: float) -> str:
    # Quality is inverse-ish to volatility in this derived layer.
    if q >= 75:
        return "LOW_VOLATILITY"
    if q >= 55:
        return "MEDIUM_VOLATILITY"
    return "HIGH_VOLATILITY"


def _time_regime(minutes: float) -> str:
    if minutes <= 2:
        return "EXECUTION_WINDOW"
    if minutes <= 10:
        return "LATE_MARKET"
    if minutes <= 30:
        return "MID_MARKET"
    return "EARLY_MARKET"


def _agg(df: pd.DataFrame, group_cols: List[str]) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=group_cols + ["rows", "expectancy", "positive_rate", "mean_mae", "median_spread", "mean_quality", "mean_mfe_mae_ratio"])
    g = df.groupby(group_cols, dropna=False).agg(
        rows=("event_id", "count"),
        expectancy=("expectancy_score", "mean"),
        positive_rate=("positive_after_costs", "mean"),
        mean_mae=("mae_ticks", "mean"),
        median_spread=("entry_spread_ticks", "median"),
        mean_quality=("continuation_quality_score", "mean"),
        mean_mfe_mae_ratio=("mfe_mae_ratio", "mean"),
        entry_candidate_shadow_rate=("entry_readiness_state", lambda s: float((s == "ENTRY_CANDIDATE_SHADOW").mean()) if len(s) else 0.0),
        watch_entry_rate=("entry_readiness_state", lambda s: float((s == "WATCH_ENTRY").mean()) if len(s) else 0.0),
    ).reset_index()
    for c in g.select_dtypes(include=["float64", "float32"]).columns:
        g[c] = g[c].round(4)
    return g


def _confidence(rows: int, expectancy: float) -> str:
    if rows >= 500 and expectancy > 0:
        return "HIGH"
    if rows >= 100 and expectancy > 0:
        return "MEDIUM"
    if rows >= 30:
        return "LOW"
    return "VERY_LOW"


def _drift_rating(decay: float, mae_drift: float, spread_drift: float, quality_drift: float, forward_rows: int) -> str:
    if forward_rows < 30:
        return "INSUFFICIENT_FORWARD_SAMPLE"
    if decay <= 0.15 and mae_drift <= 1 and spread_drift <= 1 and quality_drift >= -10:
        return "STABLE"
    if decay <= 0.35 and quality_drift >= -20:
        return "WATCH_DRIFT"
    return "UNSTABLE"


def _family_summary(dataset: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows = []
    detail = []
    for family in TARGET_FAMILIES:
        fam = dataset.loc[dataset["family"] == family].copy()
        disc = fam.loc[fam["split"] == "discovery"]
        fwd = fam.loc[fam["split"] == "forward"]
        d_exp = float(disc["expectancy_score"].mean()) if len(disc) else 0.0
        f_exp = float(fwd["expectancy_score"].mean()) if len(fwd) else 0.0
        decay = (d_exp - f_exp) / abs(d_exp) if d_exp else 0.0
        mae_drift = (float(fwd["mae_ticks"].mean()) if len(fwd) else 0.0) - (float(disc["mae_ticks"].mean()) if len(disc) else 0.0)
        spread_drift = (float(fwd["entry_spread_ticks"].median()) if len(fwd) else 0.0) - (float(disc["entry_spread_ticks"].median()) if len(disc) else 0.0)
        quality_drift = (float(fwd["continuation_quality_score"].mean()) if len(fwd) else 0.0) - (float(disc["continuation_quality_score"].mean()) if len(disc) else 0.0)
        rating = _drift_rating(decay, mae_drift, spread_drift, quality_drift, len(fwd))
        rec = _retention_recommendation(family, len(disc), len(fwd), d_exp, f_exp, decay, rating)
        rows.append({
            "family": family,
            "discovery_rows": int(len(disc)),
            "forward_rows": int(len(fwd)),
            "discovery_expectancy": round(d_exp, 4),
            "forward_expectancy": round(f_exp, 4),
            "expectancy_decay": round(decay, 4),
            "discovery_positive_rate": round(float((disc["expectancy_score"] > 0).mean()) if len(disc) else 0.0, 4),
            "forward_positive_rate": round(float((fwd["expectancy_score"] > 0).mean()) if len(fwd) else 0.0, 4),
            "mae_drift": round(mae_drift, 4),
            "spread_drift": round(spread_drift, 4),
            "continuation_quality_drift": round(quality_drift, 4),
            "forward_validation_confidence": _confidence(len(fwd), f_exp),
            "stability_rating": rating,
            "retention_recommendation": rec[0],
            "recommended_next_action": rec[1],
        })
        if not fam.empty:
            detail.append(fam.copy())

    summary = pd.DataFrame(rows)
    fam_detail = pd.concat(detail, ignore_index=True) if detail else dataset.head(0).copy()
    drift = summary[["family", "expectancy_decay", "mae_drift", "spread_drift", "continuation_quality_drift", "stability_rating"]].copy()
    rankings = summary.sort_values(["stability_rating", "forward_expectancy", "forward_rows"], ascending=[True, False, False]).copy()
    return summary, fam_detail, drift, rankings


def _retention_recommendation(family: str, d_rows: int, f_rows: int, d_exp: float, f_exp: float, decay: float, rating: str) -> Tuple[str, str]:
    if f_rows < 30:
        return "NEEDS_MORE_FORWARD_DATA", "Collect more forward rows before changing classification status."
    if rating == "STABLE" and f_exp > 0 and family == "LOW_MAE_CONTINUATION":
        return "PROMOTE_WATCH_TO_CORE_CANDIDATE", "Forward stability supports testing promotion from watch to core candidate."
    if rating == "STABLE" and f_exp > 0:
        return "RETAIN_CORE", "Retain current family status and continue forward validation."
    if rating == "WATCH_DRIFT" and f_exp > 0:
        return "RETAIN_WATCH", "Positive but drift is visible; keep watch classification."
    if f_exp <= 0:
        return "REJECT_AS_UNSTABLE", "Forward expectancy is non-positive."
    return "DEMOTE_TO_PROVISIONAL", "Forward drift is too high for confident retention."


def _holdout(dataset: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    group = _agg(dataset, ["split"])
    detail = dataset.copy()
    disc = dataset.loc[dataset["split"] == "discovery"]
    fwd = dataset.loc[dataset["split"] == "forward"]

    d_exp = float(disc["expectancy_score"].mean()) if len(disc) else 0.0
    f_exp = float(fwd["expectancy_score"].mean()) if len(fwd) else 0.0
    decay = (d_exp - f_exp) / abs(d_exp) if d_exp else 0.0

    decay_report = pd.DataFrame([{
        "split_method": "latest_30_percent_forward_split",
        "discovery_rows": int(len(disc)),
        "forward_rows": int(len(fwd)),
        "discovery_expectancy": round(d_exp, 4),
        "forward_expectancy": round(f_exp, 4),
        "expectancy_decay": round(decay, 4),
        "mae_drift": round((float(fwd["mae_ticks"].mean()) if len(fwd) else 0.0) - (float(disc["mae_ticks"].mean()) if len(disc) else 0.0), 4),
        "spread_drift": round((float(fwd["entry_spread_ticks"].median()) if len(fwd) else 0.0) - (float(disc["entry_spread_ticks"].median()) if len(disc) else 0.0), 4),
        "continuation_quality_drift": round((float(fwd["continuation_quality_score"].mean()) if len(fwd) else 0.0) - (float(disc["continuation_quality_score"].mean()) if len(disc) else 0.0), 4),
    }])

    confidence = pd.DataFrame([{
        "forward_rows": int(len(fwd)),
        "sample_size_warning": "LOW_FORWARD_SAMPLE" if len(fwd) < 100 else "USABLE_FORWARD_SAMPLE",
        "forward_validation_confidence": _confidence(len(fwd), f_exp),
        "notes": "Deterministic latest-slice validation; not a substitute for true future data.",
    }])
    return group, detail, decay_report, confidence


def _region_regime(dataset: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    region = _agg(dataset, ["region"])
    regime = _agg(dataset, ["combined_regime"])
    fam_region = _agg(dataset, ["family", "region"])
    fam_regime = _agg(dataset, ["family", "combined_regime"])

    failures = pd.concat([
        fam_region.loc[(fam_region["expectancy"] <= 0) | (fam_region["mean_mae"] > 4) | (fam_region["median_spread"] > 4)].assign(failure_scope="REGION"),
        fam_regime.loc[(fam_regime["expectancy"] <= 0) | (fam_regime["mean_mae"] > 4) | (fam_regime["median_spread"] > 4)].assign(failure_scope="REGIME"),
    ], ignore_index=True)
    if failures.empty:
        failures = pd.DataFrame([{
            "family": "NONE",
            "failure_scope": "NONE",
            "rows": 0,
            "expectancy": 0,
            "mean_mae": 0,
            "median_spread": 0,
            "warning": "NO_CLEAR_REGION_OR_REGIME_FAILURE_DETECTED",
        }])
    else:
        failures["warning"] = failures.apply(lambda r: "EXPECTANCY_OR_FRICTION_FAILURE", axis=1)
    return region, regime, fam_region, fam_regime, failures


def _shadow_log(dataset: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    fwd = dataset.loc[dataset["split"] == "forward"].copy()
    if fwd.empty:
        fwd = dataset.tail(max(1, int(len(dataset)*0.1))).copy()
        fwd["split"] = "forward"

    fwd["forward_shadow_state"] = fwd.apply(_shadow_state, axis=1)
    summary = fwd.groupby(["forward_shadow_state", "family"], dropna=False).agg(
        rows=("event_id", "count"),
        expectancy=("expectancy_score", "mean"),
        mean_mae=("mae_ticks", "mean"),
        median_spread=("entry_spread_ticks", "median"),
        mean_quality=("continuation_quality_score", "mean"),
    ).reset_index()
    for c in summary.select_dtypes(include=["float64", "float32"]).columns:
        summary[c] = summary[c].round(4)

    near = fwd.loc[fwd["forward_shadow_state"].isin(["FORWARD_NEAR_MISS", "FORWARD_UNSTABLE"])].copy()
    if near.empty:
        near = fwd.tail(1).copy()
        near["near_miss_reason"] = "NO_NEAR_MISS_DETECTED"
    else:
        near["near_miss_reason"] = near.apply(_near_miss_reason, axis=1)
    return fwd, summary, near


def _shadow_state(row: pd.Series) -> str:
    family = row["family"]
    exp = row["expectancy_score"]
    spread = row["entry_spread_ticks"]
    mae = row["mae_ticks"]
    quality = row["continuation_quality_score"]

    if family == "TIGHT_SPREAD_PERSISTENCE" and exp > 0 and spread <= 2 and mae <= 2 and quality >= 75:
        return "FORWARD_CORE_MATCH"
    if family in {"LOW_MAE_CONTINUATION", "QUIET_ACCUMULATION", "MFE_DOMINANT_CONTINUATION"} and exp > 0 and mae <= 3 and quality >= 70:
        return "FORWARD_WATCH_MATCH"
    if exp > 0 and spread <= 4 and mae <= 4 and quality >= 60:
        return "FORWARD_NEAR_MISS"
    if exp <= 0 or mae > 5 or spread > 5:
        return "FORWARD_REJECT"
    return "FORWARD_UNSTABLE"


def _near_miss_reason(row: pd.Series) -> str:
    reasons = []
    if row["entry_spread_ticks"] > 2:
        reasons.append("SPREAD_ABOVE_CORE")
    if row["mae_ticks"] > 2:
        reasons.append("MAE_ABOVE_CORE")
    if row["continuation_quality_score"] < 75:
        reasons.append("QUALITY_BELOW_CORE")
    if row["expectancy_score"] <= 0:
        reasons.append("NON_POSITIVE_EXPECTANCY")
    return "|".join(reasons) if reasons else "NEAR_CORE_BUT_NOT_CORE"


def _go_no_go(family_summary: pd.DataFrame, holdout_decay: pd.DataFrame) -> Dict[str, object]:
    stable_positive = family_summary.loc[
        (family_summary["forward_expectancy"] > 0)
        & (family_summary["stability_rating"].isin(["STABLE", "WATCH_DRIFT"]))
        & (family_summary["forward_rows"] >= 30)
    ].copy()

    if not stable_positive.empty:
        decision = "RESEARCH_CONTINUE_FORWARD_STABLE"
        reason = "At least one structural family remains positive and acceptably stable in forward-like validation."
    else:
        decision = "RESEARCH_CONTINUE_NEEDS_MORE_FORWARD_DATA"
        reason = "Forward-like validation did not yet produce robust stable-positive family evidence."

    best = stable_positive.sort_values(["forward_expectancy", "forward_rows"], ascending=False).head(1)
    return {
        "decision": decision,
        "reason": reason,
        "best_forward_family": best.iloc[0].to_dict() if not best.empty else {},
        "holdout_decay": holdout_decay.iloc[0].to_dict() if not holdout_decay.empty else {},
        "research_only": True,
        "calls_betfair_api": False,
        "places_orders": False,
        "modifies_database": False,
    }


def run(output_dir: Path = EXPORT_DIR) -> Dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)

    input_meta: Dict[str, object] = {}
    inputs: Dict[str, pd.DataFrame] = {}
    for name, path in INPUT_PATHS.items():
        df, meta = _safe_read_csv(path, max_rows=100000)
        inputs[name] = df
        input_meta[name] = meta

    dataset, dataset_meta = _prepare_dataset(inputs)

    holdout_summary, holdout_detail, decay_report, confidence_report = _holdout(dataset)
    family_summary, family_detail, drift_report, stability_rankings = _family_summary(dataset)
    region_summary, regime_summary, family_region, family_regime, regime_failures = _region_regime(dataset)
    shadow_log, shadow_summary, near_miss = _shadow_log(dataset)

    recommendations = family_summary[[
        "family", "discovery_rows", "forward_rows", "discovery_expectancy", "forward_expectancy",
        "expectancy_decay", "mae_drift", "spread_drift", "continuation_quality_drift",
        "forward_validation_confidence", "stability_rating", "retention_recommendation",
        "recommended_next_action",
    ]].copy()

    demotions = recommendations.loc[
        recommendations["retention_recommendation"].isin(["DEMOTE_TO_PROVISIONAL", "REJECT_AS_UNSTABLE", "NEEDS_MORE_FORWARD_DATA"])
    ].copy()
    if demotions.empty:
        demotions = recommendations.tail(1).copy()
        demotions["demotion_warning"] = "NO_EXPLICIT_DEMOTION_DETECTED"
    else:
        demotions["demotion_warning"] = "FORWARD_STABILITY_CONCERN"

    go_no_go = _go_no_go(family_summary, decay_report)

    exports = {
        "forward_holdout_summary_v19_1.csv": holdout_summary,
        "forward_holdout_detail_v19_1.csv": holdout_detail,
        "forward_expectancy_decay_report_v19_1.csv": decay_report,
        "forward_sample_confidence_report_v19_1.csv": confidence_report,
        "family_forward_stability_summary_v19_1.csv": family_summary,
        "family_forward_stability_detail_v19_1.csv": family_detail,
        "family_drift_warning_report_v19_1.csv": drift_report,
        "family_stability_rankings_v19_1.csv": stability_rankings,
        "region_stability_summary_v19_1.csv": region_summary,
        "market_regime_stability_summary_v19_1.csv": regime_summary,
        "family_by_region_matrix_v19_1.csv": family_region,
        "family_by_regime_matrix_v19_1.csv": family_regime,
        "regime_failure_warning_report_v19_1.csv": regime_failures,
        "family_promotion_retention_recommendations_v19_1.csv": recommendations,
        "family_demotion_warning_report_v19_1.csv": demotions,
        "forward_shadow_candidate_log_v19_1.csv": shadow_log,
        "forward_shadow_candidate_summary_v19_1.csv": shadow_summary,
        "forward_shadow_near_miss_report_v19_1.csv": near_miss,
    }

    for filename, df in exports.items():
        df.to_csv(output_dir / filename, index=False)

    model_summary = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": _now(),
        "rows_scored": int(len(dataset)),
        "family_count": int(dataset["family"].nunique()),
        "forward_rows": int((dataset["split"] == "forward").sum()),
        "go_no_go_decision": go_no_go.get("decision"),
        "primary_question": "Do discovered structural edge families remain stable under forward-like validation?",
        "research_only": True,
    }

    status = {
        "tool": TOOL_NAME,
        "generated_utc": _now(),
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "phase": "FORWARD_STABILITY_VALIDATION",
        "enabled": True,
        "rows_scored": int(len(dataset)),
        "dataset": dataset_meta,
        "inputs": input_meta,
        "outputs": {k: str(output_dir / k) for k in exports.keys()},
        "json_outputs": {
            "status_json": str(output_dir / "forward_stability_status_v19_1.json"),
            "model_summary_json": str(output_dir / "forward_stability_model_summary_v19_1.json"),
            "go_no_go_json": str(output_dir / "forward_validation_go_no_go_v19_1.json"),
        },
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "opens_paper_trades": False,
            "modifies_database_schema": False,
            "modifies_database_rows": False,
            "research_only": True,
            "forward_classifications_are_research_only": True,
        },
    }

    with open(output_dir / "forward_stability_status_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    with open(output_dir / "forward_stability_model_summary_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(model_summary, f, indent=2)
    with open(output_dir / "forward_validation_go_no_go_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(go_no_go, f, indent=2)

    return status


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
