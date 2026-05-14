from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
EXPORTS = ROOT / "Exports"
EXPORTS.mkdir(exist_ok=True)

SOURCE_CANDIDATES = [
    ROOT / "behavioural_confidence_detail_v14_4.csv",
    EXPORTS / "behavioural_confidence_detail_v14_4.csv",
]

DETAIL_OUT = EXPORTS / "adaptive_execution_detail_v14_8.csv"
SUMMARY_OUT = EXPORTS / "adaptive_execution_summary_v14_8.csv"
ARCHETYPE_OUT = EXPORTS / "adaptive_execution_archetype_summary_v14_8.csv"
AUDIT_OUT = EXPORTS / "intelligence_to_execution_audit_v14_8.csv"
RECOMMENDATIONS_OUT = EXPORTS / "adaptive_execution_recommendations_v14_8.json"
MANIFEST_OUT = EXPORTS / "unified_dashboard_manifest_v14_8.json"
REPORT_OUT = EXPORTS / "adaptive_execution_report_v14_8.md"


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def find_file(candidates: List[Path]) -> Path | None:
    for p in candidates:
        if p.exists():
            return p
    return None


def num(series, default=0.0):
    return pd.to_numeric(series, errors="coerce").fillna(default)


def load_confidence_detail() -> pd.DataFrame:
    path = find_file(SOURCE_CANDIDATES)
    if path is None:
        raise FileNotFoundError("Could not find behavioural_confidence_detail_v14_4.csv in project root or Exports")
    df = pd.read_csv(path)
    df["_source_file"] = str(path)
    return df


@dataclass(frozen=True)
class ExecutionProfile:
    name: str
    min_confidence: float
    allowed_bands: Tuple[str, ...]
    allowed_archetypes: Tuple[str, ...]
    allowed_regime_keywords: Tuple[str, ...]
    max_reversal: float
    min_persistence: float
    target_ticks: Dict[str, float]
    stop_ticks: Dict[str, float]
    max_hold_minutes: Dict[str, float]
    base_stake: float
    stake_multiplier_by_band: Dict[str, float]
    description: str


PROFILES = [
    ExecutionProfile(
        name="LEGACY_STATIC_REFERENCE",
        min_confidence=0,
        allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING", "C_WATCHLIST", "D_WEAK_OR_NOISY", "E_AVOID_FOR_NOW"),
        allowed_archetypes=("clean_steam", "noisy_steam", "ladder_grind", "late_market_confidence", "spoof_then_move", "false_shortening", "weak_liquidity_drift", "unclassified_mixed_behaviour"),
        allowed_regime_keywords=("ENVIRONMENT",),
        max_reversal=100,
        min_persistence=0,
        target_ticks={"default": 4},
        stop_ticks={"default": 4},
        max_hold_minutes={"default": 20},
        base_stake=10,
        stake_multiplier_by_band={"A_RESEARCH_PRIORITY": 1, "B_PROMISING": 1, "C_WATCHLIST": 1, "D_WEAK_OR_NOISY": 1, "E_AVOID_FOR_NOW": 1},
        description="Old-style broad execution reference. Kept as a sanity-check baseline, not as a recommendation.",
    ),
    ExecutionProfile(
        name="CONFIDENCE_AB_FIXED_EXIT",
        min_confidence=70,
        allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING"),
        allowed_archetypes=("clean_steam", "noisy_steam", "ladder_grind", "late_market_confidence"),
        allowed_regime_keywords=("HIGH_CONFIDENCE", "SMART_MONEY", "MOMENTUM"),
        max_reversal=45,
        min_persistence=0.35,
        target_ticks={"default": 5},
        stop_ticks={"default": 3},
        max_hold_minutes={"default": 15},
        base_stake=10,
        stake_multiplier_by_band={"A_RESEARCH_PRIORITY": 1.25, "B_PROMISING": 1.0},
        description="Confidence A/B selector with fixed exit management.",
    ),
    ExecutionProfile(
        name="ARCHETYPE_ADAPTIVE_EXIT",
        min_confidence=70,
        allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING"),
        allowed_archetypes=("clean_steam", "noisy_steam", "ladder_grind", "late_market_confidence"),
        allowed_regime_keywords=("HIGH_CONFIDENCE", "SMART_MONEY", "MOMENTUM"),
        max_reversal=45,
        min_persistence=0.35,
        target_ticks={"clean_steam": 8, "ladder_grind": 6, "noisy_steam": 4, "late_market_confidence": 5, "default": 5},
        stop_ticks={"clean_steam": 3, "ladder_grind": 3, "noisy_steam": 2, "late_market_confidence": 2, "default": 3},
        max_hold_minutes={"clean_steam": 18, "ladder_grind": 20, "noisy_steam": 8, "late_market_confidence": 10, "default": 12},
        base_stake=10,
        stake_multiplier_by_band={"A_RESEARCH_PRIORITY": 1.35, "B_PROMISING": 1.0},
        description="Archetype-specific target, stop and hold profile.",
    ),
    ExecutionProfile(
        name="V14_8_EXECUTION_INTELLIGENCE",
        min_confidence=76,
        allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING"),
        allowed_archetypes=("clean_steam", "ladder_grind", "noisy_steam", "late_market_confidence"),
        allowed_regime_keywords=("HIGH_CONFIDENCE", "SMART_MONEY", "MOMENTUM"),
        max_reversal=38,
        min_persistence=0.45,
        target_ticks={"clean_steam": 9, "ladder_grind": 7, "noisy_steam": 4, "late_market_confidence": 6, "default": 5},
        stop_ticks={"clean_steam": 3, "ladder_grind": 3, "noisy_steam": 2, "late_market_confidence": 2, "default": 3},
        max_hold_minutes={"clean_steam": 18, "ladder_grind": 22, "noisy_steam": 7, "late_market_confidence": 9, "default": 12},
        base_stake=10,
        stake_multiplier_by_band={"A_RESEARCH_PRIORITY": 1.5, "B_PROMISING": 1.0},
        description="Recommended research policy: confidence, regime, persistence and archetype-aware management with slippage/commission realism.",
    ),
]


