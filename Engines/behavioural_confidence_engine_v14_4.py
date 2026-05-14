from __future__ import annotations
"""
Betfair Research Platform v14.4
Behavioural Confidence Engine

Research-only upgrade. No live betting. No paper-trade creation.

Reads v14.3 behavioural replay outputs and produces confidence-ranked research layers:
- behavioural_confidence_detail_v14_4.csv
- behavioural_confidence_summary_v14_4.csv
- behavioural_confidence_time_window_v14_4.csv
- behavioural_confidence_regime_v14_4.csv
- behavioural_confidence_recommendations_v14_4.json
"""

import argparse
import json
import math
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_DETAIL = PROJECT_ROOT / "behavioural_archetype_replay_detail_v14_3.csv"
INPUT_SUMMARY = PROJECT_ROOT / "behavioural_archetype_replay_summary_v14_3.csv"
INPUT_TIME = PROJECT_ROOT / "behavioural_archetype_time_window_summary_v14_3.csv"
INPUT_REGIME = PROJECT_ROOT / "behavioural_market_regime_summary_v14_3.csv"

OUT_DETAIL = PROJECT_ROOT / "behavioural_confidence_detail_v14_4.csv"
OUT_SUMMARY = PROJECT_ROOT / "behavioural_confidence_summary_v14_4.csv"
OUT_TIME = PROJECT_ROOT / "behavioural_confidence_time_window_v14_4.csv"
OUT_REGIME = PROJECT_ROOT / "behavioural_confidence_regime_v14_4.csv"
OUT_JSON = PROJECT_ROOT / "behavioural_confidence_recommendations_v14_4.json"

SAFE_ARCHETYPE_DEFAULTS = {
    "clean_steam": 0.22,
    "ladder_grind": 0.14,
    "late_market_confidence": 0.12,
    "noisy_steam": 0.06,
    "unclassified_mixed_behaviour": -0.02,
    "weak_liquidity_drift": -0.10,
    "false_shortening": -0.16,
    "reversal_after_support": -0.22,
    "spoof_then_move": -0.25,
    "no_replay_data": -0.30,
    "replay_error": -0.50,
}

TIME_WINDOW_PRIORS = {
    "0-2m": -0.04,
    "2-5m": 0.04,
    "5-10m": 0.08,
    "10-20m": 0.12,
    "20-40m": 0.04,
    "40-60m": -0.04,
    "60m+": -0.08,
    "unknown": -0.10,
}

REGIME_PRIORS = {
    "HIGH_CONFIDENCE_STEAM_ENVIRONMENT": 0.16,
    "LATE_SMART_MONEY_ENVIRONMENT": 0.12,
    "MOMENTUM_FRIENDLY_ENVIRONMENT": 0.08,
    "MIXED_SIGNAL_ENVIRONMENT": 0.00,
    "CHAOTIC_LOW_SIGNAL_ENVIRONMENT": -0.20,
    "NO_REPLAY_DATA": -0.25,
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def clamp(value: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, value))


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        f = float(value)
        if math.isfinite(f):
            return f
    except Exception:
        pass
    return default


def load_csv(path: Path, required: bool = True) -> pd.DataFrame:
    if not path.exists():
        if required:
            raise FileNotFoundError(f"Required input missing: {path.name}")
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def normalise_rate(value: Any) -> float:
    return clamp(safe_float(value, 0.0), 0.0, 1.0)


def weighted_group_score(row: pd.Series) -> float:
    """Convert summary-style row into 0-100 confidence score."""
    tradable = normalise_rate(row.get("tradable_move_rate", 0))
    target = normalise_rate(row.get("reached_target_rate", 0))
    danger = normalise_rate(row.get("danger_move_rate", row.get("hit_stop_rate", 0)))
    stop = normalise_rate(row.get("hit_stop_rate", 0))
    persistence = normalise_rate(row.get("avg_persistence", 0))
    mfe = clamp(safe_float(row.get("avg_mfe_ticks", 0)) / 6.0, 0, 1)
    mae = clamp(safe_float(row.get("avg_mae_ticks", 0)) / 6.0, 0, 1)
    rows = safe_float(row.get("rows", 0), 0)
    sample_reliability = clamp(rows / 50.0, 0.15, 1.0)
    raw = (
        0.28 * tradable
        + 0.18 * target
        + 0.22 * persistence
        + 0.14 * mfe
        - 0.12 * danger
        - 0.08 * stop
        - 0.08 * mae
    )
    score = 100.0 * clamp((raw * sample_reliability) + (0.20 * (1 - sample_reliability)), 0, 1)
    return round(score, 2)


