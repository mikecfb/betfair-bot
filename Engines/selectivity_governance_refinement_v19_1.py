"""
Selectivity & Governance Refinement Engine v19.1

Research-only additive analysis layer.

Reads the v19.1 Live Shadow Paper Trader outputs and models stricter selection
profiles without touching scanner/cadence/config/DB/runtime trade tables.

Outputs are isolated to:
    Exports/SelectivityGovernanceRefinement_v19_1/
"""
from __future__ import annotations

import argparse
import json
import math
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

VERSION = "v19_1"
TOOL_NAME = "Selectivity & Governance Refinement Engine v19.1"
MODE = "RESEARCH_ONLY_NO_LIVE_BETTING"
STARTING_BANK = 1000.0

LIVE_SHADOW_DIR = Path("Exports") / "LiveShadowPaperTrader_v19_1"
EXPORT_DIR = Path("Exports") / "SelectivityGovernanceRefinement_v19_1"

INPUTS = {
    "live_shadow_trade_ledger": LIVE_SHADOW_DIR / "live_shadow_trade_ledger_v19_1.csv",
    "live_shadow_closed_trades": LIVE_SHADOW_DIR / "live_shadow_closed_trades_v19_1.csv",
    "daily_operational_report": LIVE_SHADOW_DIR / "daily_operational_report_v19_1.csv",
    "family_performance": LIVE_SHADOW_DIR / "family_performance_v19_1.csv",
    "governance_effectiveness": LIVE_SHADOW_DIR / "governance_effectiveness_v19_1.csv",
    "model_summary": LIVE_SHADOW_DIR / "live_shadow_model_summary_v19_1.json",
    "status": LIVE_SHADOW_DIR / "live_shadow_status_v19_1.json",
}

OUTPUTS = {
    "profile_comparison": EXPORT_DIR / "selectivity_profile_comparison_v19_1.csv",
    "filtered_ledger": EXPORT_DIR / "selectivity_filtered_trade_ledger_v19_1.csv",
    "rejected_reasons": EXPORT_DIR / "rejected_trade_reasons_v19_1.csv",
    "family_report": EXPORT_DIR / "family_selectivity_report_v19_1.csv",
    "profile_summary": EXPORT_DIR / "governance_profile_summary_v19_1.json",
    "plain_english": EXPORT_DIR / "daily_selectivity_plain_english_report_v19_1.md",
    "longitudinal": EXPORT_DIR / "longitudinal_selectivity_progression_v19_1.csv",
    "status": EXPORT_DIR / "selectivity_governance_status_v19_1.json",
}

PROHIBITED_STRINGS = [
    "placeOrders",
    "place_orders",
    "cancelOrders",
    "cancel_orders",
    "replaceOrders",
    "replace_orders",
    "INSERT INTO paper_trades",
    "UPDATE paper_trades",
    "ALTER TABLE",
    "CREATE TABLE",
    "DROP TABLE",
    "strategy_config.json",
    "betfairlightweight.APIClient",
]

STRONG_FAMILIES = {
    "TIGHT_SPREAD_PERSISTENCE",
    "LOW_MAE_CONTINUATION",
    "HIGH_CONTINUATION_QUALITY",
    "MFE_DOMINANT_CONTINUATION",
}

ELITE_FAMILIES = {"TIGHT_SPREAD_PERSISTENCE"}

WEAK_FAMILIES = {
    "UNCLASSIFIED_LIVE_CANDIDATE",
    "UNKNOWN",
    "NONE",
    "",
}


@dataclass(frozen=True)
class SelectivityProfile:
    name: str
    description: str
    min_execution_quality: float
    min_fill_fraction: float
    allow_unclassified: bool
    unclassified_min_quality: float
    allowed_families: Optional[set] = None
    max_daily_trades: int = 999999
    max_family_daily_trades: int = 999999
    loss_cooldown_after: int = 999999
    drawdown_lockdown: float = -999999.0
    block_hostile_regime: bool = False
    max_stake: Optional[float] = None


