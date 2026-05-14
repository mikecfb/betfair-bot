from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

LIFECYCLE_CSV = "trade_lifecycle_detail.csv"
DYNAMIC_CSV = "dynamic_trade_management_detail.csv"
OUTPUT_DETAIL = "composite_behaviour_detail.csv"
OUTPUT_SUMMARY = "composite_behaviour_summary.csv"
OUTPUT_FALSE_POSITIVES = "composite_false_positive_signatures.csv"
OUTPUT_RECOMMENDATIONS = "composite_behaviour_recommendations.json"

BANK_START = 100.0


def read_csv_safe(name: str) -> pd.DataFrame:
    path = Path(name)
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def num(row: pd.Series, *names: str, default: float = 0.0) -> float:
    for name in names:
        if name in row.index:
            val = pd.to_numeric(pd.Series([row.get(name)]), errors="coerce").iloc[0]
            if pd.notna(val):
                return float(val)
    return float(default)


def txt(row: pd.Series, *names: str, default: str = "") -> str:
    for name in names:
        if name in row.index and pd.notna(row.get(name)):
            return str(row.get(name))
    return default


def boolish(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def clamp(value: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, float(value)))


def speed_score(first_hit: str, target_time: float, path_type: str) -> float:
    if "TARGET" in first_hit or "TARGET" in path_type:
        if target_time <= 0 or pd.isna(target_time):
            return 12.0
        if target_time <= 1.5:
            return 25.0
        if target_time <= 3:
            return 21.0
        if target_time <= 6:
            return 15.0
        if target_time <= 10:
            return 9.0
        return 5.0
    if "OPEN_CLEAN" in path_type or "OPEN_FAVOURABLE" in path_type:
        return 12.0
    return 0.0


def adverse_score(mae_ticks: float) -> float:
    # MAE is normally 0 or negative. Less heat is better.
    if mae_ticks >= 0:
        return 20.0
    if mae_ticks >= -1:
        return 14.0
    if mae_ticks >= -2:
        return 7.0
    if mae_ticks >= -3:
        return 3.0
    return 0.0


def favourable_score(mfe_ticks: float) -> float:
    if mfe_ticks >= 4:
        return 15.0
    if mfe_ticks >= 2:
        return 13.0
    if mfe_ticks >= 1:
        return 9.0
    if mfe_ticks > 0:
        return 4.0
    return 0.0


def spread_score(spread_change: float, spread_widened_by: float) -> float:
    widened = max(spread_change, spread_widened_by)
    if widened <= 0:
        return 15.0
    if widened <= 1:
        return 11.0
    if widened <= 2:
        return 6.0
    if widened <= 3:
        return 2.0
    return 0.0


def liquidity_score(liquidity_change: float, depth_fade_percent: float) -> float:
    # Prefer explicit depth-fade from dynamic management when available.
    if depth_fade_percent > 0:
        if depth_fade_percent <= 10:
            return 10.0
        if depth_fade_percent <= 25:
            return 7.0
        if depth_fade_percent <= 45:
            return 4.0
        return 1.0
    if liquidity_change >= 1000:
        return 10.0
    if liquidity_change >= 0:
        return 8.0
    if liquidity_change >= -500:
        return 5.0
    return 2.0


def persistence_score(final_ticks: float, duration: float, path_type: str) -> float:
    if "TARGET" in path_type and final_ticks >= 1:
        return 15.0
    if final_ticks >= 3:
        return 15.0
    if final_ticks >= 1:
        return 11.0
    if final_ticks == 0 and duration <= 3:
        return 5.0
    if final_ticks < 0:
        return 0.0
    return 4.0


