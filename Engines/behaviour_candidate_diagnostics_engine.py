
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent if HERE.name.lower() == "engines" else HERE
EXPORTS_DIR = PROJECT_ROOT / "Exports"
DB_PATH = PROJECT_ROOT / "betfair_trading_lab.db"

DETAIL_CSV = "behaviour_candidate_diagnostics_detail.csv"
SUMMARY_CSV = "behaviour_candidate_diagnostics_summary.csv"
RISK_FACTORS_CSV = "behaviour_candidate_risk_factors.csv"
TRADE_LINK_CSV = "paper_trade_entry_behaviour_link.csv"
RECOMMENDATIONS_JSON = "behaviour_candidate_diagnostics_recommendations.json"


def output_path(name: str) -> Path:
    return PROJECT_ROOT / name


def mirror_to_exports(name: str) -> None:
    EXPORTS_DIR.mkdir(exist_ok=True)
    src = PROJECT_ROOT / name
    if src.exists():
        dst = EXPORTS_DIR / name
        dst.write_bytes(src.read_bytes())


def load_csv(name: str) -> pd.DataFrame:
    for path in [PROJECT_ROOT / name, EXPORTS_DIR / name]:
        if path.exists() and path.stat().st_size > 0:
            try:
                return pd.read_csv(path)
            except Exception:
                return pd.DataFrame()
    return pd.DataFrame()


def to_num(df: pd.DataFrame, cols: List[str]) -> pd.DataFrame:
    df = df.copy()
    for col in cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def ensure_columns(df: pd.DataFrame, defaults: Dict[str, Any]) -> pd.DataFrame:
    """Add missing columns with safe defaults so older DB schemas do not crash diagnostics."""
    df = df.copy()
    for col, default in defaults.items():
        if col not in df.columns:
            df[col] = default
    return df


def bool_series(df: pd.DataFrame, col: str) -> pd.Series:
    if col not in df.columns:
        return pd.Series(False, index=df.index)
    s = df[col]
    if s.dtype == bool:
        return s.fillna(False)
    return s.astype(str).str.lower().isin(["true", "1", "yes", "y"])


def classify_observed(row: pd.Series) -> str:
    status = str(row.get("outcome_status", "")).upper()
    first = str(row.get("first_hit", "")).upper()
    hit_target = bool(row.get("hit_1_tick_target", False))
    hit_stop = bool(row.get("hit_1_tick_stop", False))
    max_fav = row.get("max_favourable_ticks", 0)
    max_adv = row.get("max_adverse_ticks", 0)
    try:
        max_fav = float(max_fav)
        max_adv = float(max_adv)
    except Exception:
        max_fav, max_adv = 0, 0

    if "NO_FUTURE" in status or "NO_HISTORY" in status:
        return "NO_FUTURE_DATA"
    if first.startswith("TARGET") and max_adv >= 0:
        return "CLEAN_TARGET_PROXY"
    if first.startswith("TARGET"):
        return "TARGET_FIRST_WITH_HEAT"
    if first.startswith("STOP") and max_fav <= 0:
        return "STOP_FIRST_NO_RELIEF_PROXY"
    if first.startswith("STOP"):
        return "STOP_FIRST_AFTER_RELIEF"
    if hit_target and not hit_stop:
        return "TARGET_EVENTUAL"
    if hit_stop and not hit_target:
        return "STOP_EVENTUAL"
    return "UNRESOLVED_OR_FLAT"