PROFILES: List[SelectivityProfile] = [
    SelectivityProfile(
        name="BASELINE",
        description="Actual live-shadow ledger as recorded. No additional selectivity model applied.",
        min_execution_quality=0,
        min_fill_fraction=0,
        allow_unclassified=True,
        unclassified_min_quality=0,
        max_daily_trades=999999,
        max_family_daily_trades=999999,
    ),
    SelectivityProfile(
        name="LOOSE",
        description="Small quality uplift. Blocks the weakest fills and the lowest-quality unclassified candidates.",
        min_execution_quality=68,
        min_fill_fraction=0.25,
        allow_unclassified=True,
        unclassified_min_quality=78,
        max_daily_trades=240,
        max_family_daily_trades=120,
        loss_cooldown_after=6,
        drawdown_lockdown=-120,
    ),
    SelectivityProfile(
        name="BALANCED",
        description="Portfolio governance profile. Strong-family preference, controlled daily exposure and moderate loss cooldown.",
        min_execution_quality=74,
        min_fill_fraction=0.5,
        allow_unclassified=False,
        unclassified_min_quality=999,
        allowed_families=STRONG_FAMILIES,
        max_daily_trades=120,
        max_family_daily_trades=65,
        loss_cooldown_after=4,
        drawdown_lockdown=-75,
        block_hostile_regime=True,
    ),
    SelectivityProfile(
        name="STRICT",
        description="High-selectivity survivability profile. Strong families only, stricter execution quality and tighter loss control.",
        min_execution_quality=80,
        min_fill_fraction=0.5,
        allow_unclassified=False,
        unclassified_min_quality=999,
        allowed_families=STRONG_FAMILIES,
        max_daily_trades=70,
        max_family_daily_trades=45,
        loss_cooldown_after=3,
        drawdown_lockdown=-45,
        block_hostile_regime=True,
    ),
    SelectivityProfile(
        name="ELITE_ONLY",
        description="Core survivor profile. Allows only the family that repeatedly survived realism phases, with very tight risk controls.",
        min_execution_quality=84,
        min_fill_fraction=0.75,
        allow_unclassified=False,
        unclassified_min_quality=999,
        allowed_families=ELITE_FAMILIES,
        max_daily_trades=35,
        max_family_daily_trades=35,
        loss_cooldown_after=2,
        drawdown_lockdown=-25,
        block_hostile_regime=True,
    ),
]


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_dirs() -> None:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        f = float(value)
        return f if math.isfinite(f) else default
    except Exception:
        return default


def safe_int(value: Any, default: int = 0) -> int:
    try:
        return int(float(value))
    except Exception:
        return default


def norm_text(value: Any, default: str = "") -> str:
    if value is None:
        return default
    try:
        if pd.isna(value):
            return default
    except Exception:
        pass
    return str(value)


def read_csv(path: Path) -> Tuple[pd.DataFrame, Dict[str, Any]]:
    meta = {"path": str(path), "exists": path.exists(), "loaded": False, "rows": 0, "error": None, "columns": []}
    if not path.exists():
        return pd.DataFrame(), meta
    try:
        df = pd.read_csv(path, low_memory=False)
        meta.update({"loaded": True, "rows": int(len(df)), "columns": list(map(str, df.columns))})
        return df, meta
    except Exception as exc:
        meta["error"] = repr(exc)
        return pd.DataFrame(), meta


def read_json(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"path": str(path), "exists": False, "loaded": False}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return {"path": str(path), "exists": True, "loaded": True, "data": data}
    except Exception as exc:
        return {"path": str(path), "exists": True, "loaded": False, "error": repr(exc)}


def first_col(df: pd.DataFrame, names: Iterable[str]) -> Optional[str]:
    lower = {str(c).lower(): c for c in df.columns}
    for name in names:
        if name in df.columns:
            return name
        key = str(name).lower()
        if key in lower:
            return lower[key]
    return None


def series(df: pd.DataFrame, names: Iterable[str], default: Any = "") -> pd.Series:
    col = first_col(df, names)
    if col is None:
        return pd.Series([default] * len(df), index=df.index)
    return df[col].fillna(default)