def classify(row: pd.Series, metrics: Dict[str, float]) -> str:
    path_type = txt(row, "path_type").upper()
    first_hit = txt(row, "first_hit", default="").upper()
    actual = txt(row, "actual_result", default="").upper()

    target_first = "TARGET_FIRST" in first_hit or "TARGET" in path_type or actual == "TARGET_HIT"
    stop_first = "STOP_FIRST" in first_hit or "STOP_FIRST" in path_type or "STOP_ONLY" in path_type or actual == "STOP_HIT"
    open_trade = "OPEN" in actual or path_type.startswith("OPEN")

    target_time = metrics["time_to_target_minutes"]
    mae = metrics["mae_ticks"]
    mfe = metrics["mfe_ticks"]
    spread_widened = metrics["spread_widened_by"]
    depth_fade = metrics["depth_fade_percent"]
    final_ticks = metrics["final_ticks"]

    if target_first and target_time and target_time <= 2 and mae >= 0 and spread_widened <= 1:
        return "ELITE_FAST_CLEAN"
    if target_first and mae >= -1 and spread_widened <= 2:
        return "CLEAN_CONTINUATION"
    if target_first and mae < -1:
        return "HEATED_WINNER"
    if stop_first and mfe <= 0:
        return "FALSE_POSITIVE_STOP_FIRST_NO_RELIEF"
    if stop_first:
        return "FALSE_POSITIVE_STOP_FIRST_AFTER_HEAT"
    if spread_widened >= 2 and not target_first:
        return "SPREAD_SHOCK_RISK"
    if depth_fade >= 35 and not target_first:
        return "LIQUIDITY_FADE_RISK"
    if open_trade and final_ticks > 0 and mae >= -1:
        return "OPEN_PROMISING"
    if open_trade and mae <= -2:
        return "OPEN_ADVERSE_PRESSURE"
    if open_trade:
        return "OPEN_UNRESOLVED_NEUTRAL"
    return "NOISE_OTHER"


def build_input() -> pd.DataFrame:
    lifecycle = read_csv_safe(LIFECYCLE_CSV)
    dynamic = read_csv_safe(DYNAMIC_CSV)

    if lifecycle.empty and dynamic.empty:
        raise SystemExit("No lifecycle or dynamic management detail found. Run trade_lifecycle_engine.py and/or dynamic_trade_management_engine.py first.")

    if lifecycle.empty:
        base = dynamic.copy()
    else:
        base = lifecycle.copy()

    if not dynamic.empty and "trade_id" in base.columns and "trade_id" in dynamic.columns:
        dynamic_cols = [
            "trade_id", "replay_points", "mfe_ticks", "mae_ticks", "first_target_time_minutes",
            "first_stop_time_minutes", "spread_widened_by", "spread_shock", "entry_depth",
            "min_depth", "depth_fade_percent", "liquidity_fade", "fixed_pnl", "scratch_pnl",
            "trailing_pnl", "spread_exit_pnl",
        ]
        dynamic_cols = [c for c in dynamic_cols if c in dynamic.columns]
        base = base.merge(dynamic[dynamic_cols], on="trade_id", how="left", suffixes=("", "_dynamic"))

    return base


def score_trade(row: pd.Series) -> Dict[str, Any]:
    path_type = txt(row, "path_type").upper()
    first_hit = txt(row, "first_hit", default="").upper()

    mfe = num(row, "max_favourable_ticks", "mfe_ticks", default=0)
    mae = num(row, "max_adverse_ticks", "mae_ticks", default=0)
    final_ticks = num(row, "final_ticks", default=0)
    duration = num(row, "duration_minutes", default=0)
    target_time = num(row, "time_to_target_minutes", "first_target_time_minutes", default=0)
    stop_time = num(row, "time_to_stop_minutes", "first_stop_time_minutes", default=0)
    spread_change = num(row, "spread_change", default=0)
    spread_widened_by = num(row, "spread_widened_by", default=max(0, spread_change))
    liquidity_change = num(row, "liquidity_change", default=0)
    depth_fade_percent = num(row, "depth_fade_percent", default=0)

    components = {
        "speed_score": speed_score(first_hit, target_time, path_type),
        "adverse_pressure_score": adverse_score(mae),
        "favourable_excursion_score": favourable_score(mfe),
        "spread_stability_score": spread_score(spread_change, spread_widened_by),
        "liquidity_stability_score": liquidity_score(liquidity_change, depth_fade_percent),
        "momentum_persistence_score": persistence_score(final_ticks, duration, path_type),
    }
    behaviour_score = round(clamp(sum(components.values())), 1)
    metrics = {
        "mfe_ticks": mfe,
        "mae_ticks": mae,
        "final_ticks": final_ticks,
        "duration_minutes": duration,
        "time_to_target_minutes": target_time,
        "time_to_stop_minutes": stop_time,
        "spread_widened_by": spread_widened_by,
        "liquidity_change": liquidity_change,
        "depth_fade_percent": depth_fade_percent,
    }
    behaviour_type = classify(row, metrics)

    if behaviour_score >= 80:
        grade = "A_BEHAVIOUR"
    elif behaviour_score >= 65:
        grade = "B_BEHAVIOUR"
    elif behaviour_score >= 50:
        grade = "C_BEHAVIOUR"
    elif behaviour_score >= 35:
        grade = "D_BEHAVIOUR"
    else:
        grade = "RISK_BEHAVIOUR"

    warnings: List[str] = []
    positives: List[str] = []
    if components["speed_score"] >= 20:
        positives.append("fast target behaviour")
    if components["adverse_pressure_score"] >= 14:
        positives.append("limited adverse pressure")
    if components["spread_stability_score"] >= 11:
        positives.append("stable spread")
    if components["momentum_persistence_score"] >= 11:
        positives.append("favourable persistence")
    if mae <= -2:
        warnings.append("heavy adverse pressure")
    if spread_widened_by >= 2:
        warnings.append("spread widened")
    if depth_fade_percent >= 35:
        warnings.append("visible depth faded")
    if "STOP" in behaviour_type:
        warnings.append("stop-first path")

    return {
        **components,
        **metrics,
        "composite_behaviour_score": behaviour_score,
        "composite_behaviour_grade": grade,
        "composite_behaviour_type": behaviour_type,
        "positive_behaviour_notes": "; ".join(positives),
        "risk_behaviour_notes": "; ".join(warnings),
    }


