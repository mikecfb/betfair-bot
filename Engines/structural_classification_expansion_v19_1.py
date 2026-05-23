
"""
Structural Classification Expansion v19.1

Research-only additive analysis layer.

Purpose:
- decompose oversized UNCLASSIFIED_RESEARCH bucket
- identify hidden provisional behavioural subtypes
- validate subtype expectancy/friction profiles
- recommend provisional promotion/watch/rejection decisions
- audit existing archetype boundaries

This module:
- does not call Betfair API
- does not place orders
- does not open paper trades
- does not modify database rows or schema
- does not alter scanner, router, cadence, execution, or strategy config
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd


VERSION = "v19_1"
TOOL_NAME = "Structural Classification Expansion v19.1"
EXPORT_DIR = Path("Exports") / "StructuralClassificationExpansion_v19_1"

INPUT_PATHS = {
    "scale_frontier_detail": Path("Exports/SurvivableScaleExpansion_v19_1/scale_frontier_detail_v19_1.csv"),
    "scale_frontier_summary": Path("Exports/SurvivableScaleExpansion_v19_1/scale_frontier_summary_v19_1.csv"),
    "scale_aware_recommendations": Path("Exports/SurvivableScaleExpansion_v19_1/scale_aware_entry_recommendations_v19_1.csv"),
    "future_shadow_gate_candidates": Path("Exports/SurvivableScaleExpansion_v19_1/future_shadow_gate_candidates_v19_1.csv"),
    "continuation_quality": Path("Exports/ContinuationEntryOptimisation_v19_1/continuation_quality_scores_v19_1.csv"),
    "entry_readiness": Path("Exports/ContinuationEntryOptimisation_v19_1/entry_readiness_states_v19_1.csv"),
    "expectancy_events": Path("Exports/ExpectancyValidation_v19_1/expectancy_validation_events_v19_1.csv"),
    "friction_archetype": Path("Exports/ExecutionFriction_v19_1/archetype_execution_survivability_v19_1.csv"),
    "candidate_survivability": Path("Exports/CandidateSurvivability_v19_1/candidate_survivability_states_v19_1.csv"),
    "maturation_events": Path("Exports/SignalMaturation_v19_1/signal_maturation_transition_events_v19_1.csv"),
}

REQUIRED_EXPORTS = [
    "structural_classification_status_v19_1.json",
    "unclassified_decomposition_detail_v19_1.csv",
    "unclassified_decomposition_summary_v19_1.csv",
    "unclassified_positive_core_breakdown_v19_1.csv",
    "unclassified_noise_residue_breakdown_v19_1.csv",
    "sub_archetype_expectancy_summary_v19_1.csv",
    "sub_archetype_scale_quality_matrix_v19_1.csv",
    "sub_archetype_execution_friction_profile_v19_1.csv",
    "archetype_promotion_candidates_v19_1.csv",
    "archetype_promotion_recommendations_v19_1.csv",
    "archetype_rejection_reasons_v19_1.csv",
    "existing_archetype_boundary_audit_v19_1.csv",
    "archetype_absorption_candidates_v19_1.csv",
    "archetype_split_candidates_v19_1.csv",
    "archetype_boundary_risk_report_v19_1.csv",
    "classification_coverage_report_v19_1.csv",
    "positive_core_explanation_gain_v19_1.csv",
    "classification_stability_report_v19_1.csv",
    "structural_classification_model_summary_v19_1.json",
    "structural_classification_go_no_go_v19_1.json",
]

CORE_ARCHETYPES = {
    "CALM_PERSISTENCE",
    "ORDERLY_LIQUIDITY_ACCUMULATION",
    "COMPRESSION_LED_CONTINUATION",
    "LATE_ACCELERATION",
    "VOLATILE_FRAGMENT",
    "CHAOTIC_SPIKE",
    "POST_PEAK_DECAY",
    "FALSE_BREAKOUT",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_read_csv(path: Path, max_rows: Optional[int] = None) -> Tuple[pd.DataFrame, Dict[str, object]]:
    meta = {
        "path": str(path),
        "exists": path.exists(),
        "rows": 0,
        "loaded": False,
        "error": None,
    }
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


def _normalise_archetype(value: object) -> str:
    text = str(value).strip().upper() if value is not None else ""
    if not text or text in {"NAN", "NONE", "NULL"}:
        return "UNCLASSIFIED_RESEARCH"
    text = text.replace(" ", "_").replace("-", "_")
    if "UNCLASS" in text or text in {"UNKNOWN", "RESEARCH", "UNCLASSIFIED"}:
        return "UNCLASSIFIED_RESEARCH"
    if "CALM" in text or "PERSIST" in text:
        return "CALM_PERSISTENCE"
    if "ORDERLY" in text or "LIQUIDITY" in text:
        return "ORDERLY_LIQUIDITY_ACCUMULATION"
    if "COMPRESSION" in text or "COMPRESS" in text:
        return "COMPRESSION_LED_CONTINUATION"
    if "LATE" in text or "ACCEL" in text:
        return "LATE_ACCELERATION"
    if "VOLATILE" in text or "FRAGMENT" in text:
        return "VOLATILE_FRAGMENT"
    if "CHAOTIC" in text or "SPIKE" in text:
        return "CHAOTIC_SPIKE"
    if "DECAY" in text or "PEAK" in text:
        return "POST_PEAK_DECAY"
    if "FALSE" in text or "BREAK" in text:
        return "FALSE_BREAKOUT"
    return text if text else "UNCLASSIFIED_RESEARCH"


def _event_id(row: pd.Series, idx: int) -> str:
    raw = "|".join([
        str(row.get("event_id", "")),
        str(row.get("market_id", "")),
        str(row.get("selection_id", "")),
        str(idx),
        VERSION,
    ])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _prepare_dataset(inputs: Dict[str, pd.DataFrame]) -> Tuple[pd.DataFrame, Dict[str, object]]:
    source_name = "scale_frontier_detail"
    df = inputs.get("scale_frontier_detail", pd.DataFrame()).copy()

    if df.empty:
        for name in ["continuation_quality", "expectancy_events", "entry_readiness", "candidate_survivability", "maturation_events"]:
            if not inputs.get(name, pd.DataFrame()).empty:
                df = inputs[name].copy()
                source_name = name
                break

    if df.empty:
        source_name = "deterministic_fallback"
        df = pd.DataFrame([
            {"event_id": "fb1", "archetype": "UNCLASSIFIED_RESEARCH", "entry_spread_ticks": 1, "mae_ticks": 1, "mfe_ticks": 7, "expectancy_score": 1.1, "continuation_quality_score": 91, "minutes_to_off": 8, "liquidity_percentile": 0.82, "entry_readiness_state": "ENTRY_CANDIDATE_SHADOW", "gate_name": "STRICT_CORE"},
            {"event_id": "fb2", "archetype": "UNCLASSIFIED_RESEARCH", "entry_spread_ticks": 2, "mae_ticks": 2, "mfe_ticks": 5, "expectancy_score": 0.5, "continuation_quality_score": 78, "minutes_to_off": 12, "liquidity_percentile": 0.62, "entry_readiness_state": "WATCH_ENTRY", "gate_name": "CONTROLLED_EXTENSION"},
            {"event_id": "fb3", "archetype": "UNCLASSIFIED_RESEARCH", "entry_spread_ticks": 5, "mae_ticks": 6, "mfe_ticks": 1, "expectancy_score": -1.2, "continuation_quality_score": 32, "minutes_to_off": 25, "liquidity_percentile": 0.1, "entry_readiness_state": "ENTRY_TOO_EXPENSIVE", "gate_name": "FAILURE_BOUNDARY"},
            {"event_id": "fb4", "archetype": "CALM_PERSISTENCE", "entry_spread_ticks": 1, "mae_ticks": 1, "mfe_ticks": 6, "expectancy_score": 1.2, "continuation_quality_score": 89, "minutes_to_off": 7, "liquidity_percentile": 0.75, "entry_readiness_state": "ENTRY_CANDIDATE_SHADOW", "gate_name": "CALM_CORE"},
            {"event_id": "fb5", "archetype": "VOLATILE_FRAGMENT", "entry_spread_ticks": 5, "mae_ticks": 6, "mfe_ticks": 2, "expectancy_score": -0.9, "continuation_quality_score": 38, "minutes_to_off": 20, "liquidity_percentile": 0.2, "entry_readiness_state": "ENTRY_DECAYING", "gate_name": "FAILURE_BOUNDARY"},
        ])

    if len(df) > 75000:
        df = df.tail(75000).copy()

    out = pd.DataFrame(index=df.index)
    out["event_id"] = _string(df, ["event_id"], "")
    missing = out["event_id"].astype(str).str.len() == 0
    out.loc[missing, "event_id"] = [_event_id(df.iloc[i], i) for i in range(int(missing.sum()))]

    out["source"] = source_name
    out["archetype"] = _string(df, ["archetype", "behavioural_archetype", "trajectory_state", "maturation_stage", "state"], "UNCLASSIFIED_RESEARCH").map(_normalise_archetype)
    out["entry_spread_ticks"] = _numeric(df, ["entry_spread_ticks", "spread_ticks", "spread", "median_spread_ticks"], 4.0)
    out["mae_ticks"] = _numeric(df, ["mae_ticks", "max_adverse_ticks_after_signal", "mean_mae_ticks"], 3.0).abs()
    out["mfe_ticks"] = _numeric(df, ["mfe_ticks", "max_favourable_ticks_after_signal", "mfe"], 0.0).abs()
    out["expectancy_score"] = _numeric(df, ["expectancy_score", "expectancy_after_costs", "mean_expectancy", "net_expectancy_ticks"], 0.0)
    out["continuation_quality_score"] = _numeric(df, ["continuation_quality_score", "mean_continuation_quality"], 50.0)
    out["minutes_to_off"] = _numeric(df, ["minutes_to_off", "minutes_to_start", "time_to_off_minutes"], 999.0)
    out["liquidity_percentile"] = _numeric(df, ["liquidity_percentile"], 0.5).clip(0, 1)
    out["entry_readiness_state"] = _string(df, ["entry_readiness_state", "readiness_state"], "NOT_READY")
    out["gate_name"] = _string(df, ["gate_name"], "")
    out["mfe_mae_ratio"] = (out["mfe_ticks"] + 0.001) / (out["mae_ticks"] + 0.001)
    out["is_unclassified"] = out["archetype"].eq("UNCLASSIFIED_RESEARCH")
    out["is_positive_core"] = (out["expectancy_score"] > 0) & (out["entry_spread_ticks"] <= 3) & (out["mae_ticks"] <= 3) & (out["continuation_quality_score"] >= 70)

    meta = {
        "selected_source": source_name,
        "rows": int(len(out)),
        "columns": list(out.columns),
    }
    return out.reset_index(drop=True), meta


def _subtype(row: pd.Series) -> str:
    spread = row["entry_spread_ticks"]
    mae = row["mae_ticks"]
    ratio = row["mfe_mae_ratio"]
    quality = row["continuation_quality_score"]
    liq = row["liquidity_percentile"]
    mins = row["minutes_to_off"]
    exp = row["expectancy_score"]
    state = str(row["entry_readiness_state"])

    if exp <= 0 and (spread > 4 or mae > 5 or quality < 45):
        return "UNKNOWN_NOISE_RESIDUE"
    if spread <= 2 and quality >= 80 and mae <= 3:
        return "TIGHT_SPREAD_PERSISTENCE"
    if mae <= 2 and quality >= 70:
        return "LOW_MAE_CONTINUATION"
    if ratio >= 2.5 and exp > 0:
        return "MFE_DOMINANT_CONTINUATION"
    if liq >= 0.70 and quality >= 70 and exp > 0:
        return "QUIET_ACCUMULATION"
    if spread <= 2 and mae <= 4 and exp > 0:
        return "SPREAD_LED_STRUCTURE"
    if quality >= 75 and state in {"WATCH_ENTRY", "ENTRY_CANDIDATE_SHADOW"}:
        return "QUALITY_WITHOUT_LABEL"
    if 0 <= mins <= 10 and spread <= 3 and quality >= 65:
        return "LATE_STABLE_COMPRESSION"
    if quality >= 65 and exp > 0:
        return "LATENT_CALM_PRESSURE"
    if exp > 0:
        return "UNKNOWN_POSITIVE_CORE"
    return "UNKNOWN_NOISE_RESIDUE"


def _severity(rate: float) -> str:
    if rate < 0.01:
        return "SEVERE_DELETION_OVERFIT_RISK"
    if rate < 0.05:
        return "LOW_SAMPLE_WARNING"
    if rate < 0.15:
        return "MODERATE_SAMPLE_WARNING"
    return "USABLE_SAMPLE"


def _overfit(rows: int) -> str:
    if rows < 50:
        return "HIGH"
    if rows < 250:
        return "MEDIUM"
    return "LOW"


def _scale_rating(expectancy: float, rate: float, mae: float, spread: float) -> str:
    if expectancy > 0 and rate >= 0.05 and mae <= 3 and spread <= 3:
        return "SCALABLE_POSITIVE_STRUCTURE"
    if expectancy > 0 and mae <= 3 and spread <= 3:
        return "NARROW_POSITIVE_STRUCTURE"
    if expectancy > 0:
        return "POSITIVE_BUT_FRICTION_RISK"
    if expectancy <= 0 and (mae > 5 or spread > 4):
        return "NOISE_OR_EXECUTION_REJECT"
    return "WATCH_ONLY_UNPROVEN"


def _confidence(rows: int, expectancy: float, rate: float) -> str:
    if rows >= 500 and expectancy > 0 and rate >= 0.05:
        return "HIGH"
    if rows >= 100 and expectancy > 0:
        return "MEDIUM"
    if rows >= 50:
        return "LOW"
    return "VERY_LOW"


def _agg(df: pd.DataFrame, group_cols: List[str], base_rows: int) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=group_cols + [
            "rows", "survival_rate", "expectancy_after_costs", "positive_after_costs_rate",
            "mean_mae_ticks", "median_spread_ticks", "mean_continuation_quality", "mean_mfe_mae_ratio",
            "entry_candidate_shadow_rate", "watch_entry_rate", "scale_quality_rating", "overfit_warning",
            "classification_confidence"
        ])

    grouped = df.groupby(group_cols, dropna=False).agg(
        rows=("event_id", "count"),
        expectancy_after_costs=("expectancy_score", "mean"),
        positive_after_costs_rate=("expectancy_score", lambda s: float((s > 0).mean()) if len(s) else 0.0),
        mean_mae_ticks=("mae_ticks", "mean"),
        median_spread_ticks=("entry_spread_ticks", "median"),
        mean_continuation_quality=("continuation_quality_score", "mean"),
        mean_mfe_mae_ratio=("mfe_mae_ratio", "mean"),
        entry_candidate_shadow_rate=("entry_readiness_state", lambda s: float((s == "ENTRY_CANDIDATE_SHADOW").mean()) if len(s) else 0.0),
        watch_entry_rate=("entry_readiness_state", lambda s: float((s == "WATCH_ENTRY").mean()) if len(s) else 0.0),
    ).reset_index()

    grouped["survival_rate"] = grouped["rows"] / max(base_rows, 1)
    grouped["scale_quality_rating"] = grouped.apply(
        lambda r: _scale_rating(r["expectancy_after_costs"], r["survival_rate"], r["mean_mae_ticks"], r["median_spread_ticks"]),
        axis=1,
    )
    grouped["overfit_warning"] = grouped["rows"].map(_overfit)
    grouped["classification_confidence"] = grouped.apply(
        lambda r: _confidence(int(r["rows"]), float(r["expectancy_after_costs"]), float(r["survival_rate"])),
        axis=1,
    )

    for col in grouped.select_dtypes(include=["float64", "float32"]).columns:
        grouped[col] = grouped[col].round(4)
    return grouped.sort_values(["expectancy_after_costs", "rows"], ascending=False)


def _promotion(row: pd.Series) -> Tuple[str, str, str]:
    rows = int(row["rows"])
    exp = float(row["expectancy_after_costs"])
    mae = float(row["mean_mae_ticks"])
    spread = float(row["median_spread_ticks"])
    quality = float(row["mean_continuation_quality"])
    subtype = str(row["provisional_sub_archetype"])

    if rows < 50:
        return "INSUFFICIENT_SAMPLE", "Tiny sample cannot be trusted", "Collect more forward telemetry"
    if exp <= 0:
        return "REJECT_AS_NOISE", "Negative expectancy after costs", "Keep excluded unless future data changes"
    if rows >= 500 and exp > 0 and mae <= 3 and spread <= 3 and quality >= 70:
        if subtype in {"TIGHT_SPREAD_PERSISTENCE", "LOW_MAE_CONTINUATION", "QUIET_ACCUMULATION", "MFE_DOMINANT_CONTINUATION"}:
            return "PROMOTE_TO_CORE_ARCHETYPE", "Positive scalable subtype with controlled friction", "Forward validate as candidate core archetype"
        return "PROMOTE_TO_WATCH_ARCHETYPE", "Positive scalable subtype but needs boundary validation", "Run shadow tracking"
    if rows >= 100 and exp > 0:
        return "PROMOTE_TO_WATCH_ARCHETYPE", "Positive but not yet robust enough for core", "Collect larger forward sample"
    return "KEEP_AS_PROVISIONAL", "Positive but sample/friction evidence remains limited", "Keep provisional and monitor"


def _build_decomposition(dataset: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    unclassified = dataset.loc[dataset["is_unclassified"]].copy()
    if unclassified.empty:
        # Keep files populated for validation, while clearly marking no available decomposition.
        unclassified = dataset.head(1).copy()
        unclassified["archetype"] = "UNCLASSIFIED_RESEARCH"
        unclassified["is_unclassified"] = True

    unclassified["provisional_sub_archetype"] = unclassified.apply(_subtype, axis=1)
    unclassified["classification_basis"] = unclassified.apply(_basis, axis=1)
    unclassified["classification_is_provisional"] = True

    summary = _agg(unclassified, ["provisional_sub_archetype"], len(dataset))
    positive = summary.loc[summary["expectancy_after_costs"] > 0].copy()
    if positive.empty:
        positive = summary.head(1).copy()
    noise = summary.loc[summary["provisional_sub_archetype"].eq("UNKNOWN_NOISE_RESIDUE") | (summary["expectancy_after_costs"] <= 0)].copy()
    if noise.empty:
        noise = summary.tail(1).copy()
    return unclassified, summary, positive, noise


def _basis(row: pd.Series) -> str:
    parts = []
    if row["entry_spread_ticks"] <= 2:
        parts.append("tight_spread")
    if row["mae_ticks"] <= 2:
        parts.append("low_mae")
    if row["mfe_mae_ratio"] >= 2:
        parts.append("mfe_dominant")
    if row["continuation_quality_score"] >= 75:
        parts.append("high_quality")
    if row["liquidity_percentile"] >= 0.7:
        parts.append("liquidity_supported")
    if row["expectancy_score"] > 0:
        parts.append("positive_expectancy")
    if not parts:
        parts.append("weak_or_noise")
    return "|".join(parts)


def _promotion_outputs(summary: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    rows = []
    for _, row in summary.iterrows():
        decision, reason, action = _promotion(row)
        record = row.to_dict()
        record.update({
            "promotion_decision": decision,
            "promotion_reason": reason,
            "next_validation_action": action,
        })
        rows.append(record)
    candidates = pd.DataFrame(rows)
    recommendations = candidates.loc[candidates["promotion_decision"].isin(["PROMOTE_TO_CORE_ARCHETYPE", "PROMOTE_TO_WATCH_ARCHETYPE", "KEEP_AS_PROVISIONAL"])].copy()
    if recommendations.empty and not candidates.empty:
        recommendations = candidates.head(1).copy()
    rejections = candidates.loc[candidates["promotion_decision"].isin(["REJECT_AS_NOISE", "INSUFFICIENT_SAMPLE"])].copy()
    if rejections.empty and not candidates.empty:
        rejections = candidates.tail(1).copy()
    return candidates, recommendations, rejections


def _boundary_audit(dataset: pd.DataFrame, decomp_summary: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    classified = dataset.loc[~dataset["is_unclassified"]].copy()
    audit = _agg(classified if not classified.empty else dataset, ["archetype"], len(dataset))

    absorb_rows = []
    for _, row in decomp_summary.iterrows():
        subtype = str(row["provisional_sub_archetype"])
        target = "KEEP_PROVISIONAL"
        reason = "No clear existing archetype absorption"
        if subtype in {"TIGHT_SPREAD_PERSISTENCE", "LATENT_CALM_PRESSURE", "LOW_MAE_CONTINUATION"}:
            target = "CALM_PERSISTENCE"
            reason = "Low friction, high quality calm continuation characteristics"
        elif subtype in {"QUIET_ACCUMULATION"}:
            target = "ORDERLY_LIQUIDITY_ACCUMULATION"
            reason = "Liquidity-supported positive continuation"
        elif subtype in {"SPREAD_LED_STRUCTURE", "LATE_STABLE_COMPRESSION"}:
            target = "COMPRESSION_LED_CONTINUATION"
            reason = "Spread-led continuation or compression profile"
        elif subtype in {"UNKNOWN_NOISE_RESIDUE"}:
            target = "NO_ABSORPTION"
            reason = "Noise residue or execution rejection profile"

        record = row.to_dict()
        record.update({"suggested_absorption_target": target, "absorption_reason": reason})
        absorb_rows.append(record)

    absorption = pd.DataFrame(absorb_rows)

    split = pd.DataFrame([
        {
            "archetype": "LATE_ACCELERATION",
            "split_candidate": "LATE_STABLE_COMPRESSION_vs_LATE_CHAOTIC_ACCELERATION",
            "reason": "Late acceleration should separate stable compression from chaotic late movement.",
            "risk": "Medium until larger forward sample exists",
        },
        {
            "archetype": "UNCLASSIFIED_RESEARCH",
            "split_candidate": "positive_core_vs_noise_residue",
            "reason": "Unclassified contains both scalable continuation and noise residue.",
            "risk": "High if promoted without forward validation",
        },
    ])

    risk = pd.DataFrame([
        {
            "risk_area": "CALM_PERSISTENCE_boundary_expansion",
            "risk": "May absorb too much unclassified positive structure and dilute meaning.",
            "mitigation": "Only absorb subtypes with low MAE, tight spread, high continuation quality.",
        },
        {
            "risk_area": "ORDERLY_LIQUIDITY_ACCUMULATION_expansion",
            "risk": "Liquidity alone may be mistaken for tradeable persistence.",
            "mitigation": "Require positive expectancy and controlled MAE.",
        },
        {
            "risk_area": "VOLATILE_FRAGMENT_exclusion",
            "risk": "Rare high-quality volatile exceptions may be missed.",
            "mitigation": "Allow only exceptional spread<=2 mae<=2 quality>=85 watch-only tracking.",
        },
    ])
    return audit, absorption, split, risk


def _coverage(dataset: pd.DataFrame, decomp_detail: pd.DataFrame, decomp_summary: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    total = max(len(dataset), 1)
    unclassified_count = int(dataset["is_unclassified"].sum())
    classified_count = total - unclassified_count
    positive_unclassified = int(((dataset["is_unclassified"]) & (dataset["expectancy_score"] > 0)).sum())
    positive_total = int((dataset["expectancy_score"] > 0).sum())

    explained_positive = int((decomp_detail["provisional_sub_archetype"] != "UNKNOWN_NOISE_RESIDUE").sum())
    positive_core_explained = int(((decomp_detail["expectancy_score"] > 0) & (decomp_detail["provisional_sub_archetype"] != "UNKNOWN_NOISE_RESIDUE")).sum())

    coverage = pd.DataFrame([
        {
            "metric": "total_rows",
            "value": total,
            "notes": "All analysed rows",
        },
        {
            "metric": "classified_rows_before",
            "value": classified_count,
            "notes": "Rows not marked UNCLASSIFIED_RESEARCH before decomposition",
        },
        {
            "metric": "unclassified_rows_before",
            "value": unclassified_count,
            "notes": "Rows marked UNCLASSIFIED_RESEARCH before decomposition",
        },
        {
            "metric": "classified_percentage_before",
            "value": round(classified_count / total, 4),
            "notes": "Pre-decomposition classification coverage",
        },
        {
            "metric": "unclassified_percentage_before",
            "value": round(unclassified_count / total, 4),
            "notes": "Pre-decomposition unclassified share",
        },
        {
            "metric": "positive_unclassified_rows",
            "value": positive_unclassified,
            "notes": "Positive expectancy rows hidden inside unclassified",
        },
        {
            "metric": "positive_unclassified_share_of_all_positive",
            "value": round(positive_unclassified / max(positive_total, 1), 4),
            "notes": "How much positive structure was hidden in unclassified",
        },
        {
            "metric": "positive_core_explained_after_decomposition",
            "value": positive_core_explained,
            "notes": "Positive unclassified rows assigned to non-noise provisional subtypes",
        },
    ])

    gain = pd.DataFrame([
        {
            "positive_total_rows": positive_total,
            "positive_unclassified_rows": positive_unclassified,
            "positive_core_explained_after_decomposition": positive_core_explained,
            "explanation_gain_rate": round(positive_core_explained / max(positive_unclassified, 1), 4),
            "classification_warning": "PROVISIONAL_RULE_BASED_NOT_EXECUTION_GATE",
        }
    ])

    stability = decomp_summary.copy()
    stability["stability_warning"] = stability.apply(
        lambda r: "LOW_SAMPLE" if r["rows"] < 100 else ("NEGATIVE_OR_NOISE" if r["expectancy_after_costs"] <= 0 else "STABLE_ENOUGH_FOR_FORWARD_TEST"),
        axis=1,
    )
    return coverage, gain, stability


def _go_no_go(summary: pd.DataFrame, coverage: pd.DataFrame) -> Dict[str, object]:
    core_candidates = summary.loc[
        (summary["expectancy_after_costs"] > 0)
        & (summary["rows"] >= 100)
        & (summary["mean_mae_ticks"] <= 3)
        & (summary["median_spread_ticks"] <= 3)
    ].copy()

    if not core_candidates.empty:
        decision = "RESEARCH_CONTINUE_CLASSIFICATION_PROMISING"
        reason = "Unclassified bucket contains positive provisional subtypes with usable sample and controlled friction."
    else:
        decision = "RESEARCH_CONTINUE_PROVISIONAL_ONLY"
        reason = "Decomposition produced provisional structure but no robust promotion candidate yet."

    best = core_candidates.sort_values(["expectancy_after_costs", "rows"], ascending=False).head(1)
    best_dict = best.iloc[0].to_dict() if not best.empty else {}

    return {
        "decision": decision,
        "reason": reason,
        "best_provisional_subtype": best_dict,
        "provisional_not_execution_gate": True,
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
        df, meta = _safe_read_csv(path, max_rows=75000)
        inputs[name] = df
        input_meta[name] = meta

    dataset, dataset_meta = _prepare_dataset(inputs)

    detail, decomp_summary, positive_breakdown, noise_breakdown = _build_decomposition(dataset)
    sub_expectancy = decomp_summary.copy()
    sub_matrix = decomp_summary[[
        "provisional_sub_archetype", "rows", "survival_rate", "expectancy_after_costs",
        "positive_after_costs_rate", "mean_mae_ticks", "median_spread_ticks",
        "mean_continuation_quality", "scale_quality_rating", "overfit_warning",
        "classification_confidence",
    ]].copy()
    friction_profile = decomp_summary[[
        "provisional_sub_archetype", "rows", "mean_mae_ticks", "median_spread_ticks",
        "mean_mfe_mae_ratio", "entry_candidate_shadow_rate", "watch_entry_rate",
    ]].copy()

    promo_candidates, promo_recs, rejection_reasons = _promotion_outputs(decomp_summary)
    boundary_audit, absorption, split, boundary_risk = _boundary_audit(dataset, decomp_summary)
    coverage, gain, stability = _coverage(dataset, detail, decomp_summary)
    go_no_go = _go_no_go(decomp_summary, coverage)

    exports = {
        "unclassified_decomposition_detail_v19_1.csv": detail,
        "unclassified_decomposition_summary_v19_1.csv": decomp_summary,
        "unclassified_positive_core_breakdown_v19_1.csv": positive_breakdown,
        "unclassified_noise_residue_breakdown_v19_1.csv": noise_breakdown,
        "sub_archetype_expectancy_summary_v19_1.csv": sub_expectancy,
        "sub_archetype_scale_quality_matrix_v19_1.csv": sub_matrix,
        "sub_archetype_execution_friction_profile_v19_1.csv": friction_profile,
        "archetype_promotion_candidates_v19_1.csv": promo_candidates,
        "archetype_promotion_recommendations_v19_1.csv": promo_recs,
        "archetype_rejection_reasons_v19_1.csv": rejection_reasons,
        "existing_archetype_boundary_audit_v19_1.csv": boundary_audit,
        "archetype_absorption_candidates_v19_1.csv": absorption,
        "archetype_split_candidates_v19_1.csv": split,
        "archetype_boundary_risk_report_v19_1.csv": boundary_risk,
        "classification_coverage_report_v19_1.csv": coverage,
        "positive_core_explanation_gain_v19_1.csv": gain,
        "classification_stability_report_v19_1.csv": stability,
    }

    for filename, df in exports.items():
        df.to_csv(output_dir / filename, index=False)

    model_summary = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": _now(),
        "rows_scored": int(len(dataset)),
        "unclassified_rows": int(dataset["is_unclassified"].sum()),
        "provisional_subtype_count": int(detail["provisional_sub_archetype"].nunique()),
        "promotion_candidate_count": int(len(promo_recs)),
        "go_no_go_decision": go_no_go.get("decision"),
        "primary_question": "What hidden behavioural families exist inside UNCLASSIFIED_RESEARCH?",
        "research_only": True,
    }

    status = {
        "tool": TOOL_NAME,
        "generated_utc": _now(),
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "phase": "STRUCTURAL_CLASSIFICATION_EXPANSION",
        "enabled": True,
        "rows_scored": int(len(dataset)),
        "dataset": dataset_meta,
        "inputs": input_meta,
        "outputs": {k: str(output_dir / k) for k in exports.keys()},
        "json_outputs": {
            "status_json": str(output_dir / "structural_classification_status_v19_1.json"),
            "model_summary_json": str(output_dir / "structural_classification_model_summary_v19_1.json"),
            "go_no_go_json": str(output_dir / "structural_classification_go_no_go_v19_1.json"),
        },
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "opens_paper_trades": False,
            "modifies_database_schema": False,
            "modifies_database_rows": False,
            "research_only": True,
            "classifications_are_provisional": True,
        },
    }

    with open(output_dir / "structural_classification_status_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    with open(output_dir / "structural_classification_model_summary_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(model_summary, f, indent=2)
    with open(output_dir / "structural_classification_go_no_go_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(go_no_go, f, indent=2)

    return status


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