def derive_date(df: pd.DataFrame) -> pd.Series:
    ts_col = first_col(df, ["opened_time_utc", "scan_time_utc", "generated_utc", "timestamp"])
    if ts_col:
        ts = pd.to_datetime(df[ts_col], utc=True, errors="coerce")
        out = ts.dt.date.astype(str)
        return out.replace("NaT", "UNKNOWN")
    return pd.Series([datetime.now(timezone.utc).date().isoformat()] * len(df), index=df.index)


def infer_hostile_regime(row: pd.Series) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    execution_quality = safe_float(row.get("execution_quality_score"), 100)
    filled_fraction = safe_float(row.get("filled_fraction"), 1)
    spread_ticks = safe_float(row.get("spread_ticks"), 0)
    fill_score = safe_float(row.get("fill_score"), 100)
    state = norm_text(row.get("shadow_state", "")).upper()
    notes = " ".join(norm_text(row.get(k, "")) for k in ["governance_reasons", "result_class", "settlement_state", "notes"]).upper()

    if execution_quality < 72:
        reasons.append("execution quality below stability threshold")
    if filled_fraction < 0.5:
        reasons.append("partial/weak fill conditions")
    if spread_ticks and spread_ticks > 3:
        reasons.append("spread instability")
    if fill_score and fill_score < 55:
        reasons.append("weak fill viability")
    if "PARTIAL" in state:
        reasons.append("partial-fill state")
    if any(word in notes for word in ["HOSTILE", "VOLATILITY", "STOP_HIT", "CONSERVATIVE_LOSS", "FAILED"]):
        reasons.append("adverse/hostile outcome marker")
    return bool(reasons), reasons


def normalise_ledger(raw: pd.DataFrame) -> pd.DataFrame:
    if raw.empty:
        return pd.DataFrame()
    df = raw.copy()
    df["profile_trade_date"] = derive_date(df)
    df["trade_id"] = series(df, ["trade_id"], "").astype(str)
    if df["trade_id"].eq("").all():
        df["trade_id"] = [f"synthetic_{i:06d}" for i in range(len(df))]
    df["behavioural_family"] = series(df, ["behavioural_family", "family"], "UNCLASSIFIED_LIVE_CANDIDATE").astype(str).str.upper().str.replace("-", "_", regex=False)
    df["stake"] = pd.to_numeric(series(df, ["stake"], 0), errors="coerce").fillna(0.0)
    df["realistic_pnl"] = pd.to_numeric(series(df, ["realistic_pnl", "actual_net_profit", "pnl"], 0), errors="coerce").fillna(0.0)
    df["expected_trade_pnl"] = pd.to_numeric(series(df, ["expected_trade_pnl", "expected_net_profit"], 0), errors="coerce").fillna(0.0)
    df["execution_quality_score"] = pd.to_numeric(series(df, ["execution_quality_score", "match_realism_score", "fill_probability_score", "fill_score"], 0), errors="coerce").fillna(0.0)
    df["filled_fraction"] = pd.to_numeric(series(df, ["filled_fraction"], 1), errors="coerce").fillna(1.0)
    df["settlement_state"] = series(df, ["settlement_state", "actual_result", "realistic_result"], "UNKNOWN").astype(str)
    df["result_class"] = series(df, ["result_class", "closed_reason", "realistic_result"], "UNKNOWN").astype(str)
    df["shadow_state"] = series(df, ["shadow_state", "entry_match_status"], "UNKNOWN").astype(str)
    df["runner_name"] = series(df, ["runner_name", "selection_name"], "")
    df["market_id"] = series(df, ["market_id"], "")
    df["selection_id"] = series(df, ["selection_id", "runner_id"], "")
    df["event_name"] = series(df, ["event_name", "event"], "")
    df["market_name"] = series(df, ["market_name"], "")
    df["start_time_utc"] = series(df, ["start_time_utc", "market_start_time"], "")
    df["opened_time_utc"] = series(df, ["opened_time_utc", "scan_time_utc", "generated_utc"], "")
    df["is_trade"] = df["stake"] > 0
    df["is_closed"] = ~df["settlement_state"].astype(str).str.upper().eq("OPEN")
    df["is_profitable"] = df["realistic_pnl"] > 0
    hostile_flags = df.apply(infer_hostile_regime, axis=1)
    df["hostile_regime"] = [x[0] for x in hostile_flags]
    df["hostile_reasons"] = ["; ".join(x[1]) for x in hostile_flags]
    # Keep only actual attempted shadow trades for selectivity modelling.
    return df[df["is_trade"]].copy().sort_values(["profile_trade_date", "opened_time_utc", "trade_id"], kind="stable")


