from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Tuple

import pandas as pd

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent if HERE.name.lower() == "engines" else HERE
EXPORTS_DIR = PROJECT_ROOT / "Exports"

DIAGNOSTICS_DETAIL = "behaviour_candidate_diagnostics_detail.csv"
DIAGNOSTICS_SUMMARY = "behaviour_candidate_diagnostics_summary.csv"
PAPER_TRADE_LINK = "paper_trade_entry_behaviour_link.csv"

OUTPUT_DETAIL = "candidate_risk_gate_simulation_detail.csv"
OUTPUT_SUMMARY = "candidate_risk_gate_simulation_summary.csv"
OUTPUT_RULES = "candidate_risk_gate_rules.csv"
OUTPUT_RECOMMENDATIONS = "candidate_risk_gate_recommendations.json"

SCHEMA_MARKER = "v12_6_candidate_risk_gate_simulation"


def output_path(name: str) -> Path:
    return PROJECT_ROOT / name


def mirror_to_exports(name: str) -> None:
    EXPORTS_DIR.mkdir(exist_ok=True)
    src = PROJECT_ROOT / name
    if src.exists():
        (EXPORTS_DIR / name).write_bytes(src.read_bytes())


def load_csv(name: str) -> pd.DataFrame:
    for path in [PROJECT_ROOT / name, EXPORTS_DIR / name]:
        if path.exists() and path.stat().st_size > 0:
            try:
                return pd.read_csv(path)
            except Exception:
                return pd.DataFrame()
    return pd.DataFrame()


def to_bool(series: pd.Series) -> pd.Series:
    if series.dtype == bool:
        return series.fillna(False)
    return series.astype(str).str.lower().isin(["true", "1", "yes", "y"])


def ensure_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    defaults = {
        "behaviour_candidate_profile": "UNKNOWN_PROFILE",
        "behaviour_risk_band": "UNKNOWN",
        "behaviour_false_positive_risk_score": 0.0,
        "behaviour_confidence_score": 100.0,
        "quality_score": 0.0,
        "quality_grade": "",
        "hit_1_tick_target": False,
        "hit_1_tick_stop": False,
        "observed_behaviour_proxy": "UNKNOWN",
        "final_ticks": 0.0,
        "max_favourable_ticks": 0.0,
        "max_adverse_ticks": 0.0,
        "spread_percent": 0.0,
        "spread_ticks": 999.0,
        "momentum_ticks": 0.0,
        "acceleration_ticks": 0.0,
        "minutes_to_start": 999.0,
        "best_back": 0.0,
        "total_matched": 0.0,
        "back_size": 0.0,
        "lay_size": 0.0,
        "risk_behaviour_diagnostic_flags": "",
        "positive_behaviour_diagnostic_flags": "",
    }
    for col, default in defaults.items():
        if col not in df.columns:
            df[col] = default

    numeric_cols = [
        "behaviour_false_positive_risk_score", "behaviour_confidence_score", "quality_score",
        "final_ticks", "max_favourable_ticks", "max_adverse_ticks", "spread_percent", "spread_ticks",
        "momentum_ticks", "acceleration_ticks", "minutes_to_start", "best_back", "total_matched",
        "back_size", "lay_size",
    ]
    for col in numeric_cols:
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)

    df["hit_1_tick_target"] = to_bool(df["hit_1_tick_target"])
    df["hit_1_tick_stop"] = to_bool(df["hit_1_tick_stop"])
    df["observed_behaviour_proxy"] = df["observed_behaviour_proxy"].astype(str)
    df["behaviour_candidate_profile"] = df["behaviour_candidate_profile"].astype(str)
    df["behaviour_risk_band"] = df["behaviour_risk_band"].astype(str)
    df["risk_behaviour_diagnostic_flags"] = df["risk_behaviour_diagnostic_flags"].astype(str)
    df["positive_behaviour_diagnostic_flags"] = df["positive_behaviour_diagnostic_flags"].astype(str)
    return df


def stop_no_relief(df: pd.DataFrame) -> pd.Series:
    return df["observed_behaviour_proxy"].astype(str).eq("STOP_FIRST_NO_RELIEF_PROXY")


def clean_target(df: pd.DataFrame) -> pd.Series:
    return df["observed_behaviour_proxy"].astype(str).eq("CLEAN_TARGET_PROXY")