def add_diagnostics(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df
    df = df.copy()

    # v12.5.2 defensive schema support:
    # live candidates and older research CSVs do not always have every diagnostic column.
    # Missing columns are treated as neutral/unknown rather than fatal. Tiny mercy from pandas.
    df = ensure_columns(df, {
        "minutes_to_start": 999.0,
        "best_back": 0.0,
        "best_lay": 0.0,
        "spread_ticks": 999.0,
        "spread_percent": 999.0,
        "back_size": 0.0,
        "lay_size": 0.0,
        "total_matched": 0.0,
        "momentum_ticks": 0.0,
        "acceleration_ticks": 0.0,
        "quality_score": 0.0,
        "quality_grade": "",
        "max_favourable_ticks": 0.0,
        "max_adverse_ticks": 0.0,
        "final_ticks": 0.0,
        "time_to_1_tick_target_minutes": None,
        "hit_1_tick_target": False,
        "hit_1_tick_stop": False,
        "outcome_status": "",
        "first_hit": "",
    })

    df = to_num(df, [
        "minutes_to_start", "best_back", "best_lay", "spread_ticks", "spread_percent",
        "back_size", "lay_size", "total_matched", "momentum_ticks", "acceleration_ticks",
        "quality_score", "max_favourable_ticks", "max_adverse_ticks", "final_ticks",
        "time_to_1_tick_target_minutes",
    ])

    if "scan_time_utc" in df.columns:
        df["scan_time_utc"] = pd.to_datetime(df["scan_time_utc"], utc=True, errors="coerce")

    df["hit_1_tick_target"] = bool_series(df, "hit_1_tick_target")
    df["hit_1_tick_stop"] = bool_series(df, "hit_1_tick_stop")

    depth = df.get("back_size", 0).fillna(0) + df.get("lay_size", 0).fillna(0)
    df["visible_depth"] = depth

    df["flag_best_time_15_to_10"] = df["minutes_to_start"].between(10, 15, inclusive="both")
    df["flag_near_best_time_20_to_5"] = df["minutes_to_start"].between(5, 20, inclusive="both")
    df["flag_best_odds_3_to_6"] = df["best_back"].between(3, 6, inclusive="both")
    df["flag_tradeable_odds_2_to_12"] = df["best_back"].between(2, 12, inclusive="both")
    df["flag_one_tick_spread"] = df["spread_ticks"] <= 1
    df["flag_two_tick_or_less"] = df["spread_ticks"] <= 2
    df["flag_wide_spread"] = df["spread_ticks"] >= 3
    df["flag_high_spread_percent"] = df["spread_percent"] >= 5
    df["flag_momentum_2_plus"] = df["momentum_ticks"] >= 2
    df["flag_weak_or_no_momentum"] = df["momentum_ticks"].fillna(0) <= 0
    df["flag_acceleration_positive"] = df["acceleration_ticks"] > 0
    df["flag_acceleration_negative"] = df["acceleration_ticks"] < 0
    df["flag_strong_liquidity"] = df["total_matched"] >= 20000
    df["flag_weak_liquidity"] = df["total_matched"].fillna(0) < 5000
    df["flag_good_visible_depth"] = depth >= 100
    df["flag_weak_visible_depth"] = depth < 20

    grade = df.get("quality_grade", pd.Series("", index=df.index)).astype(str).str.upper()

    risk = pd.Series(0.0, index=df.index)
    risk += (~df["flag_near_best_time_20_to_5"]).astype(float) * 12
    risk += (~df["flag_tradeable_odds_2_to_12"]).astype(float) * 10
    risk += df["flag_wide_spread"].astype(float) * 22
    risk += df["flag_high_spread_percent"].astype(float) * 12
    risk += df["flag_weak_or_no_momentum"].astype(float) * 20
    risk += df["flag_acceleration_negative"].astype(float) * 12
    risk += df["flag_weak_liquidity"].astype(float) * 12
    risk += df["flag_weak_visible_depth"].astype(float) * 10
    risk += grade.isin(["D", "REJECT", "E", "F"]).astype(float) * 12
    risk -= df["flag_best_time_15_to_10"].astype(float) * 6
    risk -= df["flag_best_odds_3_to_6"].astype(float) * 6
    risk -= df["flag_momentum_2_plus"].astype(float) * 10
    risk -= df["flag_acceleration_positive"].astype(float) * 5
    risk -= df["flag_strong_liquidity"].astype(float) * 6
    risk -= df["flag_good_visible_depth"].astype(float) * 4
    risk -= grade.isin(["A"]).astype(float) * 4
    df["behaviour_false_positive_risk_score"] = risk.clip(0, 100).round(1)
    df["behaviour_confidence_score"] = (100 - df["behaviour_false_positive_risk_score"]).round(1)

    df["behaviour_risk_band"] = pd.cut(
        df["behaviour_false_positive_risk_score"],
        bins=[-1, 25, 45, 65, 100],
        labels=["LOW", "MEDIUM", "HIGH", "VERY_HIGH"],
    ).astype(str)

    def profile(row: pd.Series) -> str:
        if row["flag_wide_spread"] or row["flag_high_spread_percent"]:
            if row["flag_weak_or_no_momentum"]:
                return "SPREAD_AND_MOMENTUM_RISK"
            return "SPREAD_RISK_PROFILE"
        if row["flag_weak_liquidity"] or row["flag_weak_visible_depth"]:
            return "LIQUIDITY_SUPPORT_RISK"
        if row["flag_best_time_15_to_10"] and row["flag_best_odds_3_to_6"] and row["flag_momentum_2_plus"] and row["flag_two_tick_or_less"]:
            return "CLEAN_CONTINUATION_PROFILE"
        if row["flag_momentum_2_plus"] and row["flag_two_tick_or_less"]:
            return "MOMENTUM_CONTINUATION_PROFILE"
        if row["flag_weak_or_no_momentum"]:
            return "WEAK_MOMENTUM_PROFILE"
        return "NEUTRAL_RESEARCH_PROFILE"

    df["behaviour_candidate_profile"] = df.apply(profile, axis=1)
    df["observed_behaviour_proxy"] = df.apply(classify_observed, axis=1)

    def flags(row: pd.Series, positive: bool) -> str:
        pos = []
        neg = []
        if row["flag_best_time_15_to_10"]: pos.append("best_time_15_to_10")
        if row["flag_best_odds_3_to_6"]: pos.append("best_odds_3_to_6")
        if row["flag_two_tick_or_less"]: pos.append("tight_spread")
        if row["flag_momentum_2_plus"]: pos.append("momentum_2_plus")
        if row["flag_acceleration_positive"]: pos.append("positive_acceleration")
        if row["flag_strong_liquidity"]: pos.append("strong_liquidity")
        if row["flag_good_visible_depth"]: pos.append("good_depth")
        if not row["flag_near_best_time_20_to_5"]: neg.append("outside_preferred_time_area")
        if not row["flag_tradeable_odds_2_to_12"]: neg.append("outside_tradeable_odds")
        if row["flag_wide_spread"]: neg.append("wide_spread")
        if row["flag_high_spread_percent"]: neg.append("high_spread_percent")
        if row["flag_weak_or_no_momentum"]: neg.append("weak_or_no_momentum")
        if row["flag_acceleration_negative"]: neg.append("negative_acceleration")
        if row["flag_weak_liquidity"]: neg.append("weak_liquidity")
        if row["flag_weak_visible_depth"]: neg.append("weak_depth")
        return "; ".join(pos if positive else neg)

    df["positive_behaviour_diagnostic_flags"] = df.apply(lambda r: flags(r, True), axis=1)
    df["risk_behaviour_diagnostic_flags"] = df.apply(lambda r: flags(r, False), axis=1)
    return df


def build_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    valid = detail[~detail["observed_behaviour_proxy"].eq("NO_FUTURE_DATA")].copy()
    if valid.empty:
        valid = detail.copy()
    rows = []
    for (profile, band), group in valid.groupby(["behaviour_candidate_profile", "behaviour_risk_band"], dropna=False):
        rows.append({
            "behaviour_candidate_profile": profile,
            "behaviour_risk_band": band,
            "signals": len(group),
            "target_1_rate": round(group["hit_1_tick_target"].mean() * 100, 1) if "hit_1_tick_target" in group else 0,
            "stop_1_rate": round(group["hit_1_tick_stop"].mean() * 100, 1) if "hit_1_tick_stop" in group else 0,
            "clean_target_proxy_rate": round(group["observed_behaviour_proxy"].eq("CLEAN_TARGET_PROXY").mean() * 100, 1),
            "stop_first_no_relief_proxy_rate": round(group["observed_behaviour_proxy"].eq("STOP_FIRST_NO_RELIEF_PROXY").mean() * 100, 1),
            "avg_final_ticks": round(pd.to_numeric(group.get("final_ticks", pd.Series(dtype=float)), errors="coerce").mean(), 2),
            "avg_behaviour_false_positive_risk": round(group["behaviour_false_positive_risk_score"].mean(), 1),
            "avg_quality_score": round(pd.to_numeric(group.get("quality_score", pd.Series(dtype=float)), errors="coerce").mean(), 1),
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["stop_first_no_relief_proxy_rate", "avg_behaviour_false_positive_risk", "signals"], ascending=[False, False, False])
    return out


def build_risk_factor_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    valid = detail[~detail["observed_behaviour_proxy"].eq("NO_FUTURE_DATA")].copy()
    if valid.empty:
        valid = detail.copy()
    flags = [
        "flag_best_time_15_to_10", "flag_best_odds_3_to_6", "flag_one_tick_spread", "flag_two_tick_or_less",
        "flag_wide_spread", "flag_high_spread_percent", "flag_momentum_2_plus", "flag_weak_or_no_momentum",
        "flag_acceleration_positive", "flag_acceleration_negative", "flag_strong_liquidity", "flag_weak_liquidity",
        "flag_good_visible_depth", "flag_weak_visible_depth",
    ]
    overall_target = valid["hit_1_tick_target"].mean() * 100 if "hit_1_tick_target" in valid else 0
    overall_stop = valid["hit_1_tick_stop"].mean() * 100 if "hit_1_tick_stop" in valid else 0
    rows = []
    for flag in flags:
        if flag not in valid.columns:
            continue
        group = valid[valid[flag]].copy()
        rest = valid[~valid[flag]].copy()
        if len(group) < 20:
            continue
        group_target = group["hit_1_tick_target"].mean() * 100 if "hit_1_tick_target" in group else 0
        group_stop = group["hit_1_tick_stop"].mean() * 100 if "hit_1_tick_stop" in group else 0
        rows.append({
            "factor": flag.replace("flag_", ""),
            "signals": len(group),
            "factor_target_1_rate": round(group_target, 1),
            "overall_target_1_rate": round(overall_target, 1),
            "target_rate_lift": round(group_target - overall_target, 1),
            "factor_stop_1_rate": round(group_stop, 1),
            "overall_stop_1_rate": round(overall_stop, 1),
            "stop_rate_change": round(group_stop - overall_stop, 1),
            "clean_target_proxy_rate": round(group["observed_behaviour_proxy"].eq("CLEAN_TARGET_PROXY").mean() * 100, 1),
            "stop_first_no_relief_proxy_rate": round(group["observed_behaviour_proxy"].eq("STOP_FIRST_NO_RELIEF_PROXY").mean() * 100, 1),
            "avg_false_positive_risk": round(group["behaviour_false_positive_risk_score"].mean(), 1),
            "avg_final_ticks": round(pd.to_numeric(group.get("final_ticks", pd.Series(dtype=float)), errors="coerce").mean(), 2),
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["stop_first_no_relief_proxy_rate", "stop_rate_change", "target_rate_lift"], ascending=[False, False, True])
    return out


def build_trade_link() -> pd.DataFrame:
    comp = load_csv("composite_behaviour_detail.csv")
    if comp.empty or not DB_PATH.exists():
        return pd.DataFrame()
    try:
        conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
        candidates = pd.read_sql_query("SELECT * FROM candidates", conn)
        conn.close()
    except Exception:
        return pd.DataFrame()
    if candidates.empty:
        return pd.DataFrame()
    candidates = add_diagnostics(candidates.rename(columns={"edge_score": "live_edge_score"}))
    if "scan_time_utc" not in candidates.columns or "opened_time_utc" not in comp.columns:
        return pd.DataFrame()
    candidates["scan_time_utc"] = pd.to_datetime(candidates["scan_time_utc"], utc=True, errors="coerce")
    comp = comp.copy()
    comp["opened_time_utc"] = pd.to_datetime(comp["opened_time_utc"], utc=True, errors="coerce")
    rows = []
    for _, trade in comp.iterrows():
        cand = candidates[
            (candidates["market_id"].astype(str) == str(trade.get("market_id"))) &
            (pd.to_numeric(candidates["selection_id"], errors="coerce") == pd.to_numeric(pd.Series([trade.get("selection_id", -1)]), errors="coerce").iloc[0]) &
            (candidates["scan_time_utc"] <= trade["opened_time_utc"])
        ].copy()
        if cand.empty:
            continue
        cand["age_seconds"] = (trade["opened_time_utc"] - cand["scan_time_utc"]).dt.total_seconds()
        cand = cand[cand["age_seconds"].between(0, 600)]
        if cand.empty:
            continue
        c = cand.sort_values("age_seconds").iloc[0]
        rows.append({
            "trade_id": trade.get("trade_id"),
            "opened_time_utc": trade.get("opened_time_utc"),
            "event_name": trade.get("event_name"),
            "market_name": trade.get("market_name"),
            "runner_name": trade.get("runner_name"),
            "actual_result": trade.get("actual_result"),
            "actual_net_profit": trade.get("actual_net_profit"),
            "composite_behaviour_type": trade.get("composite_behaviour_type"),
            "composite_behaviour_score": trade.get("composite_behaviour_score"),
            "candidate_scan_age_seconds": c.get("age_seconds"),
            "candidate_profile": c.get("behaviour_candidate_profile"),
            "candidate_risk_band": c.get("behaviour_risk_band"),
            "candidate_false_positive_risk_score": c.get("behaviour_false_positive_risk_score"),
            "candidate_positive_flags": c.get("positive_behaviour_diagnostic_flags"),
            "candidate_risk_flags": c.get("risk_behaviour_diagnostic_flags"),
            "entry_price": trade.get("entry_price"),
            "entry_spread": c.get("spread_ticks"),
            "entry_momentum_ticks": c.get("momentum_ticks"),
            "entry_acceleration_ticks": c.get("acceleration_ticks"),
            "entry_total_matched": c.get("total_matched"),
        })
    return pd.DataFrame(rows)


def build_recommendations(summary: pd.DataFrame, factors: pd.DataFrame, trade_link: pd.DataFrame) -> Dict[str, Any]:
    rec: Dict[str, Any] = {
        "generated_from": "behaviour_candidate_diagnostics_v12_5",
        "note": "Research-only diagnostics. Do not apply as live filters without larger validation.",
        "top_candidate_profiles": [],
        "risk_candidate_profiles": [],
        "risk_factors": [],
        "suggestions": [],
    }
    if not summary.empty:
        good = summary.sort_values(["target_1_rate", "clean_target_proxy_rate", "signals"], ascending=[False, False, False]).head(8)
        bad = summary.sort_values(["stop_first_no_relief_proxy_rate", "avg_behaviour_false_positive_risk", "signals"], ascending=[False, False, False]).head(8)
        rec["top_candidate_profiles"] = good.to_dict(orient="records")
        rec["risk_candidate_profiles"] = bad.to_dict(orient="records")
    if not factors.empty:
        rec["risk_factors"] = factors.head(10).to_dict(orient="records")
    rec["suggestions"] = [
        "Use this dashboard to identify entry conditions associated with stop-first/no-relief paths.",
        "Do not hard-filter yet; collect more paper trades and compare profile stability over multiple days.",
        "Prioritise inspection of candidates with HIGH or VERY_HIGH behaviour false-positive risk before changing scanner thresholds.",
        "Compare candidate profiles against composite behaviour outcomes to decide whether future filtering should be risk-based or timing-based.",
    ]
    return rec


def main() -> None:
    quality = load_csv("quality_outcome_validation_detail.csv")
    if quality.empty:
        quality = load_csv("quality_candidates.csv")
    if quality.empty:
        raise SystemExit("No quality candidate data found. Run candidate_quality_engine.py and outcome_validation_engine.py first.")

    detail = add_diagnostics(quality)
    summary = build_summary(detail)
    factors = build_risk_factor_summary(detail)
    trade_link = build_trade_link()
    recommendations = build_recommendations(summary, factors, trade_link)

    detail.to_csv(output_path(DETAIL_CSV), index=False)
    summary.to_csv(output_path(SUMMARY_CSV), index=False)
    factors.to_csv(output_path(RISK_FACTORS_CSV), index=False)
    trade_link.to_csv(output_path(TRADE_LINK_CSV), index=False)
    output_path(RECOMMENDATIONS_JSON).write_text(json.dumps(recommendations, indent=2, default=str), encoding="utf-8")

    for name in [DETAIL_CSV, SUMMARY_CSV, RISK_FACTORS_CSV, TRADE_LINK_CSV, RECOMMENDATIONS_JSON]:
        mirror_to_exports(name)

    print("\n" + "=" * 80)
    print("BEHAVIOUR-AWARE CANDIDATE DIAGNOSTICS v12.5.1")
    print("=" * 80)
    print(f"Candidate rows analysed: {len(detail)}")
    print(f"Summary rows: {len(summary)}")
    print(f"Risk factor rows: {len(factors)}")
    print(f"Paper-trade links: {len(trade_link)}")

    if not summary.empty:
        print("\nHighest risk profiles:")
        print(summary.head(12).to_string(index=False))
    if not factors.empty:
        print("\nTop risk factors:")
        print(factors.head(12).to_string(index=False))

    print("\nSaved:")
    for name in [DETAIL_CSV, SUMMARY_CSV, RISK_FACTORS_CSV, TRADE_LINK_CSV, RECOMMENDATIONS_JSON]:
        print(f"- {name}")


if __name__ == "__main__":
    main()
