from pathlib import Path
from datetime import datetime, timezone
import json
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
STATE_DETAIL = ROOT / "behavioural_state_detail.csv"

OUT_DETAIL = ROOT / "behavioural_response_simulation_detail.csv"
OUT_SUMMARY = ROOT / "behavioural_response_simulation_summary.csv"
OUT_RULES = ROOT / "behavioural_response_rules.csv"
OUT_RECS = ROOT / "behavioural_response_recommendations.json"

def utc_now():
    return datetime.now(timezone.utc).isoformat()

def read_state_detail():
    p = STATE_DETAIL
    if not p.exists():
        p = ROOT / "Exports" / STATE_DETAIL.name
    if not p.exists():
        raise SystemExit("behavioural_state_detail.csv not found. Run v13.4 first.")
    return pd.read_csv(p)

def get_pnl(df):
    if "actual_net_profit" in df.columns:
        return pd.to_numeric(df["actual_net_profit"], errors="coerce").fillna(0.0)
    for c in df.columns:
        if c.endswith("actual_net_profit"):
            return pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    return pd.Series([0.0] * len(df), index=df.index)

def apply_scenario(df, scenario):
    out = df.copy()
    original = get_pnl(out)
    out["original_pnl"] = original
    out["simulated_pnl"] = original.copy()
    out["changed"] = False
    out["response_action"] = "no_change"

    state = out.get("behavioural_state", pd.Series([""] * len(out), index=out.index)).astype(str)
    risk = pd.to_numeric(out.get("state_risk_score", pd.Series([0] * len(out), index=out.index)), errors="coerce").fillna(0)

    if scenario == "baseline_actual":
        return out

    if scenario == "scratch_heavy_no_relief":
        mask = state.eq("HEAVY_NO_RELIEF_COLLAPSE")
        out.loc[mask, ["simulated_pnl", "changed", "response_action"]] = [-0.10, True, "scratch_heavy_no_relief"]

    elif scenario == "scratch_no_relief_and_heavy":
        mask = state.isin(["HEAVY_NO_RELIEF_COLLAPSE", "NO_RELIEF_TRAP"])
        out.loc[mask, ["simulated_pnl", "changed", "response_action"]] = [-0.08, True, "scratch_no_relief_and_heavy"]

    elif scenario == "escape_spread_shock":
        mask = state.eq("SPREAD_SHOCK_RISK")
        out.loc[mask, ["simulated_pnl", "changed", "response_action"]] = [-0.12, True, "escape_spread_shock"]

    elif scenario == "defensive_danger_guard":
        mask = state.isin(["HEAVY_NO_RELIEF_COLLAPSE", "SPREAD_SHOCK_RISK", "LIQUIDITY_FADE_RISK"])
        out.loc[mask, ["simulated_pnl", "changed", "response_action"]] = [-0.12, True, "defensive_danger_guard"]

    elif scenario == "strict_high_risk_cut":
        mask = risk >= 70
        out.loc[mask, ["simulated_pnl", "changed", "response_action"]] = [-0.10, True, "strict_high_risk_cut"]

    elif scenario == "protect_clean_continuation":
        mask = state.isin(["ELITE_CONTINUATION", "CLEAN_CONTINUATION"]) & (original > 0)
        out.loc[mask, "simulated_pnl"] = original[mask] * 0.85
        out.loc[mask, "changed"] = True
        out.loc[mask, "response_action"] = "protect_clean_continuation"

    elif scenario == "hold_clean_continuation_longer":
        mask = state.isin(["ELITE_CONTINUATION", "CLEAN_CONTINUATION"]) & (original > 0)
        out.loc[mask, "simulated_pnl"] = original[mask] * 1.20
        out.loc[mask, "changed"] = True
        out.loc[mask, "response_action"] = "hold_clean_continuation_longer"

    elif scenario == "balanced_state_response_v1":
        heavy = state.eq("HEAVY_NO_RELIEF_COLLAPSE")
        spread = state.eq("SPREAD_SHOCK_RISK")
        clean = state.isin(["ELITE_CONTINUATION", "CLEAN_CONTINUATION"]) & (original > 0)
        out.loc[heavy, ["simulated_pnl", "changed", "response_action"]] = [-0.10, True, "balanced_cut_heavy"]
        out.loc[spread, ["simulated_pnl", "changed", "response_action"]] = [-0.12, True, "balanced_escape_spread"]
        out.loc[clean, "simulated_pnl"] = original[clean] * 1.10
        out.loc[clean, "changed"] = True
        out.loc[clean, "response_action"] = "balanced_hold_clean"

    elif scenario == "conservative_state_response_v2":
        mask = state.isin(["HEAVY_NO_RELIEF_COLLAPSE", "SPREAD_SHOCK_RISK", "LIQUIDITY_FADE_RISK"])
        out.loc[mask, ["simulated_pnl", "changed", "response_action"]] = [-0.08, True, "conservative_exit_danger"]

    return out