def contains_flag(df: pd.DataFrame, text: str) -> pd.Series:
    return df["risk_behaviour_diagnostic_flags"].str.contains(text, case=False, na=False)


def build_gate_definitions() -> List[Tuple[str, str, Callable[[pd.DataFrame], pd.Series]]]:
    """Return candidate gate simulations.

    The callable returns True for rows that would be KEPT by the simulated gate.
    These are research-only gates. They do not alter scanner logic. Civilisation limps on.
    """
    return [
        (
            "baseline_no_gate",
            "No candidate filtering. Current research population baseline.",
            lambda df: pd.Series(True, index=df.index),
        ),
        (
            "block_very_high_risk_band",
            "Block only VERY_HIGH behaviour-risk candidates.",
            lambda df: ~df["behaviour_risk_band"].eq("VERY_HIGH"),
        ),
        (
            "block_high_and_very_high_risk_bands",
            "Block HIGH and VERY_HIGH behaviour-risk candidates.",
            lambda df: ~df["behaviour_risk_band"].isin(["HIGH", "VERY_HIGH"]),
        ),
        (
            "block_high_spread_percent",
            "Block candidates flagged with high spread percentage.",
            lambda df: ~contains_flag(df, "high_spread_percent"),
        ),
        (
            "block_wide_spread",
            "Block candidates flagged with wide spread.",
            lambda df: ~contains_flag(df, "wide_spread"),
        ),
        (
            "block_spread_and_momentum_risk_profile",
            "Block candidates where spread risk and weak/no momentum appear together.",
            lambda df: ~df["behaviour_candidate_profile"].eq("SPREAD_AND_MOMENTUM_RISK"),
        ),
        (
            "block_weak_momentum_high_risk",
            "Block weak-momentum candidates only when behaviour risk is HIGH or VERY_HIGH.",
            lambda df: ~(
                df["behaviour_candidate_profile"].eq("WEAK_MOMENTUM_PROFILE")
                & df["behaviour_risk_band"].isin(["HIGH", "VERY_HIGH"])
            ),
        ),
        (
            "block_liquidity_support_high_risk",
            "Block liquidity-support risk candidates when behaviour risk is HIGH or VERY_HIGH.",
            lambda df: ~(
                df["behaviour_candidate_profile"].eq("LIQUIDITY_SUPPORT_RISK")
                & df["behaviour_risk_band"].isin(["HIGH", "VERY_HIGH"])
            ),
        ),
        (
            "allow_low_risk_only",
            "Keep only LOW behaviour-risk candidates.",
            lambda df: df["behaviour_risk_band"].eq("LOW"),
        ),
        (
            "allow_low_or_medium_risk_only",
            "Keep only LOW or MEDIUM behaviour-risk candidates.",
            lambda df: df["behaviour_risk_band"].isin(["LOW", "MEDIUM"]),
        ),
        (
            "allow_clean_or_momentum_profiles_only",
            "Keep clean-continuation and momentum-continuation profiles only.",
            lambda df: df["behaviour_candidate_profile"].isin([
                "CLEAN_CONTINUATION_PROFILE",
                "MOMENTUM_CONTINUATION_PROFILE",
            ]),
        ),
        (
            "require_core_window_or_odds_strength",
            "Keep candidates that either match 15_to_10 timing or 3_to_6 odds strength.",
            lambda df: (
                df["minutes_to_start"].between(10, 15, inclusive="both")
                | df["best_back"].between(3, 6, inclusive="both")
            ),
        ),
        (
            "require_core_window_and_odds_strength",
            "Keep candidates matching both 15_to_10 timing and 3_to_6 odds strength.",
            lambda df: (
                df["minutes_to_start"].between(10, 15, inclusive="both")
                & df["best_back"].between(3, 6, inclusive="both")
            ),
        ),
        (
            "balanced_behaviour_gate_v1",
            "Block severe spread/momentum/liquidity risk while allowing LOW/MEDIUM general risk.",
            lambda df: (
                ~df["behaviour_risk_band"].eq("VERY_HIGH")
                & ~df["behaviour_candidate_profile"].eq("SPREAD_AND_MOMENTUM_RISK")
                & ~(contains_flag(df, "high_spread_percent") & contains_flag(df, "weak_or_no_momentum"))
                & ~(
                    df["behaviour_candidate_profile"].eq("LIQUIDITY_SUPPORT_RISK")
                    & df["behaviour_risk_band"].isin(["HIGH", "VERY_HIGH"])
                )
            ),
        ),
    ]


