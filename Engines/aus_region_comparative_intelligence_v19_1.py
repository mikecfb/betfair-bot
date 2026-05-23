"""
AUS Region Research Expansion & Cross-Region Comparative Intelligence v19.1
Research-only, export-driven, additive comparative engine.

Reads existing LiveShadowPaperTrader / SelectivityGovernanceRefinement / CandidateSurvivability exports.
Writes only to Exports/AUSRegionComparativeIntelligence_v19_1.
Does not call Betfair API, place orders, mutate scanner/cadence/config, or write DB rows.
"""
from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd

VERSION = "v19_1"
TOOL_NAME = "AUS Region Research Expansion & Cross-Region Comparative Intelligence v19.1"
OUTPUT_DIR = Path("Exports") / "AUSRegionComparativeIntelligence_v19_1"
STARTING_EQUITY = 1000.0

PROFILES = {
    "BASELINE": {
        "description": "Actual live-shadow ledger, no extra region governance applied.",
        "allow_unclassified": True,
        "min_exec": 0.0,
        "min_fill": 0.0,
        "block_hostile": False,
        "daily_cap": 999999,
        "family_cap": 999999,
        "prefer_tsp": False,
    },
    "LOOSE": {
        "description": "Blocks obvious weak fills and extreme hostile conditions while preserving discovery volume.",
        "allow_unclassified": True,
        "min_exec": 55.0,
        "min_fill": 0.35,
        "block_hostile": False,
        "daily_cap": 80,
        "family_cap": 50,
        "prefer_tsp": False,
    },
    "BALANCED": {
        "description": "Current preferred governance stance: meaningful execution quality, limited hostile exposure, light trade caps.",
        "allow_unclassified": False,
        "min_exec": 62.5,
        "min_fill": 0.45,
        "block_hostile": True,
        "daily_cap": 40,
        "family_cap": 25,
        "prefer_tsp": False,
    },
    "STRICT": {
        "description": "High-selectivity model focused on proven families, strong fill quality, and regime caution.",
        "allow_unclassified": False,
        "min_exec": 70.0,
        "min_fill": 0.55,
        "block_hostile": True,
        "daily_cap": 20,
        "family_cap": 12,
        "prefer_tsp": True,
    },
    "ELITE_ONLY": {
        "description": "Very narrow research profile; prioritises TIGHT_SPREAD_PERSISTENCE and elite execution only.",
        "allow_unclassified": False,
        "min_exec": 78.0,
        "min_fill": 0.65,
        "block_hostile": True,
        "daily_cap": 8,
        "family_cap": 8,
        "prefer_tsp": True,
        "required_family": "TIGHT_SPREAD_PERSISTENCE",
    },
}