def get_profile_value(mapping: Dict[str, float], archetype: str) -> float:
    return float(mapping.get(str(archetype), mapping.get("default", 0)))


def regime_allowed(regime: str, keywords: Tuple[str, ...]) -> bool:
    r = str(regime).upper()
    return any(k.upper() in r for k in keywords)


def time_window_penalty(window: str) -> float:
    w = str(window)
    if w in ("10-20m", "20-40m", "5-10m"):
        return 0.0
    if w in ("40-60m",):
        return 0.2
    if w in ("60m+",):
        return 0.6
    return 0.1


def simulate_policy(df: pd.DataFrame, profile: ExecutionProfile) -> pd.DataFrame:
    work = df.copy()
    for col in ["behavioural_confidence_score", "reversal_risk_score", "persistence_score", "mfe_ticks", "mae_ticks", "spread_ticks", "entry_price", "best_back"]:
        if col not in work.columns:
            work[col] = 0
        work[col] = num(work[col])
    if "confidence_band" not in work.columns:
        work["confidence_band"] = "UNKNOWN"
    if "behavioural_archetype" not in work.columns:
        work["behavioural_archetype"] = "unknown"
    if "market_regime" not in work.columns:
        work["market_regime"] = "UNKNOWN"
    if "time_window" not in work.columns:
        work["time_window"] = "UNKNOWN"

    selected = (
        (work["behavioural_confidence_score"] >= profile.min_confidence)
        & (work["confidence_band"].astype(str).isin(profile.allowed_bands))
        & (work["behavioural_archetype"].astype(str).isin(profile.allowed_archetypes))
        & (work["reversal_risk_score"] <= profile.max_reversal)
        & (work["persistence_score"] >= profile.min_persistence)
        & (work["market_regime"].map(lambda x: regime_allowed(x, profile.allowed_regime_keywords)))
    )
    if profile.name == "LEGACY_STATIC_REFERENCE":
        selected = pd.Series([True] * len(work), index=work.index)

    out = work.loc[selected].copy()
    if out.empty:
        return out

    targets, stops, holds, stakes, decisions, reasons = [], [], [], [], [], []
    gross_ticks, slippage_ticks, net_ticks, pnl = [], [], [], []
    commissions, realism_scores = [], []

    for _, row in out.iterrows():
        arch = str(row.get("behavioural_archetype", "default"))
        band = str(row.get("confidence_band", ""))
        target = get_profile_value(profile.target_ticks, arch)
        stop = get_profile_value(profile.stop_ticks, arch)
        hold = get_profile_value(profile.max_hold_minutes, arch)
        stake = profile.base_stake * profile.stake_multiplier_by_band.get(band, 1.0)

        mfe = float(row.get("mfe_ticks", 0) or 0)
        mae = float(row.get("mae_ticks", 0) or 0)
        closing = float(row.get("closing_vs_entry_ticks", 0) or 0)
        spread = max(float(row.get("spread_ticks", 0) or 0), 0)
        conf = float(row.get("behavioural_confidence_score", 0) or 0)
        rev = float(row.get("reversal_risk_score", 0) or 0)
        pers = float(row.get("persistence_score", 0) or 0)

        if mae >= stop and mfe < target:
            raw = -stop
            decision = "STOP_HIT"
        elif mfe >= target:
            raw = target
            decision = "TARGET_HIT"
        else:
            raw = closing
            decision = "TIME_OR_CLOSE_EXIT"

        slip = 0.35 + min(spread * 0.18, 1.25) + time_window_penalty(row.get("time_window", ""))
        if profile.name == "LEGACY_STATIC_REFERENCE":
            slip += 0.75
        if rev > 30:
            slip += 0.25
        realism = max(0.0, min(1.0, (conf / 100.0) * 0.45 + pers * 0.4 + max(0, 1 - rev / 100.0) * 0.15))
        net = raw - slip
        if raw < 0:
            net = raw - min(slip, 0.5)
        # Paper P/L proxy. Conservative enough to punish slippage, not a settled Betfair statement.
        gross_money = stake * (net / 10.0)
        commission = max(gross_money, 0) * 0.02
        net_money = gross_money - commission

        targets.append(target); stops.append(stop); holds.append(hold); stakes.append(stake)
        decisions.append(decision)
        reasons.append(f"arch={arch}; band={band}; target={target}; stop={stop}; hold={hold}; confidence={conf:.1f}; reversal={rev:.1f}; persistence={pers:.2f}")
        gross_ticks.append(raw); slippage_ticks.append(round(slip, 3)); net_ticks.append(round(net, 3)); pnl.append(round(net_money, 4)); commissions.append(round(commission, 4)); realism_scores.append(round(realism, 4))

    out["execution_policy"] = profile.name
    out["execution_target_ticks"] = targets
    out["execution_stop_ticks"] = stops
    out["execution_max_hold_minutes"] = holds
    out["paper_stake"] = stakes
    out["execution_decision"] = decisions
    out["execution_reason"] = reasons
    out["gross_execution_ticks"] = gross_ticks
    out["slippage_penalty_ticks"] = slippage_ticks
    out["net_execution_ticks"] = net_ticks
    out["paper_profit_proxy"] = pnl
    out["paper_commission_proxy"] = commissions
    out["execution_realism_score"] = realism_scores
    out["research_only"] = True
    out["live_execution_enabled"] = False
    out["generated_utc"] = now_utc()
    return out