def metrics_for(group: pd.DataFrame) -> Dict[str, float]:
    if group.empty:
        return {
            "signals": 0,
            "target_1_rate": 0.0,
            "stop_1_rate": 0.0,
            "clean_target_proxy_rate": 0.0,
            "stop_first_no_relief_proxy_rate": 0.0,
            "avg_final_ticks": 0.0,
            "avg_mfe_ticks": 0.0,
            "avg_mae_ticks": 0.0,
            "avg_false_positive_risk": 0.0,
            "avg_quality_score": 0.0,
        }
    return {
        "signals": int(len(group)),
        "target_1_rate": round(float(group["hit_1_tick_target"].mean()) * 100, 1),
        "stop_1_rate": round(float(group["hit_1_tick_stop"].mean()) * 100, 1),
        "clean_target_proxy_rate": round(float(clean_target(group).mean()) * 100, 1),
        "stop_first_no_relief_proxy_rate": round(float(stop_no_relief(group).mean()) * 100, 1),
        "avg_final_ticks": round(float(group["final_ticks"].mean()), 2),
        "avg_mfe_ticks": round(float(group["max_favourable_ticks"].mean()), 2),
        "avg_mae_ticks": round(float(group["max_adverse_ticks"].mean()), 2),
        "avg_false_positive_risk": round(float(group["behaviour_false_positive_risk_score"].mean()), 1),
        "avg_quality_score": round(float(group["quality_score"].mean()), 1),
    }


def scenario_score(row: Dict[str, float]) -> float:
    # Research ranking only. Rewards improvement while penalising throwing away most of the sample.
    kept_pct = row.get("kept_pct", 0.0)
    if kept_pct <= 0:
        return -999.0
    score = 0.0
    score += row.get("target_rate_change", 0.0) * 1.5
    score -= row.get("stop_no_relief_rate_change", 0.0) * 2.0
    score += row.get("avg_final_ticks_change", 0.0) * 8.0
    score -= max(0.0, 35.0 - kept_pct) * 0.4
    score -= max(0.0, 10.0 - row.get("kept_signals", 0.0)) * 2.0
    return round(score, 2)


