from __future__ import annotations

from pathlib import Path
import json
from datetime import datetime, timezone
import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

OUT_DETAIL = ROOT / "behavioural_state_detail.csv"
OUT_SUMMARY = ROOT / "behavioural_state_summary.csv"
OUT_RULES = ROOT / "behavioural_state_rule_map.csv"
OUT_RECS = ROOT / "behavioural_state_recommendations.json"

INPUTS = {
    "composite": ROOT / "composite_behaviour_detail.csv",
    "early": ROOT / "early_behaviour_monitor_detail.csv",
    "replay": ROOT / "trade_replay_detail.csv",
    "survival": ROOT / "adaptive_survival_management_detail.csv",
    "paper_link": ROOT / "paper_trade_entry_behaviour_link.csv",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def read_csv_if_exists(path: Path) -> pd.DataFrame:
    if path.exists():
        return pd.read_csv(path)
    alt = ROOT / "Exports" / path.name
    if alt.exists():
        return pd.read_csv(alt)
    return pd.DataFrame()


def normalise_trade_id(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()
    for col in ["paper_trade_id", "trade_id", "id", "paper_id"]:
        if col in df.columns:
            df["paper_trade_id"] = pd.to_numeric(df[col], errors="coerce")
            return df
    return df


def first_present(row, names, default=None):
    for name in names:
        if name in row and pd.notna(row[name]):
            return row[name]
    return default


def load_merged() -> pd.DataFrame:
    frames = {k: normalise_trade_id(read_csv_if_exists(v)) for k, v in INPUTS.items()}
    base = None

    for name, df in frames.items():
        if df.empty or "paper_trade_id" not in df.columns:
            continue

        df = df.copy().dropna(subset=["paper_trade_id"])
        df["paper_trade_id"] = df["paper_trade_id"].astype(int)

        keep_raw = {
            "paper_trade_id", "event_name", "market_name", "runner_name",
            "opened_time_utc", "entry_price", "actual_result", "actual_net_profit",
        }
        rename = {c: f"{name}_{c}" for c in df.columns if c not in keep_raw}
        df = df.rename(columns=rename)

        if base is None:
            base = df
        else:
            base = base.merge(df, on="paper_trade_id", how="outer", suffixes=("", f"_{name}"))

    return base if base is not None else pd.DataFrame()


def classify_state(row) -> tuple[str, str, int]:
    composite_type = str(first_present(row, [
        "composite_composite_behaviour_type", "composite_behaviour_type",
    ], "")).upper()

    early_profile = str(first_present(row, [
        "early_early_monitor_profile", "early_monitor_profile",
    ], "")).upper()

    replay_path = str(first_present(row, [
        "replay_path_type", "path_type",
    ], "")).upper()

    def num(names, default=0.0):
        v = pd.to_numeric(first_present(row, names, default), errors="coerce")
        return float(v) if pd.notna(v) else default

    mfe = num(["composite_mfe_ticks", "composite_max_favourable_ticks", "early_mfe_90s", "replay_max_favourable_ticks"])
    mae = num(["composite_mae_ticks", "composite_max_adverse_ticks", "early_mae_90s", "replay_max_adverse_ticks"])
    spread_widened = num(["early_spread_widened_90s", "composite_spread_widened_by", "replay_max_spread_widened_by"])
    depth_fade = num(["early_depth_fade_90s", "composite_depth_fade_percent"])

    risk = 0
    if "FALSE_POSITIVE" in composite_type or "NO_RELIEF" in composite_type:
        risk += 45
    if "HEAVY_NO_RELIEF" in early_profile:
        risk += 50
    elif "NO_RELIEF" in early_profile:
        risk += 30
    if "SPREAD_SHOCK" in early_profile or "SPREAD_SHOCK" in composite_type:
        risk += 35
    if spread_widened >= 2:
        risk += 25
    if depth_fade >= 35:
        risk += 15
    if mae <= -2:
        risk += 20
    if mfe <= 0 and mae < 0:
        risk += 20

    if "ELITE_FAST_CLEAN" in composite_type:
        risk -= 45
    elif "CLEAN_CONTINUATION" in composite_type:
        risk -= 35
    if "CLEAN_TARGET" in replay_path or "TARGET_FIRST" in replay_path:
        risk -= 20
    if mfe >= 1 and mae >= 0:
        risk -= 15

    risk = int(max(0, min(100, risk)))

    if "ELITE_FAST_CLEAN" in composite_type:
        state = "ELITE_CONTINUATION"
    elif "CLEAN_CONTINUATION" in composite_type or "FAST_CLEAN_TARGET" in replay_path or "CLEAN_TARGET" in replay_path:
        state = "CLEAN_CONTINUATION"
    elif "HEAVY_NO_RELIEF" in early_profile or ("FALSE_POSITIVE" in composite_type and mae <= -2):
        state = "HEAVY_NO_RELIEF_COLLAPSE"
    elif "FALSE_POSITIVE" in composite_type or "NO_RELIEF" in composite_type:
        state = "NO_RELIEF_TRAP"
    elif "SPREAD_SHOCK" in early_profile or spread_widened >= 2:
        state = "SPREAD_SHOCK_RISK"
    elif depth_fade >= 35:
        state = "LIQUIDITY_FADE_RISK"
    elif mfe >= 1 and mae >= 0:
        state = "STABLE_POSITIVE_RESPONSE"
    elif mae <= -1 and mfe <= 0:
        state = "EARLY_ADVERSE_PRESSURE"
    else:
        state = "NEUTRAL_UNRESOLVED"

    if risk >= 70:
        confidence = "HIGH_DANGER"
    elif risk >= 45:
        confidence = "MEDIUM_DANGER"
    elif state in ["ELITE_CONTINUATION", "CLEAN_CONTINUATION"] and risk <= 20:
        confidence = "HIGH_POSITIVE"
    elif risk <= 20:
        confidence = "LOW_RISK"
    else:
        confidence = "UNCERTAIN"

    return state, confidence, risk


def build_rule_map() -> pd.DataFrame:
    rows = [
        ("ELITE_CONTINUATION", "Fast clean favourable path with minimal adverse pressure.", "Study for future hold/profit-protect logic. Do not auto-activate yet."),
        ("CLEAN_CONTINUATION", "Generally favourable continuation behaviour.", "Candidate for positive state validation and future management rules."),
        ("NO_RELIEF_TRAP", "Trade gives little or no favourable relief and behaves like a false positive.", "Candidate for future early scratch/cut research."),
        ("HEAVY_NO_RELIEF_COLLAPSE", "Severe adverse pressure with no favourable response.", "High-priority danger state. Validate across more sessions."),
        ("SPREAD_SHOCK_RISK", "Spread widens materially after entry.", "Candidate for future defensive exit research."),
        ("LIQUIDITY_FADE_RISK", "Visible depth support weakens after entry.", "Monitor with region and liquidity segmentation."),
        ("STABLE_POSITIVE_RESPONSE", "Early positive movement without meaningful heat.", "Watch as possible transition state into clean continuation."),
        ("EARLY_ADVERSE_PRESSURE", "Early heat without favourable response.", "Potential warning state, but needs more samples."),
        ("NEUTRAL_UNRESOLVED", "No decisive state detected.", "Do not infer too much. Keep collecting data."),
    ]
    return pd.DataFrame(rows, columns=["state", "meaning", "research_action"])


def summarise(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()

    if "actual_net_profit" not in detail.columns:
        possible = [c for c in detail.columns if c.endswith("actual_net_profit")]
        detail["actual_net_profit"] = pd.to_numeric(detail[possible[0]], errors="coerce").fillna(0) if possible else 0.0

    detail["actual_net_profit"] = pd.to_numeric(detail["actual_net_profit"], errors="coerce").fillna(0)

    rows = []
    for state, group in detail.groupby("behavioural_state"):
        wins = group[group["actual_net_profit"] > 0]
        losses = group[group["actual_net_profit"] < 0]
        trades = len(group)
        rows.append({
            "behavioural_state": state,
            "trades": trades,
            "wins": len(wins),
            "losses": len(losses),
            "flats_or_open": int((group["actual_net_profit"] == 0).sum()),
            "strike_rate": round(len(wins) / trades * 100, 1) if trades else 0,
            "loss_rate": round(len(losses) / trades * 100, 1) if trades else 0,
            "total_pnl": round(float(group["actual_net_profit"].sum()), 3),
            "avg_pnl": round(float(group["actual_net_profit"].mean()), 4),
            "avg_state_risk": round(float(group["state_risk_score"].mean()), 1),
            "dominant_confidence": group["state_confidence"].mode().iloc[0] if not group["state_confidence"].mode().empty else "",
        })

    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["total_pnl", "avg_pnl"], ascending=[False, False])
    return out


def build_recommendations(summary: pd.DataFrame) -> dict:
    recs = {
        "generated_from": "v13_4_behavioural_state_engine",
        "created_utc": utc_now(),
        "note": "Research-only behavioural state classification. No scanner or paper execution logic is changed.",
        "top_positive_states": [],
        "top_danger_states": [],
        "recommendations": [
            "Use this state model as the single behavioural vocabulary across dashboards and future simulations.",
            "Do not activate state-based exits until states remain stable across multiple sessions and days.",
            "Prioritise validating NO_RELIEF_TRAP, HEAVY_NO_RELIEF_COLLAPSE and SPREAD_SHOCK_RISK.",
            "Keep session-based paper tracking active so future state results are not mixed with legacy trades.",
        ],
    }
    if not summary.empty:
        recs["top_positive_states"] = summary.sort_values("avg_pnl", ascending=False).head(5).to_dict(orient="records")
        recs["top_danger_states"] = summary.sort_values("avg_pnl", ascending=True).head(5).to_dict(orient="records")
    return recs


def main():
    print("=" * 80)
    print("BEHAVIOURAL STATE ENGINE v13.4")
    print("=" * 80)

    merged = load_merged()
    if merged.empty:
        raise SystemExit("No trade behaviour inputs found. Run replay/composite/early behaviour engines first.")

    states = merged.apply(classify_state, axis=1, result_type="expand")
    merged["behavioural_state"] = states[0]
    merged["state_confidence"] = states[1]
    merged["state_risk_score"] = states[2]

    summary = summarise(merged)
    rules = build_rule_map()
    recs = build_recommendations(summary)

    merged.to_csv(OUT_DETAIL, index=False)
    summary.to_csv(OUT_SUMMARY, index=False)
    rules.to_csv(OUT_RULES, index=False)
    OUT_RECS.write_text(json.dumps(recs, indent=2, default=str), encoding="utf-8")

    print(f"Trades classified: {len(merged)}")
    print("\\nState summary:")
    print(summary.to_string(index=False) if not summary.empty else "No summary produced.")
    print("\\nSaved:")
    print(f"- {OUT_DETAIL.name}")
    print(f"- {OUT_SUMMARY.name}")
    print(f"- {OUT_RULES.name}")
    print(f"- {OUT_RECS.name}")


if __name__ == "__main__":
    main()
