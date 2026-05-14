from __future__ import annotations

"""
Adaptive Survival Management Simulation v12.8

Research-only engine. It compares baseline paper-trade outcomes with simple
path-aware survival-management rules using the early 30/60/90 second behaviour
monitoring outputs.

It does NOT change scanner logic, paper-trade logic, or live execution.
"""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "Exports"

DETAIL_CSV = "early_behaviour_monitor_detail.csv"
OUT_DETAIL = "adaptive_survival_management_detail.csv"
OUT_SUMMARY = "adaptive_survival_management_summary.csv"
OUT_RULES = "adaptive_survival_management_rules.csv"
OUT_RECOMMENDATIONS = "adaptive_survival_management_recommendations.json"

TICKS = [
    *[round(x * 0.01, 2) for x in range(101, 200)],
    *[round(x * 0.02, 2) for x in range(100, 150)],
    *[round(x * 0.05, 2) for x in range(60, 100)],
    *[round(x * 0.1, 2) for x in range(40, 60)],
    *[round(x * 0.2, 2) for x in range(30, 40)],
    *[round(x * 0.5, 2) for x in range(12, 20)],
    *[round(float(x), 2) for x in range(10, 20)],
    *[round(float(x), 2) for x in range(20, 30, 2)],
    *[round(float(x), 2) for x in range(30, 50, 5)],
    *[round(float(x), 2) for x in range(50, 100, 10)],
    100.0,
    1000.0,
]
TICKS = sorted(set([x for x in TICKS if 1.01 <= x <= 1000.0]))


def find_file(name: str) -> Path:
    for p in [ROOT / name, EXPORTS / name]:
        if p.exists():
            return p
    raise SystemExit(f"{name} not found. Run run_v12_7_early_behaviour_monitoring.bat first.")


def write_outputs(df: pd.DataFrame, name: str) -> None:
    df.to_csv(ROOT / name, index=False)
    EXPORTS.mkdir(exist_ok=True)
    df.to_csv(EXPORTS / name, index=False)


def write_json(obj: dict, name: str) -> None:
    text = json.dumps(obj, indent=2, default=str)
    (ROOT / name).write_text(text, encoding="utf-8")
    EXPORTS.mkdir(exist_ok=True)
    (EXPORTS / name).write_text(text, encoding="utf-8")


def nearest_tick(price: float) -> float:
    try:
        return min(TICKS, key=lambda t: abs(t - float(price)))
    except Exception:
        return 0.0


def tick_index(price: float) -> int:
    return TICKS.index(nearest_tick(float(price)))


def move_ticks(price: float, ticks: int, direction: str) -> float | None:
    try:
        idx = tick_index(float(price))
        new_idx = idx - int(ticks) if direction == "down" else idx + int(ticks)
        if 0 <= new_idx < len(TICKS):
            return float(TICKS[new_idx])
    except Exception:
        pass
    return None


def price_from_tick_move(entry_price: float, tick_move: float) -> float:
    """tick_move positive = favourable shortening, negative = adverse drift."""
    if pd.isna(tick_move):
        return float(entry_price)
    direction = "down" if tick_move >= 0 else "up"
    p = move_ticks(float(entry_price), abs(int(round(float(tick_move)))), direction)
    return float(p) if p is not None else float(entry_price)


def hedge_pnl(entry_price: float, exit_price: float, stake: float = 10.0, commission: float = 0.02) -> float:
    try:
        entry = float(entry_price)
        exitp = float(exit_price)
        if entry <= 1.0 or exitp <= 1.0:
            return 0.0
        hedge_lay_stake = round((stake * entry) / exitp, 2)
        gross = round(hedge_lay_stake - stake, 2)
        net = gross - max(gross, 0) * commission
        return round(float(net), 3)
    except Exception:
        return 0.0


def exit_at_window(row: pd.Series, seconds: int, reason: str) -> Tuple[str, float, str]:
    col = f"final_ticks_{seconds}s"
    tick_move = row.get(col, 0)
    exit_price = price_from_tick_move(row.get("entry_price", 0), tick_move)
    pnl = hedge_pnl(row.get("entry_price", 0), exit_price)
    return f"EARLY_EXIT_{seconds}S", pnl, reason


def actual(row: pd.Series) -> Tuple[str, float, str]:
    return str(row.get("actual_result", "UNKNOWN")), round(float(row.get("actual_net_profit", 0) or 0), 3), "baseline_actual_result"


