from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any

import pandas as pd

PATH_RECOMMENDATIONS_JSON = "quality_weight_recommendations.json"
QUALITY_COMPONENT_CSV = "quality_component_validation_summary.csv"
TEMPORAL_EDGE_CSV = "temporal_edge_summary.csv"
OUTPUT_JSON = "live_component_weights.json"

MIN_WEIGHT = 0.75
MAX_WEIGHT = 1.25
MIN_COMPONENT_ROWS = 50
MIN_RULE_CLOSED = 20

DEFAULT_WEIGHTS = {
    "adaptive_time_score": 1.00,
    "adaptive_odds_score": 1.00,
    "spread_score": 1.00,
    "liquidity_score": 1.00,
    "depth_score": 1.00,
    "momentum_score": 1.00,
    "acceleration_score": 1.00,
    "profit_score": 1.00,
}


def clamp(value: float, lo: float = MIN_WEIGHT, hi: float = MAX_WEIGHT) -> float:
    return round(max(lo, min(hi, float(value))), 3)


def load_json(path: str) -> Dict[str, Any]:
    p = Path(path)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def weights_from_path_recommendations() -> tuple[dict, list]:
    """Primary v10 input: quality_weight_recommendations.json from path calibration."""
    data = load_json(PATH_RECOMMENDATIONS_JSON)
    weights = DEFAULT_WEIGHTS.copy()
    evidence = []

    adjustments = data.get("component_weight_adjustments", {}) if isinstance(data, dict) else {}
    for component, details in adjustments.items():
        if component not in weights or not isinstance(details, dict):
            continue
        raw = float(details.get("weight_adjustment", 1.0) or 1.0)
        weights[component] = clamp(raw)
        evidence.append({
            "source": PATH_RECOMMENDATIONS_JSON,
            "component": component,
            "weight": weights[component],
            "recommendation": details.get("recommendation", "unknown"),
            "target_first_lift": details.get("target_first_lift"),
            "stop_first_change": details.get("stop_first_change"),
        })

    return weights, evidence


def weights_from_quality_component_summary(base_weights: dict) -> tuple[dict, list]:
    """
    Fallback/secondary evidence from v8 component validation.
    Uses target-rate difference between high/low component scores.
    Conservative by design. No silly overfitting fireworks.
    """
    p = Path(QUALITY_COMPONENT_CSV)
    weights = base_weights.copy()
    evidence = []
    if not p.exists():
        return weights, evidence

    df = pd.read_csv(p)
    if df.empty or "component" not in df.columns:
        return weights, evidence

    for _, row in df.iterrows():
        component = str(row.get("component", ""))
        if component not in weights:
            continue

        high_count = float(row.get("high_count", 0) or 0)
        low_count = float(row.get("low_count", 0) or 0)
        if high_count < MIN_COMPONENT_ROWS or low_count < MIN_COMPONENT_ROWS:
            continue

        diff = float(row.get("target_rate_difference", 0) or 0)
        if diff >= 10:
            mult = 1.20
            rec = "increase_strong"
        elif diff >= 5:
            mult = 1.10
            rec = "increase"
        elif diff <= -10:
            mult = 0.80
            rec = "decrease_strong"
        elif diff <= -5:
            mult = 0.90
            rec = "decrease"
        else:
            mult = 1.00
            rec = "keep"

        # Blend with any existing path-calibration weight instead of stamping over it.
        new_weight = clamp((weights[component] + mult) / 2)
        weights[component] = new_weight
        evidence.append({
            "source": QUALITY_COMPONENT_CSV,
            "component": component,
            "weight": new_weight,
            "recommendation": rec,
            "target_rate_difference": diff,
            "high_count": int(high_count),
            "low_count": int(low_count),
        })

    return weights, evidence


def temporal_rules() -> dict:
    """Extract the best proven timing/odds pair from temporal replay."""
    p = Path(TEMPORAL_EDGE_CSV)
    if not p.exists():
        return {}
    df = pd.read_csv(p)
    if df.empty:
        return {}

    for col in ["closed", "pnl_total", "avg_pnl", "strike_rate"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    qualified = df[df.get("closed", 0) >= MIN_RULE_CLOSED].copy()
    if qualified.empty:
        qualified = df.copy()

    qualified = qualified.sort_values(
        ["pnl_total", "avg_pnl", "strike_rate", "closed"],
        ascending=[False, False, False, False],
    )
    best = qualified.iloc[0].to_dict()

    return {
        "best_window": best.get("time_window"),
        "best_odds_band": best.get("odds_band"),
        "closed": int(best.get("closed", 0) or 0),
        "strike_rate": float(best.get("strike_rate", 0) or 0),
        "pnl_total": float(best.get("pnl_total", 0) or 0),
        "avg_pnl": float(best.get("avg_pnl", 0) or 0),
        "source": TEMPORAL_EDGE_CSV,
    }


def build_live_weights() -> dict:
    weights, evidence = weights_from_path_recommendations()
    weights, quality_evidence = weights_from_quality_component_summary(weights)
    evidence.extend(quality_evidence)

    output = {
        "generated_from": "dynamic_weight_engine_v11",
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "mode": "paper_scoring_only",
        "safety": {
            "min_weight": MIN_WEIGHT,
            "max_weight": MAX_WEIGHT,
            "note": "Weights affect scoring only. They do not hard-reject candidates and must not be used for live betting without separate validation.",
        },
        "component_weights": {k: clamp(v) for k, v in weights.items()},
        "temporal_preference": temporal_rules(),
        "evidence": evidence,
    }
    return output


def main() -> None:
    output = build_live_weights()
    Path(OUTPUT_JSON).write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")

    print("\n" + "=" * 80)
    print("DYNAMIC WEIGHT ENGINE v11")
    print("=" * 80)
    print("Generated live scoring weights:")
    for component, weight in output["component_weights"].items():
        print(f"  {component}: {weight}")
    print(f"\nSaved to {OUTPUT_JSON}")

    temporal = output.get("temporal_preference", {})
    if temporal:
        print("\nBest temporal preference:")
        print(f"  window={temporal.get('best_window')} odds={temporal.get('best_odds_band')} strike={temporal.get('strike_rate')} pnl={temporal.get('pnl_total')}")


if __name__ == "__main__":
    main()