def build_lookup_scores(summary: pd.DataFrame, time_df: pd.DataFrame, regime_df: pd.DataFrame) -> tuple[Dict[str, float], Dict[tuple, float], Dict[tuple, float]]:
    archetype_scores: Dict[str, float] = {}
    if not summary.empty:
        for _, r in summary.iterrows():
            archetype_scores[str(r.get("behavioural_archetype", "unknown"))] = weighted_group_score(r)

    time_scores: Dict[tuple, float] = {}
    if not time_df.empty:
        for _, r in time_df.iterrows():
            key = (str(r.get("time_window", "unknown")), str(r.get("behavioural_archetype", "unknown")))
            time_scores[key] = weighted_group_score(r)

    regime_scores: Dict[tuple, float] = {}
    if not regime_df.empty:
        for _, r in regime_df.iterrows():
            key = (str(r.get("market_regime", "unknown")), str(r.get("behavioural_archetype", "unknown")))
            regime_scores[key] = weighted_group_score(r)
    return archetype_scores, time_scores, regime_scores


def row_confidence(row: pd.Series, archetype_scores: Dict[str, float], time_scores: Dict[tuple, float], regime_scores: Dict[tuple, float]) -> Dict[str, Any]:
    archetype = str(row.get("behavioural_archetype", "unknown"))
    time_window = str(row.get("time_window", "unknown"))
    regime = str(row.get("market_regime", "unknown"))

    base = 50.0
    base += SAFE_ARCHETYPE_DEFAULTS.get(archetype, -0.04) * 100
    base += TIME_WINDOW_PRIORS.get(time_window, -0.05) * 100
    base += REGIME_PRIORS.get(regime, -0.05) * 100

    persistence = normalise_rate(row.get("persistence_score", 0))
    mfe = clamp(safe_float(row.get("mfe_ticks", 0)) / 6.0, 0, 1)
    mae = clamp(safe_float(row.get("mae_ticks", 0)) / 6.0, 0, 1)
    spread = safe_float(row.get("spread_ticks", 99), 99)
    matched = safe_float(row.get("total_matched", 0), 0)
    post_count = safe_float(row.get("post_snapshot_count", 0), 0)

    base += (persistence - 0.35) * 26
    base += mfe * 12
    base -= mae * 14
    if spread <= 2:
        base += 6
    elif spread <= 4:
        base += 1
    else:
        base -= min(18, (spread - 4) * 3)
    if matched >= 3000:
        base += 8
    elif matched >= 1000:
        base += 4
    elif matched < 250:
        base -= 8
    if post_count < 3:
        base -= 16

    learned_arch = archetype_scores.get(archetype)
    learned_time = time_scores.get((time_window, archetype))
    learned_regime = regime_scores.get((regime, archetype))
    learned_values = [x for x in [learned_arch, learned_time, learned_regime] if x is not None]
    if learned_values:
        learned_mean = sum(learned_values) / len(learned_values)
        base = (0.62 * base) + (0.38 * learned_mean)

    score = round(clamp(base, 0, 100), 2)
    if score >= 78:
        band = "A_RESEARCH_PRIORITY"
    elif score >= 65:
        band = "B_PROMISING"
    elif score >= 52:
        band = "C_WATCHLIST"
    elif score >= 38:
        band = "D_WEAK_OR_NOISY"
    else:
        band = "E_AVOID_FOR_NOW"

    reversal_risk = round(clamp((mae * 55) + (1 - persistence) * 30 + (spread / 10) * 15, 0, 100), 2)
    return {
        "behavioural_confidence_score": score,
        "confidence_band": band,
        "reversal_risk_score": reversal_risk,
        "archetype_learned_score": learned_arch,
        "time_window_learned_score": learned_time,
        "regime_learned_score": learned_regime,
        "research_only": True,
        "execution_enabled": False,
        "analysis_generated_utc": utc_now_iso(),
    }