def is_heavy_no_relief(row: pd.Series, seconds: int = 90) -> bool:
    return (
        float(row.get(f"max_favourable_ticks_{seconds}s", 0) or 0) <= 0
        and float(row.get(f"max_adverse_ticks_{seconds}s", 0) or 0) <= -2
    )


def is_no_relief_pressure(row: pd.Series, seconds: int = 90) -> bool:
    return (
        float(row.get(f"max_favourable_ticks_{seconds}s", 0) or 0) <= 0
        and float(row.get(f"max_adverse_ticks_{seconds}s", 0) or 0) <= -1
    )


def is_spread_shock(row: pd.Series, seconds: int = 90) -> bool:
    return float(row.get(f"spread_widened_by_{seconds}s", 0) or 0) >= 2


def is_depth_fade(row: pd.Series, seconds: int = 90) -> bool:
    return float(row.get(f"depth_fade_percent_{seconds}s", 0) or 0) >= 35


def is_clean_favourable(row: pd.Series, seconds: int = 90) -> bool:
    return (
        float(row.get(f"max_favourable_ticks_{seconds}s", 0) or 0) >= 1
        and float(row.get(f"max_adverse_ticks_{seconds}s", 0) or 0) >= 0
    )


def target_pnl(row: pd.Series) -> float:
    exit_price = row.get("target_exit_price")
    if pd.isna(exit_price):
        exit_price = price_from_tick_move(row.get("entry_price", 0), 1)
    return hedge_pnl(row.get("entry_price", 0), float(exit_price))


def run_scenario(row: pd.Series, scenario: str) -> Tuple[str, float, str]:
    """Return result, pnl, reason."""
    if scenario == "baseline_actual":
        return actual(row)

    if scenario == "scratch_heavy_no_relief_90s":
        if is_heavy_no_relief(row, 90):
            return exit_at_window(row, 90, "heavy_no_relief_90s")
        return actual(row)

    if scenario == "scratch_no_relief_pressure_90s":
        if is_no_relief_pressure(row, 90):
            return exit_at_window(row, 90, "no_relief_pressure_90s")
        return actual(row)

    if scenario == "spread_shock_escape_90s":
        if is_spread_shock(row, 90):
            return exit_at_window(row, 90, "spread_widened_2_plus_90s")
        return actual(row)

    if scenario == "spread_or_depth_escape_90s":
        if is_spread_shock(row, 90) or (is_depth_fade(row, 90) and is_no_relief_pressure(row, 90)):
            return exit_at_window(row, 90, "spread_shock_or_depth_fade_with_pressure_90s")
        return actual(row)

    if scenario == "profit_protect_clean_90s":
        if is_clean_favourable(row, 90):
            return "PROFIT_PROTECTED_AT_TARGET", target_pnl(row), "clean_favourable_90s_lock_target"
        return actual(row)

    if scenario == "survival_guard_v1":
        if is_heavy_no_relief(row, 90):
            return exit_at_window(row, 90, "guard_v1_heavy_no_relief")
        if is_spread_shock(row, 90) and float(row.get("max_favourable_ticks_90s", 0) or 0) <= 0:
            return exit_at_window(row, 90, "guard_v1_spread_shock_no_relief")
        if is_clean_favourable(row, 90):
            return "PROFIT_PROTECTED_AT_TARGET", target_pnl(row), "guard_v1_clean_profit_protect"
        return actual(row)

    if scenario == "survival_guard_v2_conservative":
        if is_heavy_no_relief(row, 60):
            return exit_at_window(row, 60, "guard_v2_heavy_no_relief_60s")
        if is_no_relief_pressure(row, 90) and is_spread_shock(row, 90):
            return exit_at_window(row, 90, "guard_v2_no_relief_plus_spread")
        if is_clean_favourable(row, 90):
            return "PROFIT_PROTECTED_AT_TARGET", target_pnl(row), "guard_v2_clean_profit_protect"
        return actual(row)

    return actual(row)


def classify_outcome(result: str, pnl: float) -> str:
    result = str(result)
    if pnl > 0:
        return "WIN"
    if pnl < 0:
        return "LOSS"
    if "OPEN" in result:
        return "OPEN_OR_FLAT"
    return "FLAT"