def load_inputs() -> Tuple[pd.DataFrame, Dict[str, Any]]:
    meta: Dict[str, Any] = {"inputs": {}, "json_inputs": {}}
    ledger, ledger_meta = read_csv(INPUTS["live_shadow_trade_ledger"])
    meta["inputs"]["live_shadow_trade_ledger"] = ledger_meta
    if ledger.empty:
        closed, closed_meta = read_csv(INPUTS["live_shadow_closed_trades"])
        meta["inputs"]["live_shadow_closed_trades"] = closed_meta
        ledger = closed
    else:
        closed, closed_meta = read_csv(INPUTS["live_shadow_closed_trades"])
        meta["inputs"]["live_shadow_closed_trades"] = closed_meta
    for key in ["daily_operational_report", "family_performance", "governance_effectiveness"]:
        _, m = read_csv(INPUTS[key])
        meta["inputs"][key] = m
    for key in ["model_summary", "status"]:
        meta["json_inputs"][key] = read_json(INPUTS[key])
    norm = normalise_ledger(ledger)
    meta["normalised_trade_rows"] = int(len(norm))
    meta["closed_rows"] = int(norm["is_closed"].sum()) if not norm.empty else 0
    return norm, meta


def baseline_profile_row(ledger: pd.DataFrame) -> Dict[str, Any]:
    return profile_metrics("BASELINE", ledger.assign(selectivity_allowed=True, rejection_reason="BASELINE_INCLUDED"), "Actual live-shadow baseline; no extra filtering.")


def row_precheck(row: pd.Series, profile: SelectivityProfile) -> Tuple[bool, List[str]]:
    if profile.name == "BASELINE":
        return True, ["baseline included"]
    reasons: List[str] = []
    family = norm_text(row.get("behavioural_family", "UNCLASSIFIED_LIVE_CANDIDATE")).upper()
    quality = safe_float(row.get("execution_quality_score"), 0)
    filled_fraction = safe_float(row.get("filled_fraction"), 0)
    hostile = bool(row.get("hostile_regime", False))

    if profile.allowed_families is not None and family not in profile.allowed_families:
        if family in WEAK_FAMILIES:
            reasons.append("blocked weak/unclassified family")
        else:
            reasons.append(f"family not in profile whitelist: {family}")
    elif family in WEAK_FAMILIES and not profile.allow_unclassified:
        reasons.append("unclassified candidates blocked")
    elif family in WEAK_FAMILIES and quality < profile.unclassified_min_quality:
        reasons.append("unclassified candidate below exceptional-quality threshold")

    if quality < profile.min_execution_quality:
        reasons.append(f"execution quality {quality:.1f} below {profile.min_execution_quality:.1f}")
    if filled_fraction < profile.min_fill_fraction:
        reasons.append(f"filled fraction {filled_fraction:.2f} below {profile.min_fill_fraction:.2f}")
    if profile.block_hostile_regime and hostile:
        hostile_reasons = norm_text(row.get("hostile_reasons", "hostile regime"))
        reasons.append(f"hostile regime blocked: {hostile_reasons}")
    if profile.max_stake is not None and safe_float(row.get("stake"), 0) > profile.max_stake:
        reasons.append("stake exceeds profile max stake")
    return len(reasons) == 0, reasons