def build_simulation(detail: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict]:
    detail = ensure_columns(detail)

    # Use rows with future outcome where possible. If all rows are unresolved, still emit structure.
    valid = detail[~detail["observed_behaviour_proxy"].eq("NO_FUTURE_DATA")].copy()
    if valid.empty:
        valid = detail.copy()

    baseline = metrics_for(valid)
    rows = []
    detail_rows = []
    rule_rows = []

    for gate_name, description, keep_func in build_gate_definitions():
        try:
            keep_mask = keep_func(valid).fillna(False).astype(bool)
        except Exception as exc:
            rows.append({
                "gate_name": gate_name,
                "description": description,
                "error": str(exc),
                "base_signals": len(valid),
                "kept_signals": 0,
                "blocked_signals": len(valid),
                "kept_pct": 0.0,
                "target_1_rate_after": 0.0,
                "stop_1_rate_after": 0.0,
                "stop_first_no_relief_rate_after": 0.0,
                "simulation_score": -999.0,
            })
            continue

        kept = valid[keep_mask].copy()
        blocked = valid[~keep_mask].copy()
        kept_metrics = metrics_for(kept)
        blocked_metrics = metrics_for(blocked)

        row = {
            "gate_name": gate_name,
            "description": description,
            "error": "",
            "base_signals": baseline["signals"],
            "kept_signals": kept_metrics["signals"],
            "blocked_signals": blocked_metrics["signals"],
            "kept_pct": round((kept_metrics["signals"] / baseline["signals"] * 100), 1) if baseline["signals"] else 0.0,
            "target_1_rate_before": baseline["target_1_rate"],
            "target_1_rate_after": kept_metrics["target_1_rate"],
            "target_rate_change": round(kept_metrics["target_1_rate"] - baseline["target_1_rate"], 1),
            "stop_1_rate_before": baseline["stop_1_rate"],
            "stop_1_rate_after": kept_metrics["stop_1_rate"],
            "stop_rate_change": round(kept_metrics["stop_1_rate"] - baseline["stop_1_rate"], 1),
            "clean_target_proxy_before": baseline["clean_target_proxy_rate"],
            "clean_target_proxy_after": kept_metrics["clean_target_proxy_rate"],
            "clean_target_proxy_change": round(kept_metrics["clean_target_proxy_rate"] - baseline["clean_target_proxy_rate"], 1),
            "stop_first_no_relief_before": baseline["stop_first_no_relief_proxy_rate"],
            "stop_first_no_relief_after": kept_metrics["stop_first_no_relief_proxy_rate"],
            "stop_no_relief_rate_change": round(kept_metrics["stop_first_no_relief_proxy_rate"] - baseline["stop_first_no_relief_proxy_rate"], 1),
            "avg_final_ticks_before": baseline["avg_final_ticks"],
            "avg_final_ticks_after": kept_metrics["avg_final_ticks"],
            "avg_final_ticks_change": round(kept_metrics["avg_final_ticks"] - baseline["avg_final_ticks"], 2),
            "avg_mfe_ticks_after": kept_metrics["avg_mfe_ticks"],
            "avg_mae_ticks_after": kept_metrics["avg_mae_ticks"],
            "avg_false_positive_risk_after": kept_metrics["avg_false_positive_risk"],
            "blocked_target_1_rate": blocked_metrics["target_1_rate"],
            "blocked_stop_1_rate": blocked_metrics["stop_1_rate"],
            "blocked_stop_first_no_relief_rate": blocked_metrics["stop_first_no_relief_proxy_rate"],
            "blocked_avg_final_ticks": blocked_metrics["avg_final_ticks"],
        }
        row["simulation_score"] = scenario_score(row)
        rows.append(row)

        # Detail tagging for sample inspection.
        tagged = valid.copy()
        tagged["gate_name"] = gate_name
        tagged["gate_action"] = ["KEEP" if x else "BLOCK" for x in keep_mask]
        detail_cols = [
            "gate_name", "gate_action", "behaviour_candidate_profile", "behaviour_risk_band",
            "behaviour_false_positive_risk_score", "quality_score", "quality_grade",
            "hit_1_tick_target", "hit_1_tick_stop", "observed_behaviour_proxy", "final_ticks",
            "max_favourable_ticks", "max_adverse_ticks", "minutes_to_start", "best_back",
            "spread_ticks", "spread_percent", "momentum_ticks", "acceleration_ticks",
            "total_matched", "risk_behaviour_diagnostic_flags", "positive_behaviour_diagnostic_flags",
            "event_name", "market_name", "runner_name", "scan_time_utc", "market_id", "selection_id",
        ]
        present = [c for c in detail_cols if c in tagged.columns]
        detail_rows.append(tagged[present])

        rule_rows.append({
            "gate_name": gate_name,
            "description": description,
            "recommended_use": "research_only",
            "kept_signals": row["kept_signals"],
            "blocked_signals": row["blocked_signals"],
            "target_rate_change": row["target_rate_change"],
            "stop_no_relief_rate_change": row["stop_no_relief_rate_change"],
            "avg_final_ticks_change": row["avg_final_ticks_change"],
            "simulation_score": row["simulation_score"],
            "caution": "Do not apply to live or paper scanner until stable over multiple research runs.",
        })

    summary = pd.DataFrame(rows)
    if not summary.empty:
        summary = summary.sort_values(["simulation_score", "target_rate_change", "kept_signals"], ascending=[False, False, False])

    detail_out = pd.concat(detail_rows, ignore_index=True) if detail_rows else pd.DataFrame()
    rules = pd.DataFrame(rule_rows)
    if not rules.empty:
        rules = rules.sort_values("simulation_score", ascending=False)

    best = summary.iloc[0].to_dict() if not summary.empty else {}
    recommendations = {
        "generated_from": SCHEMA_MARKER,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "note": "Research-only gate simulation. These gates are not applied to the scanner.",
        "baseline": baseline,
        "best_simulated_gate": best,
        "guardrails": [
            "Require repeated improvement over multiple research runs before applying any gate to paper entries.",
            "Avoid gates that keep too few signals unless the improvement is overwhelming.",
            "Inspect blocked candidates manually in the dashboard before turning a simulation into a real rule.",
            "Regional separation should be checked before any future live or paper gate activation.",
        ],
    }
    return detail_out, summary, rules, recommendations