REGION_ALIASES = {
    "UK": "UK_IE",
    "GB": "UK_IE",
    "IRE": "UK_IE",
    "IE": "UK_IE",
    "UK_IE": "UK_IE",
    "AUS": "AUS",
    "AU": "AUS",
    "AUSTRALIA": "AUS",
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_read_csv(path: Path, **kwargs) -> Tuple[pd.DataFrame, Dict[str, object]]:
    meta = {"path": str(path), "exists": path.exists(), "loaded": False, "rows": 0, "error": None, "columns": []}
    if not path.exists():
        meta["error"] = "missing"
        return pd.DataFrame(), meta
    try:
        df = pd.read_csv(path, **kwargs)
        meta.update({"loaded": True, "rows": int(len(df)), "columns": list(df.columns)})
        return df, meta
    except Exception as exc:  # pragma: no cover - defensive runtime guard
        meta["error"] = repr(exc)
        return pd.DataFrame(), meta


def safe_read_json(path: Path) -> Tuple[dict, Dict[str, object]]:
    meta = {"path": str(path), "exists": path.exists(), "loaded": False, "error": None}
    if not path.exists():
        meta["error"] = "missing"
        return {}, meta
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        meta["loaded"] = True
        return data, meta
    except Exception as exc:
        meta["error"] = repr(exc)
        return {}, meta


def first_existing(*paths: Path) -> Path:
    for path in paths:
        if path.exists():
            return path
    return paths[0]


def norm_region(value: object) -> str:
    if pd.isna(value):
        return "UNKNOWN"
    s = str(value).strip().upper().replace("/", "_").replace("-", "_").replace(" ", "_")
    if s in REGION_ALIASES:
        return REGION_ALIASES[s]
    if "AUS" in s or s == "AU":
        return "AUS"
    if "UK" in s or "IRE" in s or s in {"GB", "IE"}:
        return "UK_IE"
    return s or "UNKNOWN"


def to_num(series: pd.Series, default: float = 0.0) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(default)


def ensure_col(df: pd.DataFrame, col: str, default) -> pd.DataFrame:
    if col not in df.columns:
        df[col] = default
    return df


def drawdown_from_pnl(pnl: pd.Series, starting_equity: float = STARTING_EQUITY) -> float:
    if len(pnl) == 0:
        return 0.0
    equity = starting_equity + pnl.fillna(0).cumsum()
    running_max = equity.cummax()
    dd = equity - running_max
    return float(dd.min()) if len(dd) else 0.0


def verdict_from_metrics(pnl: float, dd: float, trades: int, strike: float) -> str:
    if trades <= 0:
        return "NO_QUALIFIED_TRADES_RESEARCH_ONLY"
    if pnl > 0 and dd > -50 and strike >= 35:
        return "PROMISING_REGION_SIGNAL"
    if pnl > 0:
        return "POSITIVE_BUT_MONITOR_DRAWDOWN"
    if pnl > -50 and dd > -75:
        return "WATCHLIST_NOT_READY"
    if dd <= -200:
        return "RESEARCH_ONLY_DRAWDOWN_WARNING"
    return "NEGATIVE_OR_UNPROVEN_REGION"


def hostile_flags(df: pd.DataFrame) -> Tuple[pd.Series, pd.Series]:
    reasons = []
    idx = df.index
    hostile = pd.Series(False, index=idx)

    if "execution_quality_score" in df.columns:
        low_exec = to_num(df["execution_quality_score"]) < 62
        hostile |= low_exec
        reasons.append((low_exec, "low_execution_quality"))
    if "filled_fraction" in df.columns:
        low_fill = to_num(df["filled_fraction"]) < 0.5
        hostile |= low_fill
        reasons.append((low_fill, "weak_fill_fraction"))
    if "spread_ticks" in df.columns:
        wide = to_num(df["spread_ticks"]) > 4
        hostile |= wide
        reasons.append((wide, "wide_spread"))
    if "result_class" in df.columns:
        adverse = df["result_class"].astype(str).str.contains("FAILED|STOP|LOSS|UNRESOLVED", case=False, na=False)
        hostile |= adverse
        reasons.append((adverse, "adverse_result_marker"))
    if "settlement_state" in df.columns:
        unresolved = df["settlement_state"].astype(str).str.contains("UNRESOLVED", case=False, na=False)
        hostile |= unresolved
        reasons.append((unresolved, "unresolved_settlement"))

    reason_text = []
    for i in idx:
        rs = [name for mask, name in reasons if bool(mask.loc[i])]
        reason_text.append(";".join(rs) if rs else "stable_or_unknown")
    return hostile, pd.Series(reason_text, index=idx)


def normalise_trades(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()
    out = df.copy()
    for col, default in [
        ("market_region", "UNKNOWN"),
        ("behavioural_family", "UNCLASSIFIED_LIVE_CANDIDATE"),
        ("realistic_pnl", 0.0),
        ("execution_quality_score", 0.0),
        ("filled_fraction", 1.0),
        ("opened_time_utc", None),
        ("settlement_state", "UNKNOWN"),
        ("result_class", "UNKNOWN"),
        ("stake", 0.0),
    ]:
        out = ensure_col(out, col, default)
    out["region"] = out["market_region"].map(norm_region)
    out["behavioural_family"] = out["behavioural_family"].fillna("UNCLASSIFIED_LIVE_CANDIDATE").astype(str)
    out["realistic_pnl"] = to_num(out["realistic_pnl"])
    out["execution_quality_score"] = to_num(out["execution_quality_score"])
    out["filled_fraction"] = to_num(out["filled_fraction"], 1.0)
    out["stake"] = to_num(out["stake"])
    out["opened_dt"] = pd.to_datetime(out["opened_time_utc"], errors="coerce", utc=True)
    out["trade_date"] = out["opened_dt"].dt.date.astype(str).replace("NaT", "UNKNOWN")
    out["is_closed"] = out["settlement_state"].astype(str).str.contains("CLOSED", case=False, na=False)
    # If ledger already has profile rows, avoid re-counting non-baseline profile duplication.
    if "selectivity_profile" in out.columns:
        out = out[out["selectivity_profile"].astype(str).str.upper().isin(["BASELINE", "NAN", "NONE", ""]) | out["selectivity_profile"].isna()].copy()
    out["hostile_regime"], out["hostile_reasons"] = hostile_flags(out)
    out = out.sort_values(["region", "opened_dt"], na_position="last").reset_index(drop=True)
    return out


def normalise_candidates(df: pd.DataFrame) -> pd.DataFrame:
    if df.empty:
        return df.copy()
    out = df.copy()
    out = ensure_col(out, "market_region", "UNKNOWN")
    out["region"] = out["market_region"].map(norm_region)
    out["scan_dt"] = pd.to_datetime(out.get("scan_time_utc", pd.NaT), errors="coerce", utc=True)
    out["candidate_date"] = out["scan_dt"].dt.date.astype(str).replace("NaT", "UNKNOWN")
    for col in ["spread_ticks", "total_matched", "liquidity_growth", "progressive_score", "paper_trade_allowed"]:
        if col not in out.columns:
            out[col] = 0
    return out


def profile_accept(row: pd.Series, profile: str, counters: Dict[Tuple[str, str, str], int]) -> Tuple[bool, str]:
    cfg = PROFILES[profile]
    if profile == "BASELINE":
        return True, "ALLOWED_BASELINE"
    fam = str(row.get("behavioural_family", "UNCLASSIFIED_LIVE_CANDIDATE"))
    region = str(row.get("region", "UNKNOWN"))
    date = str(row.get("trade_date", "UNKNOWN"))
    exec_q = float(row.get("execution_quality_score", 0) or 0)
    fill = float(row.get("filled_fraction", 0) or 0)
    hostile = bool(row.get("hostile_regime", False))

    if cfg.get("required_family") and fam != cfg["required_family"]:
        return False, f"requires_{cfg['required_family']}"
    if not cfg.get("allow_unclassified", False) and "UNCLASSIFIED" in fam.upper():
        return False, "unclassified_candidate_blocked"
    if exec_q < cfg.get("min_exec", 0):
        return False, f"execution_quality_below_{cfg.get('min_exec')}"
    if fill < cfg.get("min_fill", 0):
        return False, f"filled_fraction_below_{cfg.get('min_fill')}"
    if cfg.get("block_hostile") and hostile:
        return False, f"hostile_regime_blocked:{row.get('hostile_reasons', '')}"
    if cfg.get("prefer_tsp") and fam != "TIGHT_SPREAD_PERSISTENCE":
        # strict still can admit exceptional non-TSP if execution is excellent and not hostile
        if exec_q < 85 or hostile:
            return False, "non_preferred_family_without_elite_execution"
    if counters.get((region, date, profile), 0) >= cfg.get("daily_cap", 999999):
        return False, f"daily_profile_cap_{cfg.get('daily_cap')}_reached"
    if counters.get((region, date, profile, fam), 0) >= cfg.get("family_cap", 999999):
        return False, f"family_cap_{cfg.get('family_cap')}_reached"
    return True, "ALLOWED"


def apply_profiles(trades: pd.DataFrame) -> pd.DataFrame:
    rows: List[pd.DataFrame] = []
    base = trades.copy()
    if base.empty:
        return pd.DataFrame()
    for profile in PROFILES:
        df = base.copy()
        counters: Dict[Tuple[str, ...], int] = {}
        allowed = []
        reasons = []
        for _, row in df.iterrows():
            ok, reason = profile_accept(row, profile, counters)
            allowed.append(ok)
            reasons.append(reason)
            if ok:
                region = str(row.get("region", "UNKNOWN"))
                date = str(row.get("trade_date", "UNKNOWN"))
                fam = str(row.get("behavioural_family", "UNCLASSIFIED_LIVE_CANDIDATE"))
                counters[(region, date, profile)] = counters.get((region, date, profile), 0) + 1
                counters[(region, date, profile, fam)] = counters.get((region, date, profile, fam), 0) + 1
        df["selectivity_profile"] = profile
        df["selectivity_allowed"] = allowed
        df["rejection_reason"] = reasons
        df["profile_realistic_pnl"] = df["realistic_pnl"].where(df["selectivity_allowed"], 0.0)
        df["profile_counted_trade"] = df["selectivity_allowed"]
        rows.append(df)
    return pd.concat(rows, ignore_index=True)


def summarize_profile_region(profiled: pd.DataFrame) -> pd.DataFrame:
    if profiled.empty:
        return pd.DataFrame(columns=["region", "profile"])
    rows = []
    for (region, profile), g in profiled.groupby(["region", "selectivity_profile"], dropna=False):
        allowed = g[g["selectivity_allowed"]].copy()
        closed = allowed[allowed["is_closed"]] if "is_closed" in allowed else allowed
        pnl_series = closed["realistic_pnl"] if len(closed) else pd.Series(dtype=float)
        pnl = float(pnl_series.sum()) if len(pnl_series) else 0.0
        profitable = int((pnl_series > 0).sum()) if len(pnl_series) else 0
        closed_n = int(len(closed))
        trades_allowed = int(len(allowed))
        trades_rejected = int((~g["selectivity_allowed"]).sum())
        strike = round((profitable / closed_n * 100), 2) if closed_n else 0.0
        dd = drawdown_from_pnl(pnl_series)
        fam_pnl = closed.groupby("behavioural_family")["realistic_pnl"].sum() if closed_n else pd.Series(dtype=float)
        best_fam = str(fam_pnl.idxmax()) if len(fam_pnl) else "NONE"
        worst_fam = str(fam_pnl.idxmin()) if len(fam_pnl) else "NONE"
        rows.append({
            "region": region,
            "profile": profile,
            "description": PROFILES.get(profile, {}).get("description", ""),
            "trades_allowed": trades_allowed,
            "trades_rejected": trades_rejected,
            "closed_trades": closed_n,
            "profitable_trades": profitable,
            "strike_rate_percent": strike,
            "realistic_pnl": round(pnl, 2),
            "equity": round(STARTING_EQUITY + pnl, 2),
            "worst_drawdown": round(dd, 2),
            "best_family": best_fam,
            "worst_family": worst_fam,
            "hostile_allowed": int(allowed.get("hostile_regime", pd.Series(dtype=bool)).sum()) if trades_allowed else 0,
            "avg_execution_quality": round(float(allowed["execution_quality_score"].mean()), 2) if trades_allowed else 0.0,
            "avg_filled_fraction": round(float(allowed["filled_fraction"].mean()), 3) if trades_allowed else 0.0,
            "operational_verdict": verdict_from_metrics(pnl, dd, trades_allowed, strike),
        })
    out = pd.DataFrame(rows)
    # baseline comparisons by region
    if not out.empty:
        for region in out["region"].unique():
            mask = out["region"] == region
            baseline = out[mask & (out["profile"] == "BASELINE")]
            if not baseline.empty:
                bpnl = float(baseline.iloc[0]["realistic_pnl"])
                bdd = float(baseline.iloc[0]["worst_drawdown"])
                out.loc[mask, "pnl_vs_region_baseline"] = out.loc[mask, "realistic_pnl"] - bpnl
                out.loc[mask, "drawdown_vs_region_baseline"] = out.loc[mask, "worst_drawdown"] - bdd
            else:
                out.loc[mask, "pnl_vs_region_baseline"] = 0.0
                out.loc[mask, "drawdown_vs_region_baseline"] = 0.0
    return out


def candidate_summary(candidates: pd.DataFrame) -> pd.DataFrame:
    if candidates.empty:
        return pd.DataFrame(columns=["region", "candidates_identified"])
    rows = []
    for region, g in candidates.groupby("region", dropna=False):
        rows.append({
            "region": region,
            "candidates_identified": int(len(g)),
            "paper_trade_allowed_count": int(g.get("paper_trade_allowed", pd.Series(dtype=bool)).astype(str).str.lower().isin(["true", "1", "yes"]).sum()) if "paper_trade_allowed" in g else 0,
            "avg_progressive_score": round(float(to_num(g.get("progressive_score", pd.Series(dtype=float))).mean()), 2) if "progressive_score" in g else 0.0,
            "avg_spread_ticks": round(float(to_num(g.get("spread_ticks", pd.Series(dtype=float))).mean()), 2) if "spread_ticks" in g else 0.0,
            "avg_total_matched": round(float(to_num(g.get("total_matched", pd.Series(dtype=float))).mean()), 2) if "total_matched" in g else 0.0,
            "unique_markets": int(g.get("market_id", pd.Series(dtype=object)).nunique()) if "market_id" in g else 0,
        })
    return pd.DataFrame(rows)


def trade_performance(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame(columns=["region"])
    rows = []
    for region, g in trades.groupby("region", dropna=False):
        closed = g[g["is_closed"]]
        pnl = float(closed["realistic_pnl"].sum()) if len(closed) else 0.0
        rows.append({
            "region": region,
            "shadow_trades_taken": int(len(g)),
            "closed_trades": int(len(closed)),
            "profitable_trades": int((closed["realistic_pnl"] > 0).sum()) if len(closed) else 0,
            "strike_rate_percent": round(float((closed["realistic_pnl"] > 0).mean() * 100), 2) if len(closed) else 0.0,
            "realistic_pnl": round(pnl, 2),
            "equity": round(STARTING_EQUITY + pnl, 2),
            "worst_drawdown": round(drawdown_from_pnl(closed["realistic_pnl"]), 2),
            "avg_execution_quality": round(float(g["execution_quality_score"].mean()), 2) if len(g) else 0.0,
            "avg_filled_fraction": round(float(g["filled_fraction"].mean()), 3) if len(g) else 0.0,
            "hostile_trade_rate_percent": round(float(g["hostile_regime"].mean() * 100), 2) if len(g) else 0.0,
            "unclassified_rate_percent": round(float(g["behavioural_family"].str.contains("UNCLASSIFIED", case=False, na=False).mean() * 100), 2) if len(g) else 0.0,
        })
    return pd.DataFrame(rows)


def family_survivability(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame(columns=["region", "behavioural_family"])
    rows = []
    for (region, family), g in trades.groupby(["region", "behavioural_family"], dropna=False):
        closed = g[g["is_closed"]]
        pnl = float(closed["realistic_pnl"].sum()) if len(closed) else 0.0
        rows.append({
            "region": region,
            "behavioural_family": family,
            "trades": int(len(g)),
            "closed_trades": int(len(closed)),
            "profitable_trades": int((closed["realistic_pnl"] > 0).sum()) if len(closed) else 0,
            "strike_rate_percent": round(float((closed["realistic_pnl"] > 0).mean() * 100), 2) if len(closed) else 0.0,
            "total_pnl": round(pnl, 2),
            "worst_drawdown": round(drawdown_from_pnl(closed["realistic_pnl"]), 2),
            "avg_execution_quality": round(float(g["execution_quality_score"].mean()), 2) if len(g) else 0.0,
            "avg_filled_fraction": round(float(g["filled_fraction"].mean()), 3) if len(g) else 0.0,
            "hostile_rate_percent": round(float(g["hostile_regime"].mean() * 100), 2) if len(g) else 0.0,
            "family_verdict": verdict_from_metrics(pnl, drawdown_from_pnl(closed["realistic_pnl"]), len(g), round(float((closed["realistic_pnl"] > 0).mean()*100), 2) if len(closed) else 0.0),
        })
    return pd.DataFrame(rows).sort_values(["region", "total_pnl"], ascending=[True, False])


def longitudinal(profiled: pd.DataFrame) -> pd.DataFrame:
    if profiled.empty:
        return pd.DataFrame(columns=["date", "region", "profile"])
    allowed = profiled[profiled["selectivity_allowed"]].copy()
    if allowed.empty:
        return pd.DataFrame(columns=["date", "region", "profile"])
    rows = []
    for (date, region, profile), g in allowed.groupby(["trade_date", "region", "selectivity_profile"], dropna=False):
        closed = g[g["is_closed"]]
        pnl = float(closed["realistic_pnl"].sum()) if len(closed) else 0.0
        rows.append({
            "date": date,
            "region": region,
            "profile": profile,
            "trades": int(len(g)),
            "closed_trades": int(len(closed)),
            "realistic_pnl": round(pnl, 2),
            "equity": round(STARTING_EQUITY + pnl, 2),
            "worst_drawdown": round(drawdown_from_pnl(closed["realistic_pnl"]), 2),
            "avg_execution_quality": round(float(g["execution_quality_score"].mean()), 2) if len(g) else 0.0,
            "hostile_rate_percent": round(float(g["hostile_regime"].mean()*100), 2) if len(g) else 0.0,
        })
    out = pd.DataFrame(rows).sort_values(["date", "region", "profile"])
    out["rolling_region_profile_pnl"] = out.groupby(["region", "profile"])["realistic_pnl"].cumsum().round(2)
    return out


def best_profile_by_region(profile_summary: pd.DataFrame) -> Dict[str, dict]:
    result = {}
    if profile_summary.empty:
        return result
    for region, g in profile_summary.groupby("region"):
        # If there is no settled/qualified sample, do not pretend a governance profile has won.
        if int(pd.to_numeric(g.get("closed_trades", pd.Series(dtype=float)), errors="coerce").fillna(0).sum()) <= 0:
            result[str(region)] = {
                "region": str(region),
                "profile": "INSUFFICIENT_SETTLED_SAMPLE",
                "realistic_pnl": 0.0,
                "worst_drawdown": 0.0,
                "trades_allowed": int(pd.to_numeric(g.get("trades_allowed", pd.Series(dtype=float)), errors="coerce").fillna(0).max()) if "trades_allowed" in g else 0,
                "operational_verdict": "NO_SETTLED_REGION_SAMPLE_RESEARCH_ONLY",
            }
            continue
        # prefer PnL, then drawdown, then lower trades for cleaner governance
        cand = g.sort_values(["realistic_pnl", "worst_drawdown", "trades_allowed"], ascending=[False, False, True])
        row = cand.iloc[0].to_dict()
        result[str(region)] = {k: (float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else v) for k, v in row.items()}
    return result


def operational_verdicts(cand_summary: pd.DataFrame, trade_summary: pd.DataFrame, profile_summary: pd.DataFrame, family: pd.DataFrame) -> dict:
    best = best_profile_by_region(profile_summary)
    regions = sorted(set(cand_summary.get("region", pd.Series(dtype=str)).astype(str)) | set(trade_summary.get("region", pd.Series(dtype=str)).astype(str)) | set(profile_summary.get("region", pd.Series(dtype=str)).astype(str)))
    verdicts = {}
    for region in regions:
        b = best.get(region, {})
        trades = int(b.get("trades_allowed", 0) or 0)
        pnl = float(b.get("realistic_pnl", 0) or 0)
        dd = float(b.get("worst_drawdown", 0) or 0)
        best_profile = b.get("profile", "NONE")
        if region == "AUS":
            if best_profile == "INSUFFICIENT_SETTLED_SAMPLE" or trades < 20:
                readiness = "AUS_RESEARCH_ONLY_INSUFFICIENT_SETTLED_SAMPLE"
            elif pnl > 0 and dd > -100:
                readiness = "AUS_WATCHLIST_PROMISING_NOT_PROMOTED"
            elif dd <= -200 or pnl < -100:
                readiness = "AUS_RESEARCH_ONLY_HOSTILE_OR_UNPROVEN"
            else:
                readiness = "AUS_RESEARCH_ONLY_CONTINUE_COLLECTION"
        elif region == "UK_IE":
            readiness = "UK_IE_BASELINE_CONTINUE_WITH_REGION_GOVERNANCE"
        else:
            readiness = "UNKNOWN_REGION_RESEARCH_ONLY"
        verdicts[region] = {
            "best_profile": best_profile,
            "best_profile_pnl": round(pnl, 2),
            "best_profile_drawdown": round(dd, 2),
            "best_profile_trades": trades,
            "readiness_verdict": readiness,
        }
    tsp_regions = family[(family["behavioural_family"] == "TIGHT_SPREAD_PERSISTENCE")][["region", "total_pnl", "trades"]].to_dict("records") if not family.empty else []
    aus = verdicts.get("AUS", {})
    uk = verdicts.get("UK_IE", {})
    if aus and uk and aus.get("best_profile") == uk.get("best_profile"):
        confidence = "EARLY_ALIGNMENT_BUT_KEEP_REGION_SEPARATE"
    elif aus:
        confidence = "REGION_SPECIFIC_GOVERNANCE_REQUIRED"
    else:
        confidence = "AUS_DATA_NOT_AVAILABLE_YET"
    return {
        "generated_utc": utc_now(),
        "research_only": True,
        "region_verdicts": verdicts,
        "cross_region_confidence": confidence,
        "tight_spread_persistence_by_region": tsp_regions,
        "combined_status": "REGION_AWARE_RESEARCH_CONTINUE_NO_PROMOTION_TO_LIVE",
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_strategy_config": False,
            "modifies_db_schema": False,
            "writes_only": str(OUTPUT_DIR),
        },
    }


def write_plain_english(verdicts: dict, trade_summary: pd.DataFrame, profile_summary: pd.DataFrame, out_path: Path) -> None:
    lines = []
    lines.append("# AUS Region Comparative Intelligence Report v19.1")
    lines.append("")
    lines.append(f"Generated UTC: {utc_now()}")
    lines.append("")
    lines.append("## Plain-English Verdict")
    lines.append("")
    lines.append("This phase treats AUS as a separate research regime. It does not assume that UK/IRE behaviour transfers automatically.")
    lines.append("")
    for region, verdict in verdicts.get("region_verdicts", {}).items():
        lines.append(f"### {region}")
        lines.append(f"- Best profile: **{verdict.get('best_profile', 'NONE')}**")
        lines.append(f"- Best-profile P&L: **{verdict.get('best_profile_pnl', 0)}**")
        lines.append(f"- Best-profile drawdown: **{verdict.get('best_profile_drawdown', 0)}**")
        lines.append(f"- Verdict: **{verdict.get('readiness_verdict', 'UNKNOWN')}**")
        lines.append("")
    lines.append("## Cross-Region Confidence")
    lines.append("")
    lines.append(f"**{verdicts.get('cross_region_confidence', 'UNKNOWN')}**")
    lines.append("")
    lines.append("## Interpretation")
    lines.append("")
    lines.append("AUS should remain research-only until it has enough qualified, settled shadow trades under region-specific governance. The useful question is not whether AUS creates more volume, because apparently humans never tire of overtrading, but whether its behavioural families survive realism as cleanly as UK/IRE.")
    out_path.write_text("\n".join(lines), encoding="utf-8")


def run(project_root: Optional[Path] = None) -> dict:
    root = Path(project_root or Path.cwd())
    out_dir = root / OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    # Accept both normal project layout and uploaded zip layout where export folders were flattened.
    live_dir = first_existing(root / "Exports" / "LiveShadowPaperTrader_v19_1", root / "LiveShadowPaperTrader_v19_1")
    sel_dir = first_existing(root / "Exports" / "SelectivityGovernanceRefinement_v19_1", root / "SelectivityGovernanceRefinement_v19_1")
    surv_dir = first_existing(root / "Exports" / "CandidateSurvivability_v19_1", root / "CandidateSurvivability_v19_1")

    ledger, ledger_meta = safe_read_csv(live_dir / "live_shadow_trade_ledger_v19_1.csv")
    closed, closed_meta = safe_read_csv(live_dir / "live_shadow_closed_trades_v19_1.csv")
    existing_profiles, profile_meta = safe_read_csv(sel_dir / "selectivity_profile_comparison_v19_1.csv")
    existing_filtered, filtered_meta = safe_read_csv(sel_dir / "selectivity_filtered_trade_ledger_v19_1.csv")
    candidates, cand_meta = safe_read_csv(surv_dir / "candidate_survivability_states_v19_1.csv")
    status_json, status_meta = safe_read_json(live_dir / "live_shadow_status_v19_1.json")

    trades_source = ledger if not ledger.empty else closed
    trades = normalise_trades(trades_source)
    candidates_n = normalise_candidates(candidates)
    profiled = apply_profiles(trades)

    cand_summary = candidate_summary(candidates_n)
    trade_summary = trade_performance(trades)
    family = family_survivability(trades)
    profile_summary = summarize_profile_region(profiled)
    longi = longitudinal(profiled)
    verdicts = operational_verdicts(cand_summary, trade_summary, profile_summary, family)

    rejected = profiled[~profiled.get("selectivity_allowed", pd.Series(dtype=bool))].copy() if not profiled.empty else pd.DataFrame()
    if not rejected.empty:
        rejected = rejected[[c for c in ["region", "selectivity_profile", "behavioural_family", "rejection_reason", "hostile_reasons", "realistic_pnl", "execution_quality_score", "filled_fraction", "event_name", "runner_name", "opened_time_utc"] if c in rejected.columns]]

    # Output required files
    cand_summary.to_csv(out_dir / "region_candidate_summary_v19_1.csv", index=False)
    trade_summary.to_csv(out_dir / "region_trade_performance_v19_1.csv", index=False)
    family.to_csv(out_dir / "region_family_survivability_v19_1.csv", index=False)
    profile_summary.to_csv(out_dir / "region_selectivity_profile_comparison_v19_1.csv", index=False)
    longi.to_csv(out_dir / "longitudinal_region_progression_v19_1.csv", index=False)
    profiled.to_csv(out_dir / "region_profiled_trade_ledger_v19_1.csv", index=False)
    rejected.to_csv(out_dir / "region_rejected_trade_reasons_v19_1.csv", index=False)
    (out_dir / "cross_region_governance_summary_v19_1.json").write_text(json.dumps(verdicts, indent=2), encoding="utf-8")
    (out_dir / "region_operational_verdicts_v19_1.json").write_text(json.dumps(verdicts.get("region_verdicts", {}), indent=2), encoding="utf-8")
    write_plain_english(verdicts, trade_summary, profile_summary, out_dir / "aus_plain_english_research_report_v19_1.md")

    status = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": utc_now(),
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "input_meta": {
            "live_shadow_trade_ledger": ledger_meta,
            "live_shadow_closed_trades": closed_meta,
            "existing_selectivity_profiles": profile_meta,
            "existing_selectivity_filtered_ledger": filtered_meta,
            "candidate_survivability_states": cand_meta,
            "live_shadow_status_json": status_meta,
            "normalised_trade_rows": int(len(trades)),
            "normalised_candidate_rows": int(len(candidates_n)),
        },
        "report_meta": {
            "regions_seen": sorted(profile_summary.get("region", pd.Series(dtype=str)).astype(str).unique().tolist()) if not profile_summary.empty else [],
            "profile_rows": int(len(profile_summary)),
            "family_rows": int(len(family)),
            "candidate_summary_rows": int(len(cand_summary)),
            "trade_summary_rows": int(len(trade_summary)),
            "longitudinal_rows": int(len(longi)),
        },
        "region_verdicts": verdicts,
        "safety": {
            "research_only": True,
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_strategy_config": False,
            "modifies_db_schema": False,
            "modifies_db_rows": False,
            "writes_production_trade_tables": False,
            "output_dir": str(OUTPUT_DIR),
        },
        "outputs": {
            "region_candidate_summary": str(OUTPUT_DIR / "region_candidate_summary_v19_1.csv"),
            "region_trade_performance": str(OUTPUT_DIR / "region_trade_performance_v19_1.csv"),
            "region_family_survivability": str(OUTPUT_DIR / "region_family_survivability_v19_1.csv"),
            "region_selectivity_profile_comparison": str(OUTPUT_DIR / "region_selectivity_profile_comparison_v19_1.csv"),
            "cross_region_governance_summary": str(OUTPUT_DIR / "cross_region_governance_summary_v19_1.json"),
            "plain_english": str(OUTPUT_DIR / "aus_plain_english_research_report_v19_1.md"),
            "longitudinal": str(OUTPUT_DIR / "longitudinal_region_progression_v19_1.csv"),
            "region_operational_verdicts": str(OUTPUT_DIR / "region_operational_verdicts_v19_1.json"),
            "profiled_trade_ledger": str(OUTPUT_DIR / "region_profiled_trade_ledger_v19_1.csv"),
            "rejected_reasons": str(OUTPUT_DIR / "region_rejected_trade_reasons_v19_1.csv"),
            "status": str(OUTPUT_DIR / "aus_region_comparative_status_v19_1.json"),
        },
        "known_limitations": [
            "AUS is evaluated as a research regime only. It is not promoted to deployment by this engine.",
            "Winner status depends on the upstream live-shadow result feed; if unavailable, winner-specific conclusions remain limited.",
            "Profile testing is counterfactual modelling from the shadow ledger, not a Betfair order-fill confirmation.",
        ],
    }
    (out_dir / "aus_region_comparative_status_v19_1.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def main() -> None:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--project-root", default=".", help="Project root. Defaults to current directory.")
    parser.add_argument("--once", action="store_true", help="Run one comparative intelligence cycle.")
    args = parser.parse_args()
    status = run(Path(args.project_root))
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