def apply_profile(ledger: pd.DataFrame, profile: SelectivityProfile) -> pd.DataFrame:
    if ledger.empty:
        return pd.DataFrame()
    rows: List[Dict[str, Any]] = []
    date_counts: Dict[str, int] = {}
    family_counts: Dict[Tuple[str, str], int] = {}
    consecutive_losses: Dict[str, int] = {}
    cumulative_pnl_by_date: Dict[str, float] = {}
    peak_pnl_by_date: Dict[str, float] = {}
    locked_dates: set = set()

    for _, r in ledger.iterrows():
        row = r.to_dict()
        date = norm_text(row.get("profile_trade_date", "UNKNOWN"), "UNKNOWN")
        family = norm_text(row.get("behavioural_family", "UNCLASSIFIED_LIVE_CANDIDATE")).upper()
        allowed, reasons = row_precheck(r, profile)

        if profile.name != "BASELINE":
            if date_counts.get(date, 0) >= profile.max_daily_trades:
                allowed = False
                reasons.append(f"daily trade cap reached ({profile.max_daily_trades})")
            if family_counts.get((date, family), 0) >= profile.max_family_daily_trades:
                allowed = False
                reasons.append(f"family daily cap reached for {family} ({profile.max_family_daily_trades})")
            if consecutive_losses.get(date, 0) >= profile.loss_cooldown_after:
                allowed = False
                reasons.append(f"loss cooldown active after {profile.loss_cooldown_after} consecutive losses")
            if date in locked_dates:
                allowed = False
                reasons.append(f"drawdown lockdown active below {profile.drawdown_lockdown:.2f}")

        pnl = safe_float(row.get("realistic_pnl"), 0)
        is_closed = bool(row.get("is_closed", False))
        if allowed:
            date_counts[date] = date_counts.get(date, 0) + 1
            family_counts[(date, family)] = family_counts.get((date, family), 0) + 1
            # Only closed trades affect realised profile P&L and cooldown state.
            if is_closed:
                cumulative_pnl_by_date[date] = cumulative_pnl_by_date.get(date, 0.0) + pnl
                peak_pnl_by_date[date] = max(peak_pnl_by_date.get(date, 0.0), cumulative_pnl_by_date[date])
                dd = cumulative_pnl_by_date[date] - peak_pnl_by_date[date]
                if pnl < 0:
                    consecutive_losses[date] = consecutive_losses.get(date, 0) + 1
                elif pnl > 0:
                    consecutive_losses[date] = 0
                if dd <= profile.drawdown_lockdown:
                    locked_dates.add(date)
        row.update({
            "selectivity_profile": profile.name,
            "selectivity_allowed": bool(allowed),
            "rejection_reason": "ALLOWED" if allowed else "; ".join(reasons) if reasons else "REJECTED_UNKNOWN_REASON",
            "selectivity_description": profile.description,
            "profile_realistic_pnl": pnl if allowed and is_closed else 0.0,
            "profile_counted_closed": bool(allowed and is_closed),
            "profile_counted_trade": bool(allowed),
        })
        rows.append(row)
    return pd.DataFrame(rows)


def drawdown_from_pnl(series: pd.Series) -> float:
    if series.empty:
        return 0.0
    curve = pd.to_numeric(series, errors="coerce").fillna(0).cumsum()
    dd = curve - curve.cummax()
    return round(float(dd.min()), 2) if not dd.empty else 0.0


def profile_metrics(profile_name: str, profiled: pd.DataFrame, description: str) -> Dict[str, Any]:
    if profiled.empty:
        return {
            "profile": profile_name, "description": description, "trades_allowed": 0, "trades_rejected": 0,
            "closed_trades": 0, "profitable_trades": 0, "strike_rate_percent": 0.0, "realistic_pnl": 0.0,
            "equity": STARTING_BANK, "worst_drawdown": 0.0, "best_family": "NONE", "worst_family": "NONE",
            "trade_reduction_percent": 0.0, "operational_verdict": "NO_DATA_YET"
        }
    allowed = profiled[profiled["selectivity_allowed"] == True].copy()
    rejected = profiled[profiled["selectivity_allowed"] != True].copy()
    closed = allowed[allowed["profile_counted_closed"] == True].copy()
    pnl = round(float(pd.to_numeric(closed.get("profile_realistic_pnl", 0), errors="coerce").fillna(0).sum()), 2) if not closed.empty else 0.0
    profitable = int((pd.to_numeric(closed.get("profile_realistic_pnl", 0), errors="coerce").fillna(0) > 0).sum()) if not closed.empty else 0
    strike = round(100 * profitable / len(closed), 2) if len(closed) else 0.0
    dd = drawdown_from_pnl(closed.get("profile_realistic_pnl", pd.Series(dtype="float64")))
    base_count = len(profiled)
    reduction = round(100 * (1 - len(allowed) / base_count), 2) if base_count else 0.0
    fam_sum = closed.groupby("behavioural_family")["profile_realistic_pnl"].sum().sort_values(ascending=False) if not closed.empty and "behavioural_family" in closed else pd.Series(dtype="float64")
    best = str(fam_sum.index[0]) if len(fam_sum) else "NONE"
    worst = str(fam_sum.sort_values().index[0]) if len(fam_sum) else "NONE"
    verdict = verdict_for(pnl, dd, len(allowed), len(closed), reduction)
    return {
        "profile": profile_name,
        "description": description,
        "trades_allowed": int(len(allowed)),
        "trades_rejected": int(len(rejected)),
        "closed_trades": int(len(closed)),
        "profitable_trades": profitable,
        "strike_rate_percent": strike,
        "realistic_pnl": pnl,
        "equity": round(STARTING_BANK + pnl, 2),
        "worst_drawdown": dd,
        "best_family": best,
        "worst_family": worst,
        "trade_reduction_percent": reduction,
        "operational_verdict": verdict,
    }