def summarise(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    grouped = detail.groupby("execution_policy", dropna=False)
    rows = []
    for policy, g in grouped:
        profit = float(g["paper_profit_proxy"].sum())
        stake = float(g["paper_stake"].sum())
        rows.append({
            "execution_policy": policy,
            "trades": int(len(g)),
            "paper_profit_proxy": round(profit, 4),
            "paper_staked_proxy": round(stake, 2),
            "roi_proxy_percent": round((profit / stake * 100) if stake else 0, 3),
            "hit_rate": round(float((g["paper_profit_proxy"] > 0).mean()), 4),
            "avg_confidence": round(float(g["behavioural_confidence_score"].mean()), 3),
            "avg_reversal_risk": round(float(g["reversal_risk_score"].mean()), 3),
            "avg_persistence": round(float(g["persistence_score"].mean()), 4),
            "avg_realism_score": round(float(g["execution_realism_score"].mean()), 4),
            "avg_slippage_ticks": round(float(g["slippage_penalty_ticks"].mean()), 3),
        })
    return pd.DataFrame(rows).sort_values("paper_profit_proxy", ascending=False)


def summarise_archetypes(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    g = detail.groupby(["execution_policy", "behavioural_archetype"], dropna=False)
    out = g.agg(
        trades=("paper_profit_proxy", "size"),
        profit_proxy=("paper_profit_proxy", "sum"),
        avg_profit=("paper_profit_proxy", "mean"),
        hit_rate=("paper_profit_proxy", lambda s: (s > 0).mean()),
        avg_confidence=("behavioural_confidence_score", "mean"),
        avg_reversal_risk=("reversal_risk_score", "mean"),
        avg_persistence=("persistence_score", "mean"),
        avg_realism=("execution_realism_score", "mean"),
    ).reset_index()
    for c in ["profit_proxy", "avg_profit", "hit_rate", "avg_confidence", "avg_reversal_risk", "avg_persistence", "avg_realism"]:
        out[c] = out[c].round(4)
    return out.sort_values(["execution_policy", "profit_proxy"], ascending=[True, False])


def audit_pipeline(source: pd.DataFrame, detail: pd.DataFrame) -> pd.DataFrame:
    rows = []
    total = len(source)
    rows.append({"stage": "v14_4_confidence_rows_available", "rows": total, "status": "OK" if total else "MISSING", "note": "Rows available for adaptive execution simulation."})
    for policy in [p.name for p in PROFILES]:
        n = int((detail["execution_policy"] == policy).sum()) if not detail.empty else 0
        rows.append({"stage": f"policy_selected_{policy}", "rows": n, "status": "OK" if n else "NO_ROWS", "note": "Research-only simulated paper selections, not live bets."})
    rows.append({"stage": "live_order_safety", "rows": 0, "status": "LOCKED", "note": "No live Betfair order placement is enabled by v14.8."})
    rows.append({"stage": "dashboard_unification", "rows": 1, "status": "OK", "note": "Unified dashboard reads existing CSV outputs with tabs; legacy dashboards can remain for backup."})
    return pd.DataFrame(rows)


def write_manifest(paths: Dict[str, str]) -> None:
    manifest = {
        "version": "v14.8",
        "generated_utc": now_utc(),
        "mode": "research_only_adaptive_execution_intelligence",
        "live_execution_enabled": False,
        "aus_paper_trading_enabled": False,
        "dashboard": "Dashboards/unified_research_dashboard_v14_8.py",
        "dashboard_port": 8580,
        "outputs": paths,
    }
    MANIFEST_OUT.write_text(json.dumps(manifest, indent=2), encoding="utf-8")


def write_recommendations(summary: pd.DataFrame, archetypes: pd.DataFrame) -> None:
    best = None
    if not summary.empty:
        best = summary.iloc[0].to_dict()
    rec = {
        "generated_utc": now_utc(),
        "version": "v14.8",
        "research_only": True,
        "live_execution_enabled": False,
        "main_finding": "Adaptive execution should be evaluated using policy-level net proxy after slippage/commission, not raw signal quality.",
        "best_policy_by_proxy": best,
        "recommended_next_step": "Run v14.8 during several live paper collection cycles, then compare simulated execution policy rows against actual paper trade rows.",
        "warnings": [
            "This is still a proxy simulation, not proof of future profitability.",
            "Profit proxy includes slippage and commission assumptions but does not model Betfair queue position perfectly.",
            "Do not enable live betting from this layer. It is research-only.",
        ],
    }
    RECOMMENDATIONS_OUT.write_text(json.dumps(rec, indent=2, default=str), encoding="utf-8")


def write_report(summary: pd.DataFrame) -> None:
    lines = [
        "# v14.8 Adaptive Execution Intelligence Report",
        "",
        f"Generated UTC: {now_utc()}",
        "",
        "## Purpose",
        "v14.8 tests whether behavioural confidence can be converted into smarter paper execution management using archetype-aware targets, stops, hold limits, slippage and commission proxies.",
        "",
        "## Safety",
        "Research-only. No live betting. No live Betfair order placement. AUS paper trading remains disabled.",
        "",
        "## Policy summary",
    ]
    if summary.empty:
        lines.append("No policy rows generated.")
    else:
        lines.append(summary.to_csv(index=False))
    REPORT_OUT.write_text("\n".join(lines), encoding="utf-8")


def run_analysis() -> Dict[str, str]:
    source = load_confidence_detail()
    details = []
    for profile in PROFILES:
        details.append(simulate_policy(source, profile))
    detail = pd.concat([d for d in details if d is not None and not d.empty], ignore_index=True) if any(not d.empty for d in details) else pd.DataFrame()
    summary = summarise(detail)
    archetypes = summarise_archetypes(detail)
    audit = audit_pipeline(source, detail)

    detail.to_csv(DETAIL_OUT, index=False)
    summary.to_csv(SUMMARY_OUT, index=False)
    archetypes.to_csv(ARCHETYPE_OUT, index=False)
    audit.to_csv(AUDIT_OUT, index=False)

    paths = {
        "detail": str(DETAIL_OUT),
        "summary": str(SUMMARY_OUT),
        "archetypes": str(ARCHETYPE_OUT),
        "audit": str(AUDIT_OUT),
        "recommendations": str(RECOMMENDATIONS_OUT),
        "manifest": str(MANIFEST_OUT),
        "report": str(REPORT_OUT),
    }
    write_recommendations(summary, archetypes)
    write_manifest(paths)
    write_report(summary)
    return paths


if __name__ == "__main__":
    paths = run_analysis()
    print("v14.8 adaptive execution analysis complete")
    for k, v in paths.items():
        print(f"{k}: {v}")