def load_detail() -> pd.DataFrame:
    df = pd.read_csv(find_file(DETAIL_CSV))
    if df.empty:
        raise SystemExit("early_behaviour_monitor_detail.csv is empty.")
    numeric_cols = [
        "actual_net_profit", "entry_price", "target_exit_price", "stop_loss_price",
        "max_favourable_ticks_30s", "max_adverse_ticks_30s", "final_ticks_30s", "spread_widened_by_30s", "depth_fade_percent_30s",
        "max_favourable_ticks_60s", "max_adverse_ticks_60s", "final_ticks_60s", "spread_widened_by_60s", "depth_fade_percent_60s",
        "max_favourable_ticks_90s", "max_adverse_ticks_90s", "final_ticks_90s", "spread_widened_by_90s", "depth_fade_percent_90s",
        "early_behaviour_risk_score",
    ]
    for col in numeric_cols:
        if col not in df.columns:
            df[col] = 0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)
    return df


def build_summary(detail: pd.DataFrame) -> pd.DataFrame:
    rows = []
    base = detail[detail["scenario"] == "baseline_actual"].copy()
    base_pnl = float(base["scenario_pnl"].sum()) if not base.empty else 0.0
    base_trades = len(base)
    for scenario, group in detail.groupby("scenario"):
        trades = len(group)
        wins = int((group["scenario_outcome"] == "WIN").sum())
        losses = int((group["scenario_outcome"] == "LOSS").sum())
        pnl = round(float(group["scenario_pnl"].sum()), 3)
        changed = int((group["scenario_reason"] != "baseline_actual_result").sum())
        rows.append({
            "scenario": scenario,
            "trades": trades,
            "wins": wins,
            "losses": losses,
            "flats_or_open": int((group["scenario_outcome"] == "OPEN_OR_FLAT").sum() + (group["scenario_outcome"] == "FLAT").sum()),
            "strike_rate": round(wins / trades * 100, 1) if trades else 0,
            "loss_rate": round(losses / trades * 100, 1) if trades else 0,
            "total_pnl": pnl,
            "avg_pnl": round(pnl / trades, 4) if trades else 0,
            "changed_trades": changed,
            "changed_pct": round(changed / trades * 100, 1) if trades else 0,
            "pnl_change_vs_baseline": round(pnl - base_pnl, 3) if base_trades == trades else None,
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["pnl_change_vs_baseline", "total_pnl", "strike_rate"], ascending=[False, False, False])
    return out


def build_rule_diagnostics(source: pd.DataFrame, scenario_detail: pd.DataFrame) -> pd.DataFrame:
    rules = [
        ("90s_clean_favourable", source.apply(lambda r: is_clean_favourable(r, 90), axis=1)),
        ("90s_heavy_no_relief", source.apply(lambda r: is_heavy_no_relief(r, 90), axis=1)),
        ("90s_no_relief_pressure", source.apply(lambda r: is_no_relief_pressure(r, 90), axis=1)),
        ("90s_spread_widened_2_plus", source.apply(lambda r: is_spread_shock(r, 90), axis=1)),
        ("90s_depth_fade_35_plus", source.apply(lambda r: is_depth_fade(r, 90), axis=1)),
        ("90s_spread_or_depth_with_pressure", source.apply(lambda r: is_spread_shock(r, 90) or (is_depth_fade(r, 90) and is_no_relief_pressure(r, 90)), axis=1)),
    ]
    rows = []
    overall_pnl = float(source["actual_net_profit"].sum())
    overall_target = (source["actual_result"].astype(str) == "TARGET_HIT").mean() * 100 if len(source) else 0
    for name, mask in rules:
        g = source[mask].copy()
        rest = source[~mask].copy()
        if g.empty:
            continue
        rows.append({
            "rule": name,
            "trades": len(g),
            "kept_pct": round(len(g) / len(source) * 100, 1),
            "actual_target_rate": round((g["actual_result"].astype(str) == "TARGET_HIT").mean() * 100, 1),
            "target_rate_lift": round((g["actual_result"].astype(str) == "TARGET_HIT").mean() * 100 - overall_target, 1),
            "actual_total_pnl": round(float(g["actual_net_profit"].sum()), 3),
            "actual_avg_pnl": round(float(g["actual_net_profit"].mean()), 4),
            "outside_avg_pnl": round(float(rest["actual_net_profit"].mean()), 4) if not rest.empty else None,
            "avg_risk_score": round(float(g.get("early_behaviour_risk_score", pd.Series([0])).mean()), 1),
            "avg_mfe_90s": round(float(g["max_favourable_ticks_90s"].mean()), 2),
            "avg_mae_90s": round(float(g["max_adverse_ticks_90s"].mean()), 2),
            "avg_spread_widened_90s": round(float(g["spread_widened_by_90s"].mean()), 2),
            "avg_depth_fade_90s": round(float(g["depth_fade_percent_90s"].mean()), 1),
        })
    return pd.DataFrame(rows).sort_values(["actual_avg_pnl", "actual_target_rate"], ascending=[False, False]) if rows else pd.DataFrame()


def build_recommendations(summary: pd.DataFrame, rules: pd.DataFrame, trades: int) -> dict:
    baseline = summary[summary["scenario"] == "baseline_actual"].to_dict(orient="records")
    baseline = baseline[0] if baseline else {}
    candidates = summary[summary["scenario"] != "baseline_actual"].copy()
    best = candidates.head(1).to_dict(orient="records")
    best = best[0] if best else {}
    return {
        "generated_from": "v12_8_adaptive_survival_management_simulation",
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Research-only survival-management simulation. These rules are NOT applied to scanner or paper execution.",
        "trades_analysed": trades,
        "baseline": baseline,
        "best_simulated_scenario": best,
        "guardrails": [
            "Do not activate survival exits until repeated across several days and larger samples.",
            "90-second rules depend on scan cadence. Improve scan frequency before trusting fast exits.",
            "Inspect replay examples for changed trades before applying any real management rule.",
            "Treat P/L improvements on small samples as hypotheses, not conclusions. Astonishingly, math still matters."
        ],
        "research_focus_next": [
            "Confirm whether heavy no-relief exits reduce drawdown without cutting later winners.",
            "Check whether clean-favourable profit protection leaves too much upside behind.",
            "Compare UK/IE-only behaviour before adding international markets."
        ]
    }


def main() -> None:
    source = load_detail()
    scenarios = [
        "baseline_actual",
        "scratch_heavy_no_relief_90s",
        "scratch_no_relief_pressure_90s",
        "spread_shock_escape_90s",
        "spread_or_depth_escape_90s",
        "profit_protect_clean_90s",
        "survival_guard_v1",
        "survival_guard_v2_conservative",
    ]
    rows: List[Dict[str, Any]] = []
    for _, row in source.iterrows():
        base_info = {
            "trade_id": row.get("trade_id"),
            "opened_time_utc": row.get("opened_time_utc"),
            "event_name": row.get("event_name"),
            "market_name": row.get("market_name"),
            "runner_name": row.get("runner_name"),
            "actual_result": row.get("actual_result"),
            "actual_net_profit": row.get("actual_net_profit"),
            "entry_price": row.get("entry_price"),
            "early_monitor_profile": row.get("early_monitor_profile"),
            "early_behaviour_risk_score": row.get("early_behaviour_risk_score"),
            "max_favourable_ticks_90s": row.get("max_favourable_ticks_90s"),
            "max_adverse_ticks_90s": row.get("max_adverse_ticks_90s"),
            "spread_widened_by_90s": row.get("spread_widened_by_90s"),
            "depth_fade_percent_90s": row.get("depth_fade_percent_90s"),
        }
        for scenario in scenarios:
            result, pnl, reason = run_scenario(row, scenario)
            out = dict(base_info)
            out.update({
                "scenario": scenario,
                "scenario_result": result,
                "scenario_pnl": pnl,
                "scenario_outcome": classify_outcome(result, pnl),
                "scenario_reason": reason,
                "changed_from_baseline": reason != "baseline_actual_result",
                "pnl_delta_vs_actual": round(float(pnl) - float(row.get("actual_net_profit", 0) or 0), 3),
            })
            rows.append(out)
    detail = pd.DataFrame(rows)
    summary = build_summary(detail)
    rules = build_rule_diagnostics(source, detail)
    recommendations = build_recommendations(summary, rules, len(source))

    write_outputs(detail, OUT_DETAIL)
    write_outputs(summary, OUT_SUMMARY)
    write_outputs(rules, OUT_RULES)
    write_json(recommendations, OUT_RECOMMENDATIONS)

    print("\n" + "=" * 80)
    print("ADAPTIVE SURVIVAL MANAGEMENT SIMULATION v12.8")
    print("=" * 80)
    print(f"Trades analysed: {len(source)}")
    print("\nScenario summary:")
    print(summary.to_string(index=False) if not summary.empty else "No summary produced.")
    print("\nSaved:")
    print(f"- {OUT_DETAIL}")
    print(f"- {OUT_SUMMARY}")
    print(f"- {OUT_RULES}")
    print(f"- {OUT_RECOMMENDATIONS}")


if __name__ == "__main__":
    main()