def verdict_for(pnl: float, drawdown: float, trades: int, closed: int, reduction: float) -> str:
    if trades == 0:
        return "NO_TRADES_ALLOWED_PROFILE_TOO_STRICT"
    if closed == 0:
        return "TRADES_OPEN_AWAITING_SETTLEMENT"
    if pnl > 0 and drawdown >= -25 and reduction >= 50:
        return "IMPROVED_SELECTIVITY_PROMISING"
    if pnl > 0:
        return "POSITIVE_PROFILE_MONITOR_RISK"
    if pnl == 0:
        return "FLAT_PROFILE"
    if drawdown <= -100:
        return "REJECT_PROFILE_DRAWDOWN_TOO_HIGH"
    if reduction >= 70 and drawdown > -60:
        return "LOSS_REDUCED_BUT_EDGE_NOT_CONFIRMED"
    return "NEGATIVE_PROFILE_NOT_ENOUGH_PROTECTION"


def build_reports(ledger: pd.DataFrame) -> Dict[str, Any]:
    all_profiled: List[pd.DataFrame] = []
    comparison_rows: List[Dict[str, Any]] = []
    for profile in PROFILES:
        profiled = apply_profile(ledger, profile)
        all_profiled.append(profiled)
        comparison_rows.append(profile_metrics(profile.name, profiled, profile.description))
    combined = pd.concat(all_profiled, ignore_index=True, sort=False) if all_profiled else pd.DataFrame()
    comparison = pd.DataFrame(comparison_rows)

    if not comparison.empty:
        baseline_pnl = safe_float(comparison.loc[comparison["profile"] == "BASELINE", "realistic_pnl"].iloc[0], 0) if (comparison["profile"] == "BASELINE").any() else 0.0
        baseline_dd = safe_float(comparison.loc[comparison["profile"] == "BASELINE", "worst_drawdown"].iloc[0], 0) if (comparison["profile"] == "BASELINE").any() else 0.0
        comparison["pnl_vs_baseline"] = (pd.to_numeric(comparison["realistic_pnl"], errors="coerce").fillna(0) - baseline_pnl).round(2)
        comparison["drawdown_vs_baseline"] = (pd.to_numeric(comparison["worst_drawdown"], errors="coerce").fillna(0) - baseline_dd).round(2)
        rankable = comparison[comparison["profile"] != "BASELINE"].copy()
        if not rankable.empty:
            # Better profile = P&L improvement first, then lower drawdown, then reasonable number of trades.
            rankable["score"] = (
                pd.to_numeric(rankable["pnl_vs_baseline"], errors="coerce").fillna(0) * 2
                + pd.to_numeric(rankable["drawdown_vs_baseline"], errors="coerce").fillna(0) * 0.8
                + pd.to_numeric(rankable["strike_rate_percent"], errors="coerce").fillna(0) * 0.25
            )
            best_profile = str(rankable.sort_values("score", ascending=False).iloc[0]["profile"])
        else:
            best_profile = "BASELINE"
    else:
        best_profile = "NONE"

    # Rejections summary.
    rejected = combined[combined.get("selectivity_allowed", False) != True].copy() if not combined.empty else pd.DataFrame()
    if not rejected.empty:
        rejected_summary = rejected.groupby(["selectivity_profile", "rejection_reason"], dropna=False).size().reset_index(name="rejected_count").sort_values(["selectivity_profile", "rejected_count"], ascending=[True, False])
    else:
        rejected_summary = pd.DataFrame(columns=["selectivity_profile", "rejection_reason", "rejected_count"])

    # Family report.
    allowed = combined[combined.get("selectivity_allowed", False) == True].copy() if not combined.empty else pd.DataFrame()
    if not allowed.empty:
        allowed["profile_realistic_pnl"] = pd.to_numeric(allowed.get("profile_realistic_pnl", 0), errors="coerce").fillna(0)
        family = allowed.groupby(["selectivity_profile", "behavioural_family"], dropna=False).agg(
            trades_allowed=("trade_id", "count"),
            closed_trades=("profile_counted_closed", "sum"),
            realistic_pnl=("profile_realistic_pnl", "sum"),
            avg_execution_quality=("execution_quality_score", "mean"),
        ).reset_index()
        family["realistic_pnl"] = family["realistic_pnl"].round(2)
        family["avg_execution_quality"] = family["avg_execution_quality"].round(2)
    else:
        family = pd.DataFrame(columns=["selectivity_profile", "behavioural_family", "trades_allowed", "closed_trades", "realistic_pnl", "avg_execution_quality"])

    # Longitudinal daily profile progression.
    if not combined.empty:
        daily = combined[combined.get("selectivity_allowed", False) == True].copy()
        daily["profile_realistic_pnl"] = pd.to_numeric(daily.get("profile_realistic_pnl", 0), errors="coerce").fillna(0)
        long = daily.groupby(["profile_trade_date", "selectivity_profile"], dropna=False).agg(
            trades_allowed=("trade_id", "count"),
            closed_trades=("profile_counted_closed", "sum"),
            realistic_pnl=("profile_realistic_pnl", "sum"),
        ).reset_index().sort_values(["selectivity_profile", "profile_trade_date"])
        long["cumulative_pnl"] = long.groupby("selectivity_profile")["realistic_pnl"].cumsum().round(2)
        long["rolling_7_day_pnl"] = long.groupby("selectivity_profile")["realistic_pnl"].transform(lambda s: s.rolling(7, min_periods=1).sum()).round(2)
        long["realistic_pnl"] = long["realistic_pnl"].round(2)
    else:
        long = pd.DataFrame(columns=["profile_trade_date", "selectivity_profile", "trades_allowed", "closed_trades", "realistic_pnl", "cumulative_pnl", "rolling_7_day_pnl"])

    comparison.to_csv(OUTPUTS["profile_comparison"], index=False)
    combined.to_csv(OUTPUTS["filtered_ledger"], index=False)
    rejected_summary.to_csv(OUTPUTS["rejected_reasons"], index=False)
    family.to_csv(OUTPUTS["family_report"], index=False)
    long.to_csv(OUTPUTS["longitudinal"], index=False)

    summary = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": utc_now(),
        "mode": MODE,
        "best_profile": best_profile,
        "profiles": comparison.to_dict(orient="records"),
        "safety": safety_payload(),
        "outputs": {k: str(v) for k, v in OUTPUTS.items()},
        "known_limitations": [
            "This phase models selectivity using the live-shadow ledger. It does not control the live scanner.",
            "If backed-runner winner status is unknown upstream, this phase cannot infer winners independently.",
            "P&L comparison uses the shadow ledger's existing realistic_pnl values; it does not invent settlement outcomes.",
        ],
    }
    OUTPUTS["profile_summary"].write_text(json.dumps(summary, indent=2), encoding="utf-8")
    OUTPUTS["plain_english"].write_text(build_plain_english(comparison, best_profile), encoding="utf-8")
    return {
        "comparison_rows": int(len(comparison)),
        "filtered_rows": int(len(combined)),
        "rejected_reason_rows": int(len(rejected_summary)),
        "family_rows": int(len(family)),
        "longitudinal_rows": int(len(long)),
        "best_profile": best_profile,
    }