def summarise(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    rows = []
    for behaviour_type, group in detail.groupby("composite_behaviour_type"):
        pnl = pd.to_numeric(group.get("actual_net_profit", pd.Series([0] * len(group))), errors="coerce").fillna(0)
        target_hits = group["actual_result"].astype(str).str.upper().eq("TARGET_HIT") if "actual_result" in group else pd.Series([False] * len(group))
        stop_hits = group["actual_result"].astype(str).str.upper().eq("STOP_HIT") if "actual_result" in group else pd.Series([False] * len(group))
        rows.append({
            "composite_behaviour_type": behaviour_type,
            "trades": len(group),
            "avg_behaviour_score": round(group["composite_behaviour_score"].mean(), 1),
            "target_hit_rate": round(target_hits.mean() * 100, 1) if len(group) else 0,
            "stop_hit_rate": round(stop_hits.mean() * 100, 1) if len(group) else 0,
            "avg_mfe_ticks": round(group["mfe_ticks"].mean(), 2),
            "avg_mae_ticks": round(group["mae_ticks"].mean(), 2),
            "avg_duration_minutes": round(group["duration_minutes"].mean(), 2),
            "avg_time_to_target": round(group["time_to_target_minutes"].replace(0, pd.NA).dropna().mean(), 2) if "time_to_target_minutes" in group else None,
            "avg_spread_widened_by": round(group["spread_widened_by"].mean(), 2),
            "avg_depth_fade_percent": round(group["depth_fade_percent"].mean(), 1),
            "total_actual_pnl": round(pnl.sum(), 2),
            "avg_actual_pnl": round(pnl.mean(), 3),
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["avg_behaviour_score", "target_hit_rate", "trades"], ascending=[False, False, False])
    return out


def false_positive_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    risk = detail[
        detail["composite_behaviour_type"].astype(str).str.contains("FALSE_POSITIVE|RISK|ADVERSE|SPREAD_SHOCK|LIQUIDITY_FADE", regex=True, na=False)
    ].copy()
    if risk.empty:
        return pd.DataFrame()

    rows = []
    buckets = {
        "heavy_adverse_pressure": risk["mae_ticks"] <= -2,
        "spread_widened_2_plus": risk["spread_widened_by"] >= 2,
        "depth_fade_35_plus": risk["depth_fade_percent"] >= 35,
        "no_favourable_relief": risk["mfe_ticks"] <= 0,
        "slow_or_no_target": risk["time_to_target_minutes"].fillna(0) == 0,
    }
    for name, mask in buckets.items():
        group = risk[mask].copy()
        if group.empty:
            continue
        pnl = pd.to_numeric(group.get("actual_net_profit", pd.Series([0] * len(group))), errors="coerce").fillna(0)
        rows.append({
            "signature": name,
            "trades": len(group),
            "avg_behaviour_score": round(group["composite_behaviour_score"].mean(), 1),
            "avg_mfe_ticks": round(group["mfe_ticks"].mean(), 2),
            "avg_mae_ticks": round(group["mae_ticks"].mean(), 2),
            "avg_spread_widened_by": round(group["spread_widened_by"].mean(), 2),
            "avg_depth_fade_percent": round(group["depth_fade_percent"].mean(), 1),
            "total_actual_pnl": round(pnl.sum(), 2),
            "research_interpretation": {
                "heavy_adverse_pressure": "Potential early danger condition. Research-only candidate for quicker scratch/cut rules.",
                "spread_widened_2_plus": "Spread shock may need context with momentum/adverse pressure.",
                "depth_fade_35_plus": "Visible-depth fade may indicate weak support behind move.",
                "no_favourable_relief": "These entries rarely gave a chance to escape profitably.",
                "slow_or_no_target": "Slow/no target behaviour may separate weak momentum from genuine steam.",
            }[name],
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["total_actual_pnl", "trades"], ascending=[True, False])
    return out


def recommendations(detail: pd.DataFrame, summary: pd.DataFrame, false_pos: pd.DataFrame) -> Dict[str, Any]:
    recs: Dict[str, Any] = {
        "generated_from": "composite_behaviour_scoring_v12_1",
        "note": "Research-only behaviour scoring. Do not apply to live trading without larger validation.",
        "top_behaviour_types": [],
        "risk_behaviour_types": [],
        "suggestions": [],
    }
    if not summary.empty:
        recs["top_behaviour_types"] = summary.sort_values(["avg_behaviour_score", "trades"], ascending=[False, False]).head(5).to_dict(orient="records")
        recs["risk_behaviour_types"] = summary.sort_values(["avg_behaviour_score", "total_actual_pnl"], ascending=[True, True]).head(5).to_dict(orient="records")

    if not false_pos.empty:
        recs["false_positive_signatures"] = false_pos.to_dict(orient="records")

    if not summary.empty:
        elite = summary[summary["composite_behaviour_type"].isin(["ELITE_FAST_CLEAN", "CLEAN_CONTINUATION"])]
        if not elite.empty:
            recs["suggestions"].append("Use replay dashboard to inspect ELITE_FAST_CLEAN and CLEAN_CONTINUATION examples before altering entry logic.")
        stop = summary[summary["composite_behaviour_type"].astype(str).str.contains("FALSE_POSITIVE_STOP_FIRST", na=False)]
        if not stop.empty:
            recs["suggestions"].append("Investigate stop-first paths for early warning rules, especially adverse pressure with no favourable relief.")
    recs["suggestions"].append("Keep this research-only until each major behaviour type has a meaningful sample size across multiple days.")
    return recs


def main() -> None:
    base = build_input()
    rows: List[Dict[str, Any]] = []
    for _, row in base.iterrows():
        scored = score_trade(row)
        out = row.to_dict()
        out.update(scored)
        rows.append(out)

    detail = pd.DataFrame(rows)
    if not detail.empty:
        detail = detail.sort_values(["composite_behaviour_score", "trade_id"], ascending=[False, True])

    summary = summarise(detail)
    false_pos = false_positive_summary(detail)
    recs = recommendations(detail, summary, false_pos)

    detail.to_csv(OUTPUT_DETAIL, index=False)
    summary.to_csv(OUTPUT_SUMMARY, index=False)
    false_pos.to_csv(OUTPUT_FALSE_POSITIVES, index=False)
    Path(OUTPUT_RECOMMENDATIONS).write_text(json.dumps(recs, indent=2, default=str), encoding="utf-8")

    print("\n" + "=" * 80)
    print("COMPOSITE BEHAVIOUR SCORING v12.1")
    print("=" * 80)
    print(f"Trades scored: {len(detail)}")
    if not summary.empty:
        print("\nBehaviour summary:")
        print(summary.to_string(index=False))
    if not false_pos.empty:
        print("\nFalse-positive signatures:")
        print(false_pos.to_string(index=False))
    print("\nSaved:")
    print(f"- {OUTPUT_DETAIL}")
    print(f"- {OUTPUT_SUMMARY}")
    print(f"- {OUTPUT_FALSE_POSITIVES}")
    print(f"- {OUTPUT_RECOMMENDATIONS}")


if __name__ == "__main__":
    main()