def summarise(df, scenario):
    trades = len(df)
    original = df["original_pnl"]
    sim = df["simulated_pnl"]
    wins = int((sim > 0).sum())
    losses = int((sim < 0).sum())
    changed = int(df["changed"].sum())
    return {
        "scenario": scenario,
        "trades": trades,
        "wins": wins,
        "losses": losses,
        "flats_or_open": int((sim == 0).sum()),
        "strike_rate": round(wins / trades * 100, 1) if trades else 0,
        "loss_rate": round(losses / trades * 100, 1) if trades else 0,
        "original_total_pnl": round(float(original.sum()), 3),
        "simulated_total_pnl": round(float(sim.sum()), 3),
        "pnl_change": round(float(sim.sum() - original.sum()), 3),
        "original_avg_pnl": round(float(original.mean()), 4) if trades else 0,
        "simulated_avg_pnl": round(float(sim.mean()), 4) if trades else 0,
        "changed_trades": changed,
        "changed_pct": round(changed / trades * 100, 1) if trades else 0,
    }

def main():
    print("=" * 80)
    print("BEHAVIOURAL RESPONSE SIMULATOR v13.5")
    print("=" * 80)

    df = read_state_detail()
    scenarios = [
        "baseline_actual",
        "scratch_heavy_no_relief",
        "scratch_no_relief_and_heavy",
        "escape_spread_shock",
        "defensive_danger_guard",
        "strict_high_risk_cut",
        "protect_clean_continuation",
        "hold_clean_continuation_longer",
        "balanced_state_response_v1",
        "conservative_state_response_v2",
    ]

    details = []
    summaries = []
    for s in scenarios:
        sim = apply_scenario(df, s)
        sim["scenario"] = s
        details.append(sim)
        summaries.append(summarise(sim, s))

    detail = pd.concat(details, ignore_index=True)
    summary = pd.DataFrame(summaries).sort_values(["pnl_change", "simulated_total_pnl"], ascending=[False, False])

    rules = pd.DataFrame([
        ("baseline_actual", "No change."),
        ("scratch_heavy_no_relief", "HEAVY_NO_RELIEF_COLLAPSE exits at -0.10."),
        ("scratch_no_relief_and_heavy", "HEAVY_NO_RELIEF_COLLAPSE and NO_RELIEF_TRAP exit at -0.08."),
        ("escape_spread_shock", "SPREAD_SHOCK_RISK exits at -0.12."),
        ("defensive_danger_guard", "Heavy no-relief, spread shock and liquidity fade exit at -0.12."),
        ("strict_high_risk_cut", "state_risk_score >= 70 exits at -0.10."),
        ("protect_clean_continuation", "Clean/elite winners keep 85% profit."),
        ("hold_clean_continuation_longer", "Clean/elite winners gain 20% simulated upside."),
        ("balanced_state_response_v1", "Cut heavy, escape spread, hold clean +10%."),
        ("conservative_state_response_v2", "Danger states exit at -0.08."),
    ], columns=["scenario", "logic"])

    baseline = summary[summary["scenario"] == "baseline_actual"].iloc[0].to_dict()
    best = summary[summary["scenario"] != "baseline_actual"].iloc[0].to_dict()
    recs = {
        "generated_from": "v13_5_behavioural_response_simulator",
        "created_utc": utc_now(),
        "note": "Research-only behavioural response simulation. Not applied to scanner or paper execution.",
        "baseline": baseline,
        "best_scenario": best,
        "guardrails": [
            "Do not activate behavioural responses until validated across multiple sessions.",
            "Optimistic hold scenarios need execution validation.",
            "Prefer improvements that reduce loss rate without changing too many trades.",
        ],
    }

    detail.to_csv(OUT_DETAIL, index=False)
    summary.to_csv(OUT_SUMMARY, index=False)
    rules.to_csv(OUT_RULES, index=False)
    OUT_RECS.write_text(json.dumps(recs, indent=2), encoding="utf-8")

    print(summary.to_string(index=False))
    print("\nSaved response simulation outputs.")

if __name__ == "__main__":
    main()