def build_plain_english(comparison: pd.DataFrame, best_profile: str) -> str:
    lines = [
        "# Daily Selectivity & Governance Report v19.1",
        "",
        f"Generated UTC: {utc_now()}",
        "",
        "## Plain English Verdict",
        "",
    ]
    if comparison.empty:
        lines += ["No live-shadow ledger data was available. Run the Live Shadow Paper Trader first, then rerun this phase."]
        return "\n".join(lines)
    baseline = comparison[comparison["profile"] == "BASELINE"].iloc[0].to_dict() if (comparison["profile"] == "BASELINE").any() else {}
    best = comparison[comparison["profile"] == best_profile].iloc[0].to_dict() if best_profile in set(comparison["profile"]) else {}
    lines += [
        f"Baseline live-shadow P&L: £{safe_float(baseline.get('realistic_pnl'), 0):.2f}",
        f"Baseline worst drawdown: £{safe_float(baseline.get('worst_drawdown'), 0):.2f}",
        f"Baseline trades allowed/taken: {safe_int(baseline.get('trades_allowed'), 0)}",
        "",
        f"Best modelled profile: **{best_profile}**",
        f"Profile P&L: £{safe_float(best.get('realistic_pnl'), 0):.2f}",
        f"P&L versus baseline: £{safe_float(best.get('pnl_vs_baseline'), 0):.2f}",
        f"Worst drawdown: £{safe_float(best.get('worst_drawdown'), 0):.2f}",
        f"Trade reduction: {safe_float(best.get('trade_reduction_percent'), 0):.2f}%",
        f"Operational verdict: {norm_text(best.get('operational_verdict'), 'UNKNOWN')}",
        "",
        "## What This Means",
        "",
    ]
    if safe_float(best.get("pnl_vs_baseline"), 0) > 0:
        lines.append("Stricter selection would have improved the live-shadow result for this sample. That supports the current conclusion: the platform is finding too many weak/noisy trades and needs stronger governance.")
    elif safe_float(best.get("trade_reduction_percent"), 0) > 50 and safe_float(best.get("worst_drawdown"), 0) > safe_float(baseline.get("worst_drawdown"), 0):
        lines.append("Stricter selection reduced exposure and drawdown but did not yet prove profitability. That still supports tighter governance, but the acceptance rules need more live data before promotion.")
    else:
        lines.append("No modelled profile clearly improved the baseline. That means either the filter rules need refinement or the current sample is too small/noisy to draw a strong conclusion.")
    lines += ["", "## Profile Comparison", ""]
    for _, r in comparison.iterrows():
        lines.append(f"- **{r['profile']}**: trades {safe_int(r.get('trades_allowed'), 0)}, P&L £{safe_float(r.get('realistic_pnl'), 0):.2f}, drawdown £{safe_float(r.get('worst_drawdown'), 0):.2f}, strike rate {safe_float(r.get('strike_rate_percent'), 0):.2f}%, verdict {r.get('operational_verdict', 'UNKNOWN')}")
    return "\n".join(lines)


def safety_payload() -> Dict[str, Any]:
    return {
        "research_only": True,
        "calls_betfair_api": False,
        "places_orders": False,
        "modifies_scanner": False,
        "modifies_cadence": False,
        "modifies_strategy_config": False,
        "modifies_db_schema": False,
        "modifies_db_rows": False,
        "writes_production_trade_tables": False,
        "output_dir": str(EXPORT_DIR),
    }


def run_once() -> Dict[str, Any]:
    ensure_dirs()
    ledger, input_meta = load_inputs()
    report_meta = build_reports(ledger)
    status = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": utc_now(),
        "mode": MODE,
        "input_meta": input_meta,
        "trade_rows_loaded": int(len(ledger)),
        "closed_rows_loaded": int(ledger["is_closed"].sum()) if not ledger.empty else 0,
        "report_meta": report_meta,
        "safety": safety_payload(),
        "outputs": {k: str(v) for k, v in OUTPUTS.items()},
    }
    OUTPUTS["status"].write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--json", action="store_true", help="Print JSON status only.")
    args = parser.parse_args(argv)
    status = run_once()
    print(json.dumps(status, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