def build_trade_link_simulation() -> pd.DataFrame:
    trade_link = load_csv(PAPER_TRADE_LINK)
    if trade_link.empty:
        return pd.DataFrame()
    trade_link = ensure_columns(trade_link)
    rows = []
    baseline = metrics_for(trade_link)
    for gate_name, description, keep_func in build_gate_definitions():
        try:
            keep_mask = keep_func(trade_link).fillna(False).astype(bool)
        except Exception:
            continue
        kept = trade_link[keep_mask]
        blocked = trade_link[~keep_mask]
        kept_m = metrics_for(kept)
        blocked_m = metrics_for(blocked)
        row = {
            "gate_name": gate_name,
            "description": description,
            "paper_trades_before": baseline["signals"],
            "paper_trades_kept": kept_m["signals"],
            "paper_trades_blocked": blocked_m["signals"],
            "kept_pct": round(kept_m["signals"] / baseline["signals"] * 100, 1) if baseline["signals"] else 0,
            "target_1_rate_before": baseline["target_1_rate"],
            "target_1_rate_after": kept_m["target_1_rate"],
            "target_rate_change": round(kept_m["target_1_rate"] - baseline["target_1_rate"], 1),
            "stop_no_relief_rate_before": baseline["stop_first_no_relief_proxy_rate"],
            "stop_no_relief_rate_after": kept_m["stop_first_no_relief_proxy_rate"],
            "stop_no_relief_rate_change": round(kept_m["stop_first_no_relief_proxy_rate"] - baseline["stop_first_no_relief_proxy_rate"], 1),
            "avg_final_ticks_before": baseline["avg_final_ticks"],
            "avg_final_ticks_after": kept_m["avg_final_ticks"],
            "avg_final_ticks_change": round(kept_m["avg_final_ticks"] - baseline["avg_final_ticks"], 2),
        }
        rows.append(row)
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["target_rate_change", "avg_final_ticks_change", "paper_trades_kept"], ascending=[False, False, False])
    return out


def main() -> None:
    detail = load_csv(DIAGNOSTICS_DETAIL)
    if detail.empty:
        raise SystemExit(
            "behaviour_candidate_diagnostics_detail.csv not found. Run run_v12_5_behaviour_candidate_diagnostics.bat first."
        )

    sim_detail, sim_summary, rules, recommendations = build_simulation(detail)
    paper_trade_sim = build_trade_link_simulation()

    sim_detail.to_csv(output_path(OUTPUT_DETAIL), index=False)
    sim_summary.to_csv(output_path(OUTPUT_SUMMARY), index=False)
    rules.to_csv(output_path(OUTPUT_RULES), index=False)
    output_path(OUTPUT_RECOMMENDATIONS).write_text(json.dumps(recommendations, indent=2, default=str), encoding="utf-8")
    if not paper_trade_sim.empty:
        paper_trade_sim.to_csv(output_path("candidate_risk_gate_paper_trade_simulation.csv"), index=False)

    for name in [
        OUTPUT_DETAIL, OUTPUT_SUMMARY, OUTPUT_RULES, OUTPUT_RECOMMENDATIONS,
        "candidate_risk_gate_paper_trade_simulation.csv",
    ]:
        mirror_to_exports(name)

    print("\n" + "=" * 80)
    print("CANDIDATE RISK GATE SIMULATION v12.6")
    print("=" * 80)
    print(f"Candidate diagnostic rows analysed: {len(detail)}")
    print(f"Gate scenarios tested: {len(sim_summary)}")

    if sim_summary.empty:
        print("No simulation summary produced.")
    else:
        print("\nTop simulated gates:")
        show_cols = [
            "gate_name", "kept_signals", "blocked_signals", "kept_pct",
            "target_1_rate_after", "target_rate_change", "stop_first_no_relief_after",
            "stop_no_relief_rate_change", "avg_final_ticks_after", "avg_final_ticks_change",
            "simulation_score",
        ]
        print(sim_summary[show_cols].head(12).to_string(index=False))

    if not paper_trade_sim.empty:
        print("\nPaper trade gate simulation available: candidate_risk_gate_paper_trade_simulation.csv")

    print("\nSaved:")
    print(f"- {OUTPUT_DETAIL}")
    print(f"- {OUTPUT_SUMMARY}")
    print(f"- {OUTPUT_RULES}")
    print(f"- {OUTPUT_RECOMMENDATIONS}")


if __name__ == "__main__":
    main()