def summarise_confidence(detail: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    d = detail.copy()
    for col in ["behavioural_confidence_score", "reversal_risk_score", "mfe_ticks", "mae_ticks", "persistence_score", "total_matched", "spread_ticks"]:
        if col in d.columns:
            d[col] = pd.to_numeric(d[col], errors="coerce")
    d["high_confidence_int"] = (d["behavioural_confidence_score"] >= 65).astype(int)
    d["priority_int"] = (d["behavioural_confidence_score"] >= 78).astype(int)

    summary = d.groupby("behavioural_archetype", dropna=False).agg(
        rows=("behavioural_archetype", "size"),
        avg_confidence=("behavioural_confidence_score", "mean"),
        median_confidence=("behavioural_confidence_score", "median"),
        high_confidence_rate=("high_confidence_int", "mean"),
        priority_rate=("priority_int", "mean"),
        avg_reversal_risk=("reversal_risk_score", "mean"),
        avg_mfe_ticks=("mfe_ticks", "mean"),
        avg_mae_ticks=("mae_ticks", "mean"),
        avg_persistence=("persistence_score", "mean"),
    ).reset_index().sort_values(["avg_confidence", "rows"], ascending=[False, False])

    time_summary = d.groupby(["time_window", "behavioural_archetype"], dropna=False).agg(
        rows=("behavioural_archetype", "size"),
        avg_confidence=("behavioural_confidence_score", "mean"),
        high_confidence_rate=("high_confidence_int", "mean"),
        avg_reversal_risk=("reversal_risk_score", "mean"),
        avg_mfe_ticks=("mfe_ticks", "mean"),
        avg_persistence=("persistence_score", "mean"),
    ).reset_index().sort_values(["avg_confidence", "rows"], ascending=[False, False])

    regime_summary = d.groupby(["market_regime", "behavioural_archetype"], dropna=False).agg(
        rows=("behavioural_archetype", "size"),
        avg_confidence=("behavioural_confidence_score", "mean"),
        high_confidence_rate=("high_confidence_int", "mean"),
        avg_reversal_risk=("reversal_risk_score", "mean"),
        avg_mfe_ticks=("mfe_ticks", "mean"),
        avg_persistence=("persistence_score", "mean"),
        avg_spread_ticks=("spread_ticks", "mean"),
        avg_total_matched=("total_matched", "mean"),
    ).reset_index().sort_values(["avg_confidence", "rows"], ascending=[False, False])

    recommendations = {
        "generated_utc": utc_now_iso(),
        "version": "v14.4",
        "mode": "behavioural_confidence_research_only",
        "execution_enabled": False,
        "rows_analysed": int(len(d)),
        "top_archetypes": summary.head(8).to_dict(orient="records"),
        "top_time_window_pairs": time_summary[time_summary["rows"] >= 3].head(12).to_dict(orient="records"),
        "top_regime_pairs": regime_summary[regime_summary["rows"] >= 3].head(12).to_dict(orient="records"),
        "avoid_bands": d[d["confidence_band"].isin(["D_WEAK_OR_NOISY", "E_AVOID_FOR_NOW"])]
            .groupby(["confidence_band", "behavioural_archetype"], dropna=False)
            .size().reset_index(name="rows").sort_values("rows", ascending=False).head(12).to_dict(orient="records"),
        "interpretation": "Confidence scores rank research quality, not guaranteed profit. Use for filtering and simulation design only.",
        "next_research_step": "Compare A/B bands against realistic paper fills, commission, and exit timing before any simulated execution upgrade.",
    }
    return summary, time_summary, regime_summary, recommendations


def run() -> Dict[str, Any]:
    detail = load_csv(INPUT_DETAIL, required=True)
    summary = load_csv(INPUT_SUMMARY, required=False)
    time_df = load_csv(INPUT_TIME, required=False)
    regime_df = load_csv(INPUT_REGIME, required=False)

    if detail.empty:
        raise RuntimeError("v14.3 detail file is empty; run v14.3 behavioural replay first.")

    archetype_scores, time_scores, regime_scores = build_lookup_scores(summary, time_df, regime_df)
    additions: List[Dict[str, Any]] = []
    for _, row in detail.iterrows():
        additions.append(row_confidence(row, archetype_scores, time_scores, regime_scores))
    enriched = pd.concat([detail.reset_index(drop=True), pd.DataFrame(additions)], axis=1)

    conf_summary, conf_time, conf_regime, recs = summarise_confidence(enriched)
    enriched.to_csv(OUT_DETAIL, index=False)
    conf_summary.to_csv(OUT_SUMMARY, index=False)
    conf_time.to_csv(OUT_TIME, index=False)
    conf_regime.to_csv(OUT_REGIME, index=False)
    OUT_JSON.write_text(json.dumps(recs, indent=2, default=str), encoding="utf-8")
    return {
        "detail_rows": int(len(enriched)),
        "summary_rows": int(len(conf_summary)),
        "time_window_rows": int(len(conf_time)),
        "regime_rows": int(len(conf_regime)),
        "outputs": [str(OUT_DETAIL), str(OUT_SUMMARY), str(OUT_TIME), str(OUT_REGIME), str(OUT_JSON)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="v14.4 behavioural confidence engine")
    parser.parse_args()
    print(json.dumps(run(), indent=2))


if __name__ == "__main__":
    main()
