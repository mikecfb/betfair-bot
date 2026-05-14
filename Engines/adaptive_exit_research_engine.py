from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

SOURCE_DETAIL = "dynamic_trade_management_detail.csv"
SOURCE_SUMMARY = "dynamic_trade_management_summary.csv"

OUTPUT_DETAIL = "adaptive_exit_research_detail.csv"
OUTPUT_SUMMARY = "adaptive_exit_research_summary.csv"
OUTPUT_RULES = "adaptive_exit_rule_diagnostics.csv"
OUTPUT_RECOMMENDATIONS = "adaptive_exit_recommendations.json"

STARTING_BANK = 100.0


def money(value: Any) -> float:
    try:
        if pd.isna(value):
            return 0.0
        return round(float(value), 2)
    except Exception:
        return 0.0


def num(value: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def boolish(value: Any) -> bool:
    return str(value).strip().lower() in {"true", "1", "yes", "y"}


def load_source() -> pd.DataFrame:
    if not Path(SOURCE_DETAIL).exists():
        raise SystemExit(
            f"{SOURCE_DETAIL} not found. Run dynamic_trade_management_engine.py first."
        )

    df = pd.read_csv(SOURCE_DETAIL)
    if df.empty:
        raise SystemExit(f"{SOURCE_DETAIL} is empty. Let the scanner create paper trades first.")

    for col in [
        "fixed_pnl", "scratch_pnl", "trailing_pnl", "spread_exit_pnl",
        "mfe_ticks", "mae_ticks", "final_ticks", "duration_minutes",
        "first_target_time_minutes", "first_stop_time_minutes",
        "spread_widened_by", "depth_fade_percent", "entry_price",
        "target_exit_price", "stop_loss_price", "actual_net_profit",
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    for col in ["opened_time_utc", "closed_time_utc"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

    return df


def scenario_baseline(row: pd.Series) -> Dict[str, Any]:
    return {
        "scenario": "baseline_fixed_1_target_2_stop",
        "result": row.get("fixed_result", row.get("actual_result", "UNKNOWN")),
        "pnl": money(row.get("fixed_pnl", row.get("actual_net_profit", 0))),
        "reason": "Existing fixed one-tick target / two-tick stop model.",
    }


def scenario_spread_shock_escape(row: pd.Series) -> Dict[str, Any]:
    spread_shock = boolish(row.get("spread_shock", False))
    liquidity_fade = boolish(row.get("liquidity_fade", False))
    widened = num(row.get("spread_widened_by", 0))
    fade = num(row.get("depth_fade_percent", 0))

    if spread_shock or liquidity_fade or widened >= 2 or fade >= 40:
        return {
            "scenario": "adaptive_spread_liquidity_escape",
            "result": row.get("spread_exit_result", "SPREAD_ESCAPE"),
            "pnl": money(row.get("spread_exit_pnl", row.get("fixed_pnl", 0))),
            "reason": f"Escape rule used: spread_widened_by={widened}, depth_fade={round(fade,1)}%.",
        }
    return {
        "scenario": "adaptive_spread_liquidity_escape",
        "result": row.get("fixed_result", "FIXED_USED"),
        "pnl": money(row.get("fixed_pnl", 0)),
        "reason": "No spread/liquidity shock detected, fixed exit retained.",
    }


def scenario_heat_scratch(row: pd.Series) -> Dict[str, Any]:
    went_minus_1 = boolish(row.get("went_minus_1", False))
    recovered_entry = boolish(row.get("recovered_to_entry_after_minus_1", False))
    recovered_target = boolish(row.get("recovered_to_target_after_minus_1", False))
    mae = num(row.get("mae_ticks", 0))

    if went_minus_1 and not recovered_entry and not recovered_target:
        return {
            "scenario": "adaptive_heat_scratch_or_cut",
            "result": row.get("scratch_result", "HEAT_CUT"),
            "pnl": money(row.get("scratch_pnl", row.get("fixed_pnl", 0))),
            "reason": f"Adverse heat without recovery: mae={mae} ticks.",
        }
    return {
        "scenario": "adaptive_heat_scratch_or_cut",
        "result": row.get("fixed_result", "FIXED_USED"),
        "pnl": money(row.get("fixed_pnl", 0)),
        "reason": "No unrecovered early adverse pressure, fixed exit retained.",
    }


def scenario_profit_protect(row: pd.Series) -> Dict[str, Any]:
    mfe = num(row.get("mfe_ticks", 0))
    first_target_time = num(row.get("first_target_time_minutes", 999), 999)
    path_type = str(row.get("path_type", ""))

    if mfe >= 2 and first_target_time <= 3:
        return {
            "scenario": "adaptive_profit_protect_after_fast_plus_one",
            "result": row.get("trailing_result", "TRAIL_PROTECT"),
            "pnl": money(row.get("trailing_pnl", row.get("fixed_pnl", 0))),
            "reason": f"Fast +1 with continuation potential: mfe={mfe}, target_time={round(first_target_time,2)}m.",
        }

    if path_type in {"FAST_CLEAN_TARGET", "CLEAN_TARGET"} and mfe >= 2:
        return {
            "scenario": "adaptive_profit_protect_after_fast_plus_one",
            "result": row.get("trailing_result", "TRAIL_PROTECT"),
            "pnl": money(row.get("trailing_pnl", row.get("fixed_pnl", 0))),
            "reason": f"Clean target path with mfe={mfe}, trailing/protection model tested.",
        }

    return {
        "scenario": "adaptive_profit_protect_after_fast_plus_one",
        "result": row.get("fixed_result", "FIXED_USED"),
        "pnl": money(row.get("fixed_pnl", 0)),
        "reason": "No fast clean favourable move, fixed exit retained.",
    }


def scenario_composite_guarded(row: pd.Series) -> Dict[str, Any]:
    # Conservative order: escape obvious market-quality failure first, then cut unrecovered heat,
    # otherwise protect/extend only clean fast favourable movement.
    spread_shock = boolish(row.get("spread_shock", False))
    liquidity_fade = boolish(row.get("liquidity_fade", False))
    widened = num(row.get("spread_widened_by", 0))
    fade = num(row.get("depth_fade_percent", 0))
    went_minus_1 = boolish(row.get("went_minus_1", False))
    recovered_entry = boolish(row.get("recovered_to_entry_after_minus_1", False))
    recovered_target = boolish(row.get("recovered_to_target_after_minus_1", False))
    mfe = num(row.get("mfe_ticks", 0))
    first_target_time = num(row.get("first_target_time_minutes", 999), 999)

    if spread_shock or liquidity_fade or widened >= 2 or fade >= 40:
        return {
            "scenario": "composite_guarded_adaptive_exit",
            "result": row.get("spread_exit_result", "SPREAD_ESCAPE"),
            "pnl": money(row.get("spread_exit_pnl", row.get("fixed_pnl", 0))),
            "reason": "Composite used spread/liquidity escape before fixed stop.",
        }

    if went_minus_1 and not recovered_entry and not recovered_target:
        return {
            "scenario": "composite_guarded_adaptive_exit",
            "result": row.get("scratch_result", "HEAT_CUT"),
            "pnl": money(row.get("scratch_pnl", row.get("fixed_pnl", 0))),
            "reason": "Composite used heat scratch/cut due to no recovery after -1 tick.",
        }

    if mfe >= 2 and first_target_time <= 3:
        return {
            "scenario": "composite_guarded_adaptive_exit",
            "result": row.get("trailing_result", "TRAIL_PROTECT"),
            "pnl": money(row.get("trailing_pnl", row.get("fixed_pnl", 0))),
            "reason": "Composite used profit-protect/trailing model after fast favourable move.",
        }

    return {
        "scenario": "composite_guarded_adaptive_exit",
        "result": row.get("fixed_result", "FIXED_USED"),
        "pnl": money(row.get("fixed_pnl", 0)),
        "reason": "Composite retained fixed exit.",
    }


SCENARIOS = [
    scenario_baseline,
    scenario_spread_shock_escape,
    scenario_heat_scratch,
    scenario_profit_protect,
    scenario_composite_guarded,
]


def classify_outcome(result: Any, pnl: float) -> str:
    result_text = str(result).upper()
    if pnl > 0:
        return "WIN"
    if pnl < 0:
        return "LOSS"
    if "SCRATCH" in result_text or "ENTRY" in result_text or "FLAT" in result_text:
        return "SCRATCH"
    return "FLAT"


def build_detail(df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    for _, row in df.iterrows():
        base = {
            "trade_id": row.get("trade_id"),
            "opened_time_utc": row.get("opened_time_utc"),
            "event_name": row.get("event_name", ""),
            "market_name": row.get("market_name", ""),
            "runner_name": row.get("runner_name", ""),
            "path_type": row.get("path_type", ""),
            "entry_price": row.get("entry_price"),
            "target_exit_price": row.get("target_exit_price"),
            "stop_loss_price": row.get("stop_loss_price"),
            "duration_minutes": row.get("duration_minutes"),
            "mfe_ticks": row.get("mfe_ticks"),
            "mae_ticks": row.get("mae_ticks"),
            "first_target_time_minutes": row.get("first_target_time_minutes"),
            "first_stop_time_minutes": row.get("first_stop_time_minutes"),
            "spread_shock": boolish(row.get("spread_shock", False)),
            "liquidity_fade": boolish(row.get("liquidity_fade", False)),
            "spread_widened_by": row.get("spread_widened_by"),
            "depth_fade_percent": row.get("depth_fade_percent"),
            "went_minus_1": boolish(row.get("went_minus_1", False)),
            "recovered_to_entry_after_minus_1": boolish(row.get("recovered_to_entry_after_minus_1", False)),
            "recovered_to_target_after_minus_1": boolish(row.get("recovered_to_target_after_minus_1", False)),
        }
        for scenario_func in SCENARIOS:
            s = scenario_func(row)
            pnl = money(s["pnl"])
            out = dict(base)
            out.update({
                "scenario": s["scenario"],
                "scenario_result": s["result"],
                "scenario_pnl": pnl,
                "outcome_class": classify_outcome(s["result"], pnl),
                "scenario_reason": s["reason"],
            })
            rows.append(out)
    return pd.DataFrame(rows)


def build_summary(detail: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for scenario, group in detail.groupby("scenario", sort=False):
        wins = int((group["scenario_pnl"] > 0).sum())
        losses = int((group["scenario_pnl"] < 0).sum())
        scratch = int((group["scenario_pnl"] == 0).sum())
        trades = len(group)
        total_pnl = round(float(group["scenario_pnl"].sum()), 2)
        rows.append({
            "scenario": scenario,
            "trades": trades,
            "wins": wins,
            "losses": losses,
            "scratch_or_flat": scratch,
            "strike_rate": round(wins / max(wins + losses, 1) * 100, 1),
            "total_pnl": total_pnl,
            "avg_pnl": round(total_pnl / max(trades, 1), 3),
            "bank_if_used": round(STARTING_BANK + total_pnl, 2),
            "roi_percent": round(total_pnl / STARTING_BANK * 100, 2),
            "avg_mfe_ticks": round(float(group["mfe_ticks"].mean()), 2) if "mfe_ticks" in group else 0,
            "avg_mae_ticks": round(float(group["mae_ticks"].mean()), 2) if "mae_ticks" in group else 0,
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["total_pnl", "strike_rate", "avg_pnl"], ascending=[False, False, False])
    return out


def build_rule_diagnostics(source: pd.DataFrame, detail: pd.DataFrame) -> pd.DataFrame:
    rows = []
    baseline = detail[detail["scenario"] == "baseline_fixed_1_target_2_stop"]
    baseline_map = baseline.set_index("trade_id")["scenario_pnl"].to_dict() if not baseline.empty else {}

    tests = [
        ("spread_shock", lambda r: boolish(r.get("spread_shock", False))),
        ("liquidity_fade", lambda r: boolish(r.get("liquidity_fade", False))),
        ("spread_widened_by_2_plus", lambda r: num(r.get("spread_widened_by", 0)) >= 2),
        ("depth_fade_40_plus", lambda r: num(r.get("depth_fade_percent", 0)) >= 40),
        ("went_minus_1", lambda r: boolish(r.get("went_minus_1", False))),
        ("minus_1_no_entry_recovery", lambda r: boolish(r.get("went_minus_1", False)) and not boolish(r.get("recovered_to_entry_after_minus_1", False))),
        ("fast_target_under_3_min", lambda r: num(r.get("first_target_time_minutes", 999), 999) <= 3),
        ("mfe_2_plus", lambda r: num(r.get("mfe_ticks", 0)) >= 2),
        ("mae_minus_2_or_worse", lambda r: num(r.get("mae_ticks", 0)) <= -2),
    ]

    for rule_name, fn in tests:
        mask = source.apply(fn, axis=1)
        group = source[mask].copy()
        rest = source[~mask].copy()
        if group.empty:
            continue
        base_pnls = [money(baseline_map.get(tid, 0)) for tid in group.get("trade_id", [])]
        base_total = round(sum(base_pnls), 2)
        win_rate = round(sum(1 for p in base_pnls if p > 0) / max(sum(1 for p in base_pnls if p != 0), 1) * 100, 1)
        rows.append({
            "rule": rule_name,
            "matching_trades": len(group),
            "matching_percent": round(len(group) / max(len(source), 1) * 100, 1),
            "baseline_pnl_for_matching_trades": base_total,
            "baseline_avg_pnl": round(base_total / max(len(group), 1), 3),
            "baseline_strike_rate": win_rate,
            "avg_mfe_ticks": round(float(group["mfe_ticks"].mean()), 2) if "mfe_ticks" in group else 0,
            "avg_mae_ticks": round(float(group["mae_ticks"].mean()), 2) if "mae_ticks" in group else 0,
            "outside_count": len(rest),
        })

    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["baseline_avg_pnl", "baseline_pnl_for_matching_trades"], ascending=[True, True])
    return out


def build_recommendations(summary: pd.DataFrame, rules: pd.DataFrame, total_trades: int) -> Dict[str, Any]:
    recommendation: Dict[str, Any] = {
        "generated_from": "adaptive_exit_research_v11_9",
        "mode": "research_only",
        "note": "Do not apply to live money. Validate over a much larger sample first.",
        "sample_size": int(total_trades),
        "minimum_suggested_sample_before_strategy_change": 300,
        "best_scenario": None,
        "baseline_scenario": None,
        "research_findings": [],
        "next_actions": [],
    }

    if not summary.empty:
        baseline = summary[summary["scenario"] == "baseline_fixed_1_target_2_stop"]
        best = summary.iloc[0].to_dict()
        recommendation["best_scenario"] = best
        if not baseline.empty:
            recommendation["baseline_scenario"] = baseline.iloc[0].to_dict()
            improvement = round(float(best.get("total_pnl", 0)) - float(baseline.iloc[0].get("total_pnl", 0)), 2)
            recommendation["research_findings"].append(
                f"Best scenario improved baseline by £{improvement} on this sample. Treat as provisional."
            )

    if not rules.empty:
        dangerous = rules.head(5).to_dict(orient="records")
        recommendation["rule_watchlist"] = dangerous
        recommendation["research_findings"].append(
            "Review rule diagnostics for recurring adverse signatures such as spread shock, liquidity fade, and unrecovered -1 tick heat."
        )

    if total_trades < 300:
        recommendation["next_actions"].append(
            "Gather more paper trades before changing scanner or exit behaviour. Current sample is useful but still statistically thin."
        )
    recommendation["next_actions"].append(
        "Use the dashboard to compare baseline vs adaptive scenarios and inspect which rules reduce loss without killing winners."
    )
    recommendation["next_actions"].append(
        "Only promote a rule to paper-execution logic after it beats baseline across several sessions, not just one lucky batch."
    )
    return recommendation


def main() -> None:
    source = load_source()
    detail = build_detail(source)
    summary = build_summary(detail)
    rules = build_rule_diagnostics(source, detail)
    rec = build_recommendations(summary, rules, len(source))

    detail.to_csv(OUTPUT_DETAIL, index=False)
    summary.to_csv(OUTPUT_SUMMARY, index=False)
    rules.to_csv(OUTPUT_RULES, index=False)
    Path(OUTPUT_RECOMMENDATIONS).write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")

    print("\n" + "=" * 80)
    print("ADAPTIVE EXIT RESEARCH v11.9")
    print("=" * 80)
    print(f"Source trades analysed: {len(source)}")
    print(f"Scenario rows produced: {len(detail)}")
    print("\nScenario summary:")
    print(summary.to_string(index=False) if not summary.empty else "No summary produced.")
    print(f"\nSaved detail to {OUTPUT_DETAIL}")
    print(f"Saved summary to {OUTPUT_SUMMARY}")
    print(f"Saved rule diagnostics to {OUTPUT_RULES}")
    print(f"Saved recommendations to {OUTPUT_RECOMMENDATIONS}")


if __name__ == "__main__":
    main()
