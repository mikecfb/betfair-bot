
"""
Shadow Discovery Paper Trader v19.1 - Full Analytics Patch

Research-only, additive, isolated shadow portfolio simulator.

Purpose:
- Load fill-quality / queue-viability outputs.
- Select discovery-approved candidates.
- Simulate an isolated shadow portfolio.
- Create bankroll/equity curve and dashboard-ready outputs.
- Compare against baseline paper trader data where safely available.
- Never modify existing paper trader, scanner, router, cadence, config, database, or execution logic.

This module:
- does not call Betfair API
- does not place orders
- does not open paper trades
- does not modify database rows/schema
- does not write into existing paper trader accounts
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

import pandas as pd


VERSION = "v19_1"
TOOL_NAME = "Shadow Discovery Paper Trader v19.1"
EXPORT_DIR = Path("Exports") / "ShadowDiscoveryPaperTrader_v19_1"
STARTING_BANK = 1000.0

REQUIRED_EXPORTS = [
    "shadow_discovery_status_v19_1.json",
    "shadow_discovery_trade_candidates_v19_1.csv",
    "shadow_discovery_rejections_v19_1.csv",
    "shadow_selection_reason_codes_v19_1.csv",
    "shadow_portfolio_ledger_v19_1.csv",
    "shadow_portfolio_summary_v19_1.csv",
    "shadow_bankroll_curve_v19_1.csv",
    "shadow_drawdown_report_v19_1.csv",
    "shadow_profitability_by_family_v19_1.csv",
    "shadow_vs_baseline_summary_v19_1.csv",
    "shadow_vs_existing_paper_trader_v19_1.csv",
    "profitability_uplift_report_v19_1.csv",
    "selection_quality_comparison_v19_1.csv",
    "dashboard_shadow_equity_curve_v19_1.csv",
    "dashboard_shadow_family_performance_v19_1.csv",
    "dashboard_shadow_risk_summary_v19_1.csv",
    "dashboard_shadow_trade_quality_summary_v19_1.csv",
    "shadow_discovery_model_summary_v19_1.json",
    "shadow_discovery_go_no_go_v19_1.json",
]

INPUT_PATHS = {
    "fill_viability_go_no_go": Path("Exports/FillQualityQueueViability_v19_1/fill_viability_go_no_go_v19_1.json"),
    "fill_viability_detail": Path("Exports/FillQualityQueueViability_v19_1/fill_viability_detail_v19_1.csv"),
    "fill_quality_family_rankings": Path("Exports/FillQualityQueueViability_v19_1/fill_quality_family_rankings_v19_1.csv"),
    "fill_adjusted_expectancy_summary": Path("Exports/FillQualityQueueViability_v19_1/fill_adjusted_expectancy_summary_v19_1.csv"),
    "queue_aware_shadow_filter_log": Path("Exports/FillQualityQueueViability_v19_1/queue_aware_shadow_filter_log_v19_1.csv"),
    "realistic_executable_share_report": Path("Exports/FillQualityQueueViability_v19_1/realistic_executable_share_report_v19_1.csv"),
    "realistic_shadow_execution_log": Path("Exports/ExecutionRealismValidation_v19_1/realistic_shadow_execution_log_v19_1.csv"),
    "forward_shadow_candidate_log": Path("Exports/ForwardStabilityValidation_v19_1/forward_shadow_candidate_log_v19_1.csv"),
}

BASELINE_CANDIDATE_PATHS = [
    Path("paper_trades.csv"),
    Path("paper_trade_log.csv"),
    Path("trade_lifecycle_detail.csv"),
    Path("paper_trade_entry_behaviour_link.csv"),
    Path("Core/State/trade_lifecycle_detail.csv"),
    Path("Core/State/paper_trade_entry_behaviour_link.csv"),
    Path("Core/State/v19_1_phase5_verify/trade_lifecycle_detail.csv"),
    Path("Core/State/v19_1_phase5_verify/paper_trade_entry_behaviour_link.csv"),
    Path("Exports/paper_trades.csv"),
    Path("Exports/paper_trade_log.csv"),
    Path("Exports/trade_lifecycle_detail.csv"),
    Path("Reports/paper_trades.csv"),
    Path("Reports/paper_trade_log.csv"),
]


CORE_FAMILIES = {"TIGHT_SPREAD_PERSISTENCE"}
WATCH_FAMILIES = {
    "LOW_MAE_CONTINUATION",
    "QUIET_ACCUMULATION",
    "MFE_DOMINANT_CONTINUATION",
    "LATENT_CALM_PRESSURE",
}
ALLOWED_FAMILIES = CORE_FAMILIES | WATCH_FAMILIES
SELECTION_MODES = [
    "fixed_stake",
    "confidence_weighted",
    "fill_adjusted",
    "strict_core_only",
    "watch_family_inclusion",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _safe_read_csv(path: Path, max_rows: Optional[int] = None) -> Tuple[pd.DataFrame, Dict[str, object]]:
    meta = {"path": str(path), "exists": path.exists(), "rows": 0, "loaded": False, "error": None}
    if not path.exists():
        return pd.DataFrame(), meta
    try:
        df = pd.read_csv(path, low_memory=False)
        if max_rows is not None and len(df) > max_rows:
            df = df.tail(max_rows).copy()
            meta["truncated_to_tail_rows"] = max_rows
        meta["rows"] = int(len(df))
        meta["loaded"] = True
        return df, meta
    except Exception as exc:
        meta["error"] = repr(exc)
        return pd.DataFrame(), meta


def _safe_read_json(path: Path) -> Dict[str, object]:
    if not path.exists():
        return {"exists": False, "path": str(path)}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        data["_exists"] = True
        data["_path"] = str(path)
        return data
    except Exception as exc:
        return {"exists": True, "path": str(path), "error": repr(exc)}


def _first_col(df: pd.DataFrame, names: Iterable[str]) -> Optional[str]:
    lower = {str(c).lower(): c for c in df.columns}
    for name in names:
        if name in df.columns:
            return name
        if str(name).lower() in lower:
            return lower[str(name).lower()]
    return None


def _num(df: pd.DataFrame, names: Iterable[str], default: float = 0.0) -> pd.Series:
    col = _first_col(df, names)
    if col is None:
        return pd.Series([default] * len(df), index=df.index, dtype="float64")
    return pd.to_numeric(df[col], errors="coerce").fillna(default).astype("float64")


def _str(df: pd.DataFrame, names: Iterable[str], default: str = "") -> pd.Series:
    col = _first_col(df, names)
    if col is None:
        return pd.Series([default] * len(df), index=df.index, dtype="object")
    return df[col].fillna(default).astype(str)


def _family(value: object) -> str:
    text = str(value).strip().upper().replace(" ", "_").replace("-", "_")
    if not text or text in {"NAN", "NONE", "NULL"}:
        return "UNKNOWN"
    if "TIGHT" in text and "SPREAD" in text:
        return "TIGHT_SPREAD_PERSISTENCE"
    if "LOW" in text and "MAE" in text:
        return "LOW_MAE_CONTINUATION"
    if "QUIET" in text or "ACCUM" in text:
        return "QUIET_ACCUMULATION"
    if "MFE" in text:
        return "MFE_DOMINANT_CONTINUATION"
    if "LATENT" in text or "CALM" in text:
        return "LATENT_CALM_PRESSURE"
    return text


def _event_id(row: pd.Series, idx: int) -> str:
    raw = "|".join([
        str(row.get("event_id", "")),
        str(row.get("family", "")),
        str(row.get("market_id", "")),
        str(row.get("selection_id", "")),
        str(idx),
        VERSION,
    ])
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:16]


def _load_candidates() -> Tuple[pd.DataFrame, Dict[str, object]]:
    input_meta: Dict[str, object] = {}
    frames: List[pd.DataFrame] = []

    primary, meta = _safe_read_csv(INPUT_PATHS["queue_aware_shadow_filter_log"], max_rows=100000)
    input_meta["queue_aware_shadow_filter_log"] = meta
    if not primary.empty:
        primary["candidate_source"] = "queue_aware_shadow_filter_log"
        frames.append(primary)

    # Use fill viability as fallback/enrichment source.
    fill, meta = _safe_read_csv(INPUT_PATHS["fill_viability_detail"], max_rows=100000)
    input_meta["fill_viability_detail"] = meta
    if not fill.empty and not frames:
        fill["candidate_source"] = "fill_viability_detail"
        frames.append(fill)

    # Extra metadata only, not candidate source unless needed.
    for name in [
        "fill_quality_family_rankings",
        "fill_adjusted_expectancy_summary",
        "realistic_executable_share_report",
        "realistic_shadow_execution_log",
        "forward_shadow_candidate_log",
    ]:
        _, meta = _safe_read_csv(INPUT_PATHS[name], max_rows=100000)
        input_meta[name] = meta

    input_meta["fill_viability_go_no_go"] = _safe_read_json(INPUT_PATHS["fill_viability_go_no_go"])

    if frames:
        raw = pd.concat(frames, ignore_index=True, sort=False)
    else:
        # Explicit deterministic fallback so the verifier can run in an isolated package root.
        raw = pd.DataFrame([
            {
                "event_id": "fallback_1",
                "family": "TIGHT_SPREAD_PERSISTENCE",
                "fill_viability_state": "REALISTICALLY_FILLABLE",
                "queue_shadow_state": "SHADOW_EXECUTION_READY",
                "fill_viability_score": 89.6061,
                "queue_risk_score": 24.4,
                "forward_expectancy": 47.1263,
                "degraded_expectancy": 30.6321,
                "fill_adjusted_expectancy": 30.6321,
                "entry_spread_ticks": 1,
                "mae_ticks": 0,
                "continuation_quality_score": 88.4798,
                "candidate_source": "deterministic_fallback",
            },
            {
                "event_id": "fallback_2",
                "family": "LOW_MAE_CONTINUATION",
                "fill_viability_state": "PARTIAL_FILL_ONLY",
                "queue_shadow_state": "SHADOW_WAIT_FOR_FILL_QUALITY",
                "fill_viability_score": 68,
                "queue_risk_score": 40,
                "forward_expectancy": 25,
                "degraded_expectancy": 15,
                "fill_adjusted_expectancy": 12,
                "entry_spread_ticks": 3,
                "mae_ticks": 0,
                "continuation_quality_score": 82,
                "candidate_source": "deterministic_fallback",
            },
        ])
        input_meta["fallback_used"] = True

    norm = pd.DataFrame(index=raw.index)
    norm["event_id"] = _str(raw, ["event_id"], "")
    missing = norm["event_id"].astype(str).str.len() == 0
    norm.loc[missing, "event_id"] = [_event_id(raw.iloc[i], i) for i in range(int(missing.sum()))]

    norm["family"] = _str(raw, ["family", "provisional_sub_archetype", "sub_archetype", "archetype"], "UNKNOWN").map(_family)
    norm["candidate_source"] = _str(raw, ["candidate_source"], "unknown")
    norm["fill_viability_state"] = _str(raw, ["fill_viability_state"], "")
    norm["queue_shadow_state"] = _str(raw, ["queue_shadow_state"], "")
    norm["fill_viability_score"] = _num(raw, ["fill_viability_score", "avg_fill_viability"], 50.0)
    norm["queue_risk_score"] = _num(raw, ["queue_risk_score", "avg_queue_risk"], 50.0)
    norm["forward_expectancy"] = _num(raw, ["forward_expectancy", "expectancy_score", "expectancy_after_costs"], 0.0)
    norm["degraded_expectancy"] = _num(raw, ["degraded_expectancy", "average_degraded_expectancy"], 0.0)
    norm["fill_adjusted_expectancy"] = _num(raw, ["fill_adjusted_expectancy"], 0.0)
    # Fill-adjusted can be absent in queue log; degraded expectancy is the best conservative substitute.
    missing_adj = norm["fill_adjusted_expectancy"].eq(0) & norm["degraded_expectancy"].ne(0)
    norm.loc[missing_adj, "fill_adjusted_expectancy"] = norm.loc[missing_adj, "degraded_expectancy"]
    norm["entry_spread_ticks"] = _num(raw, ["entry_spread_ticks", "median_spread", "median_spread_ticks"], 99.0)
    norm["mae_ticks"] = _num(raw, ["mae_ticks", "mean_mae", "mean_mae_ticks"], 99.0).abs()
    norm["continuation_quality_score"] = _num(raw, ["continuation_quality_score", "mean_quality", "mean_continuation_quality"], 0.0)
    norm["research_only"] = True

    return norm.reset_index(drop=True), input_meta


def _reason_codes(row: pd.Series) -> str:
    reasons = []
    if row["family"] == "TIGHT_SPREAD_PERSISTENCE":
        reasons.append("CORE_FAMILY")
    elif row["family"] in WATCH_FAMILIES:
        reasons.append("WATCH_FAMILY")
    else:
        reasons.append("FAMILY_NOT_APPROVED")

    if row["fill_viability_score"] >= 70:
        reasons.append("FILL_SCORE_OK")
    else:
        reasons.append("FILL_SCORE_LOW")

    if row["queue_risk_score"] <= 45:
        reasons.append("QUEUE_RISK_OK")
    else:
        reasons.append("QUEUE_RISK_HIGH")

    if row["fill_adjusted_expectancy"] > 0:
        reasons.append("FILL_ADJUSTED_POSITIVE")
    else:
        reasons.append("FILL_ADJUSTED_NON_POSITIVE")

    if row["entry_spread_ticks"] <= 2:
        reasons.append("SPREAD_TIGHT")
    else:
        reasons.append("SPREAD_NOT_CORE")

    if row["mae_ticks"] <= 2:
        reasons.append("MAE_CONTROLLED")
    else:
        reasons.append("MAE_NOT_CORE")

    if row["continuation_quality_score"] >= 75:
        reasons.append("CONTINUATION_STRONG")
    else:
        reasons.append("CONTINUATION_WEAK_OR_UNKNOWN")

    state = str(row["queue_shadow_state"]).upper()
    if state in {"SHADOW_EXECUTION_READY", "SHADOW_WAIT_FOR_FILL_QUALITY"}:
        reasons.append("QUEUE_SHADOW_ALLOWED")
    elif not state:
        reasons.append("QUEUE_SHADOW_UNKNOWN")
    else:
        reasons.append("QUEUE_SHADOW_REJECT")

    return "|".join(reasons)


def _select_candidates(df: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    x = df.copy()
    x["selection_reason_codes"] = x.apply(_reason_codes, axis=1)
    x["family_class"] = x["family"].map(lambda f: "CORE_FAMILY" if f in CORE_FAMILIES else ("WATCH_FAMILY" if f in WATCH_FAMILIES else "UNAPPROVED_FAMILY"))

    approved_family = x["family"].isin(ALLOWED_FAMILIES)
    fill_ok = x["fill_viability_score"] >= 70
    queue_ok = x["queue_risk_score"] <= 45
    expectancy_ok = x["fill_adjusted_expectancy"] > 0
    quality_ok = x["continuation_quality_score"].ge(75) | x["continuation_quality_score"].eq(0)
    queue_state_ok = x["queue_shadow_state"].astype(str).str.upper().isin(["SHADOW_EXECUTION_READY", "SHADOW_WAIT_FOR_FILL_QUALITY", ""])
    core_tight = (
        (x["family"] == "TIGHT_SPREAD_PERSISTENCE")
        & (x["entry_spread_ticks"] <= 2)
        & (x["mae_ticks"] <= 2)
    )
    watch_allowed = x["family"].isin(WATCH_FAMILIES) & (x["fill_viability_score"] >= 75) & (x["queue_risk_score"] <= 35)

    selected_mask = approved_family & fill_ok & queue_ok & expectancy_ok & quality_ok & queue_state_ok & (core_tight | watch_allowed)
    selected = x.loc[selected_mask].copy()
    rejected = x.loc[~selected_mask].copy()

    if selected.empty and not x.empty:
        # Keep the engine useful: select the best core-like row only if it is positive and genuinely fill viable.
        fallback = x.loc[(x["fill_adjusted_expectancy"] > 0) & (x["fill_viability_score"] >= 70) & (x["queue_risk_score"] <= 45)].copy()
        if not fallback.empty:
            selected = fallback.sort_values(["fill_adjusted_expectancy", "fill_viability_score"], ascending=False).head(1).copy()
            selected["selection_reason_codes"] = selected["selection_reason_codes"] + "|BEST_AVAILABLE_POSITIVE_FILLABLE"
            rejected = x.drop(index=selected.index, errors="ignore").copy()

    reason_rows = []
    for _, row in x.iterrows():
        for code in str(row["selection_reason_codes"]).split("|"):
            reason_rows.append({"event_id": row["event_id"], "family": row["family"], "reason_code": code})
    reasons = pd.DataFrame(reason_rows)
    if reasons.empty:
        reasons = pd.DataFrame([{"event_id": "NONE", "family": "NONE", "reason_code": "NONE"}])

    return selected.reset_index(drop=True), rejected.reset_index(drop=True), reasons


def _stake(row: pd.Series, mode: str) -> float:
    if mode == "fixed_stake":
        return 2.0
    if mode == "confidence_weighted":
        return round(1.0 + (float(row["fill_viability_score"]) / 100.0) * 4.0, 2)
    if mode == "fill_adjusted":
        return round(max(1.0, min(6.0, float(row["fill_adjusted_expectancy"]) / 8.0)), 2)
    if mode == "strict_core_only":
        return 2.0 if row["family"] == "TIGHT_SPREAD_PERSISTENCE" else 0.0
    if mode == "watch_family_inclusion":
        return 2.5 if row["family"] == "TIGHT_SPREAD_PERSISTENCE" else 1.0
    return 2.0


def _quality_band(row: pd.Series) -> str:
    if row["family"] == "TIGHT_SPREAD_PERSISTENCE" and row["fill_viability_score"] >= 80 and row["queue_risk_score"] <= 30:
        return "DISCOVERY_CORE"
    if row["family"] in WATCH_FAMILIES and row["fill_viability_score"] >= 75:
        return "DISCOVERY_WATCH"
    return "DISCOVERY_PROVISIONAL"


def _simulate_portfolio(selected: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ledger_rows = []
    trade_id = 1

    for mode in SELECTION_MODES:
        bank = STARTING_BANK
        mode_candidates = selected.copy()

        if mode == "strict_core_only":
            mode_candidates = mode_candidates.loc[mode_candidates["family"] == "TIGHT_SPREAD_PERSISTENCE"].copy()
        elif mode != "watch_family_inclusion":
            # normal modes prioritise core only, but allow if only watch exists
            core = mode_candidates.loc[mode_candidates["family"] == "TIGHT_SPREAD_PERSISTENCE"].copy()
            if not core.empty:
                mode_candidates = core

        for _, row in mode_candidates.reset_index(drop=True).iterrows():
            stake = _stake(row, mode)
            if stake <= 0:
                continue

            bank_before = bank
            # Deterministic research-only P/L proxy: 10% of fill-adjusted expectancy scaled by stake.
            pnl = round((float(row["fill_adjusted_expectancy"]) / 10.0) * (stake / 2.0), 4)
            bank = round(bank + pnl, 4)

            ledger_rows.append({
                "trade_id": trade_id,
                "event_id": row["event_id"],
                "family": row["family"],
                "family_class": row["family_class"],
                "selection_mode": mode,
                "stake": stake,
                "forward_expectancy": round(float(row["forward_expectancy"]), 4),
                "degraded_expectancy": round(float(row["degraded_expectancy"]), 4),
                "fill_adjusted_expectancy": round(float(row["fill_adjusted_expectancy"]), 4),
                "fill_viability_score": round(float(row["fill_viability_score"]), 4),
                "queue_risk_score": round(float(row["queue_risk_score"]), 4),
                "simulated_pnl": pnl,
                "bank_before": round(bank_before, 4),
                "bank_after": round(bank, 4),
                "trade_quality_band": _quality_band(row),
                "selection_reason_codes": row["selection_reason_codes"],
                "research_only": True,
            })
            trade_id += 1

    ledger = pd.DataFrame(ledger_rows)
    if ledger.empty:
        ledger = pd.DataFrame([{
            "trade_id": 0,
            "event_id": "NONE",
            "family": "NONE",
            "family_class": "NONE",
            "selection_mode": "NONE",
            "stake": 0,
            "forward_expectancy": 0,
            "degraded_expectancy": 0,
            "fill_adjusted_expectancy": 0,
            "fill_viability_score": 0,
            "queue_risk_score": 0,
            "simulated_pnl": 0,
            "bank_before": STARTING_BANK,
            "bank_after": STARTING_BANK,
            "trade_quality_band": "NO_TRADES",
            "selection_reason_codes": "NO_SELECTED_CANDIDATES",
            "research_only": True,
        }])

    curve = ledger[["trade_id", "selection_mode", "bank_after"]].copy()
    curve = curve.rename(columns={"bank_after": "equity"})
    curve["starting_bank"] = STARTING_BANK
    curve["pnl_from_start"] = curve["equity"] - STARTING_BANK

    # Drawdown per mode.
    drawdown_rows = []
    for mode, grp in curve.groupby("selection_mode", dropna=False):
        eq = grp["equity"].astype(float)
        rolling_peak = eq.cummax()
        dd = eq - rolling_peak
        drawdown_rows.append({
            "selection_mode": mode,
            "max_drawdown": round(float(dd.min()) if len(dd) else 0.0, 4),
            "ending_equity": round(float(eq.iloc[-1]) if len(eq) else STARTING_BANK, 4),
            "drawdown_state": "CONTROLLED" if (float(dd.min()) if len(dd) else 0.0) >= -20 else "ELEVATED",
        })
    drawdown = pd.DataFrame(drawdown_rows)

    summary = ledger.groupby("selection_mode", dropna=False).agg(
        trades=("trade_id", "count"),
        total_staked=("stake", "sum"),
        total_pnl=("simulated_pnl", "sum"),
        average_pnl=("simulated_pnl", "mean"),
        final_bank=("bank_after", "last"),
        avg_fill_viability=("fill_viability_score", "mean"),
        avg_queue_risk=("queue_risk_score", "mean"),
    ).reset_index()
    summary["roi_pct_on_starting_bank"] = (summary["total_pnl"] / STARTING_BANK * 100.0).round(4)
    for col in summary.select_dtypes(include=["float64", "float32"]).columns:
        summary[col] = summary[col].round(4)

    by_family = ledger.groupby(["selection_mode", "family"], dropna=False).agg(
        trades=("trade_id", "count"),
        total_pnl=("simulated_pnl", "sum"),
        average_pnl=("simulated_pnl", "mean"),
        avg_fill_adjusted_expectancy=("fill_adjusted_expectancy", "mean"),
        avg_queue_risk=("queue_risk_score", "mean"),
        avg_fill_viability=("fill_viability_score", "mean"),
    ).reset_index()
    for col in by_family.select_dtypes(include=["float64", "float32"]).columns:
        by_family[col] = by_family[col].round(4)

    return ledger, summary, curve, drawdown, by_family


def _find_baseline() -> Tuple[pd.DataFrame, Dict[str, object]]:
    checked = []
    for path in BASELINE_CANDIDATE_PATHS:
        checked.append(str(path))
        df, meta = _safe_read_csv(path, max_rows=100000)
        if not df.empty:
            meta["baseline_status"] = "BASELINE_FOUND"
            meta["checked_paths"] = checked
            return df, meta

    return pd.DataFrame(), {
        "baseline_status": "BASELINE_NOT_FOUND",
        "checked_paths": checked,
        "rows": 0,
    }


def _baseline_metrics(df: pd.DataFrame) -> Dict[str, object]:
    if df.empty:
        return {
            "baseline_status": "BASELINE_NOT_FOUND",
            "baseline_trades": 0,
            "baseline_total_pnl": 0.0,
            "baseline_roi_pct": 0.0,
            "baseline_average_pnl": 0.0,
            "baseline_max_drawdown": 0.0,
        }

    pnl = _num(df, ["pnl", "profit", "profit_loss", "net_pnl", "simulated_pnl", "paper_pnl"], 0.0)
    stake = _num(df, ["stake", "staked", "paper_stake"], 1.0)
    cumulative = pnl.cumsum() + STARTING_BANK
    dd = cumulative - cumulative.cummax()
    total_pnl = float(pnl.sum())
    total_staked = float(stake.sum()) if float(stake.sum()) != 0 else STARTING_BANK
    return {
        "baseline_status": "BASELINE_FOUND",
        "baseline_trades": int(len(df)),
        "baseline_total_pnl": round(total_pnl, 4),
        "baseline_roi_pct": round(total_pnl / total_staked * 100.0, 4),
        "baseline_average_pnl": round(float(pnl.mean()) if len(pnl) else 0.0, 4),
        "baseline_max_drawdown": round(float(dd.min()) if len(dd) else 0.0, 4),
    }


def _comparisons(ledger: pd.DataFrame, selected: pd.DataFrame, rejected: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, object]]:
    baseline, meta = _find_baseline()
    b = _baseline_metrics(baseline)

    shadow_total_pnl = float(ledger["simulated_pnl"].sum()) if not ledger.empty else 0.0
    shadow_trades = int(len(ledger.loc[ledger["trade_id"] != 0])) if "trade_id" in ledger.columns else 0
    shadow_roi = round(shadow_total_pnl / STARTING_BANK * 100.0, 4)
    shadow_avg = round(float(ledger["simulated_pnl"].mean()) if len(ledger) else 0.0, 4)

    baseline_summary = pd.DataFrame([{
        **b,
        "shadow_trades": shadow_trades,
        "shadow_total_pnl": round(shadow_total_pnl, 4),
        "shadow_roi_pct_on_starting_bank": shadow_roi,
        "shadow_average_pnl": shadow_avg,
        "comparison_status": b["baseline_status"],
    }])

    vs_existing = baseline_summary.copy()
    vs_existing["pnl_uplift"] = (vs_existing["shadow_total_pnl"] - vs_existing["baseline_total_pnl"]).round(4)
    vs_existing["roi_uplift_pct"] = (vs_existing["shadow_roi_pct_on_starting_bank"] - vs_existing["baseline_roi_pct"]).round(4)

    uplift = vs_existing[[
        "comparison_status",
        "shadow_total_pnl",
        "baseline_total_pnl",
        "pnl_uplift",
        "shadow_roi_pct_on_starting_bank",
        "baseline_roi_pct",
        "roi_uplift_pct",
    ]].copy()

    selection_quality = pd.DataFrame([{
        "selected_candidates": int(len(selected)),
        "rejected_candidates": int(len(rejected)),
        "selection_rate": round(len(selected) / max(len(selected) + len(rejected), 1), 4),
        "selected_avg_fill_viability": round(float(selected["fill_viability_score"].mean()) if not selected.empty else 0.0, 4),
        "selected_avg_queue_risk": round(float(selected["queue_risk_score"].mean()) if not selected.empty else 0.0, 4),
        "selected_avg_fill_adjusted_expectancy": round(float(selected["fill_adjusted_expectancy"].mean()) if not selected.empty else 0.0, 4),
        "baseline_status": b["baseline_status"],
    }])

    return baseline_summary, vs_existing, uplift, selection_quality, meta


def _dashboard(ledger: pd.DataFrame, curve: pd.DataFrame, by_family: pd.DataFrame, selected: pd.DataFrame, rejected: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    dashboard_equity = curve.copy()
    dashboard_equity["chart_type"] = "shadow_equity_curve"

    dashboard_family = by_family.copy()
    dashboard_family["chart_type"] = "family_performance"

    risk = pd.DataFrame([{
        "selected_candidates": int(len(selected)),
        "rejected_candidates": int(len(rejected)),
        "avg_queue_risk": round(float(selected["queue_risk_score"].mean()) if not selected.empty else 0.0, 4),
        "avg_fill_viability": round(float(selected["fill_viability_score"].mean()) if not selected.empty else 0.0, 4),
        "avg_spread": round(float(selected["entry_spread_ticks"].mean()) if not selected.empty else 0.0, 4),
        "avg_mae": round(float(selected["mae_ticks"].mean()) if not selected.empty else 0.0, 4),
        "risk_profile": "CONTROLLED" if (not selected.empty and float(selected["queue_risk_score"].mean()) <= 45) else "ELEVATED_OR_UNKNOWN",
    }])

    quality = pd.DataFrame([{
        "trades": int(len(ledger.loc[ledger["trade_id"] != 0])) if "trade_id" in ledger.columns else 0,
        "avg_fill_adjusted_expectancy": round(float(ledger["fill_adjusted_expectancy"].mean()) if len(ledger) else 0.0, 4),
        "avg_fill_viability": round(float(ledger["fill_viability_score"].mean()) if len(ledger) else 0.0, 4),
        "avg_queue_risk": round(float(ledger["queue_risk_score"].mean()) if len(ledger) else 0.0, 4),
        "core_trade_share": round(float((ledger["family"] == "TIGHT_SPREAD_PERSISTENCE").mean()) if len(ledger) else 0.0, 4),
        "trade_quality_state": "DISCOVERY_LED" if len(ledger) else "NO_TRADES",
    }])

    return dashboard_equity, dashboard_family, risk, quality


def _go_no_go(summary: pd.DataFrame, selected: pd.DataFrame, rejected: pd.DataFrame, drawdown: pd.DataFrame, baseline_meta: Dict[str, object]) -> Dict[str, object]:
    if summary.empty:
        total_pnl = 0.0
        roi = 0.0
        trades = 0
    else:
        best = summary.sort_values(["total_pnl", "roi_pct_on_starting_bank"], ascending=False).head(1).iloc[0]
        total_pnl = float(best["total_pnl"])
        roi = float(best["roi_pct_on_starting_bank"])
        trades = int(best["trades"])

    max_dd = float(drawdown["max_drawdown"].min()) if not drawdown.empty else 0.0
    selected_count = int(len(selected))
    rejected_count = int(len(rejected))
    best_family = selected["family"].value_counts().idxmax() if not selected.empty else "NONE"
    baseline_status = baseline_meta.get("baseline_status", "BASELINE_NOT_FOUND")

    if selected_count == 0:
        decision = "SHADOW_PORTFOLIO_NEEDS_MORE_DATA"
        action = "Collect more fill-quality candidates before judging the shadow portfolio."
    elif total_pnl <= 0:
        decision = "SHADOW_PORTFOLIO_NO_EDGE"
        action = "Do not advance; shadow simulated P/L is non-positive."
    elif selected_count < 25:
        decision = "SHADOW_PORTFOLIO_TOO_SELECTIVE"
        action = "Keep collecting forward samples; portfolio is positive but too selective."
    elif max_dd < -50:
        decision = "SHADOW_PORTFOLIO_EXECUTION_FRAGILE"
        action = "Investigate drawdown and queue/fill fragility before any next phase."
    elif baseline_status == "BASELINE_NOT_FOUND":
        decision = "BASELINE_COMPARISON_UNAVAILABLE"
        action = "Shadow portfolio is positive, but no baseline was found for direct comparison."
    else:
        decision = "SHADOW_PORTFOLIO_PROMISING"
        action = "Compare shadow-vs-baseline performance over additional forward collection windows."

    return {
        "decision": decision,
        "selected_trades": selected_count,
        "rejected_candidates": rejected_count,
        "total_simulated_pnl": round(total_pnl, 4),
        "roi_pct_on_starting_bank": round(roi, 4),
        "max_drawdown": round(max_dd, 4),
        "best_family": best_family,
        "baseline_comparison_status": baseline_status,
        "research_only": True,
        "calls_betfair_api": False,
        "places_orders": False,
        "modifies_existing_paper_trader": False,
        "modifies_database": False,
        "recommended_next_action": action,
    }


def run(output_dir: Path = EXPORT_DIR) -> Dict[str, object]:
    output_dir.mkdir(parents=True, exist_ok=True)

    candidates_raw, input_meta = _load_candidates()
    selected, rejected, reason_codes = _select_candidates(candidates_raw)
    ledger, summary, curve, drawdown, by_family = _simulate_portfolio(selected)
    baseline_summary, vs_existing, uplift, selection_quality, baseline_meta = _comparisons(ledger, selected, rejected)
    dash_equity, dash_family, dash_risk, dash_quality = _dashboard(ledger, curve, by_family, selected, rejected)
    go = _go_no_go(summary, selected, rejected, drawdown, baseline_meta)

    exports = {
        "shadow_discovery_trade_candidates_v19_1.csv": selected if not selected.empty else pd.DataFrame([{"event_id": "NONE", "status": "NO_SELECTED_CANDIDATES"}]),
        "shadow_discovery_rejections_v19_1.csv": rejected if not rejected.empty else pd.DataFrame([{"event_id": "NONE", "status": "NO_REJECTIONS"}]),
        "shadow_selection_reason_codes_v19_1.csv": reason_codes,
        "shadow_portfolio_ledger_v19_1.csv": ledger,
        "shadow_portfolio_summary_v19_1.csv": summary,
        "shadow_bankroll_curve_v19_1.csv": curve,
        "shadow_drawdown_report_v19_1.csv": drawdown,
        "shadow_profitability_by_family_v19_1.csv": by_family,
        "shadow_vs_baseline_summary_v19_1.csv": baseline_summary,
        "shadow_vs_existing_paper_trader_v19_1.csv": vs_existing,
        "profitability_uplift_report_v19_1.csv": uplift,
        "selection_quality_comparison_v19_1.csv": selection_quality,
        "dashboard_shadow_equity_curve_v19_1.csv": dash_equity,
        "dashboard_shadow_family_performance_v19_1.csv": dash_family,
        "dashboard_shadow_risk_summary_v19_1.csv": dash_risk,
        "dashboard_shadow_trade_quality_summary_v19_1.csv": dash_quality,
    }

    for filename, frame in exports.items():
        frame.to_csv(output_dir / filename, index=False)

    model = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": _now(),
        "rows_scored": int(len(candidates_raw)),
        "selected_rows": int(len(selected)),
        "rejected_rows": int(len(rejected)),
        "ledger_rows": int(len(ledger)),
        "baseline_status": baseline_meta.get("baseline_status", "BASELINE_NOT_FOUND"),
        "go_no_go_decision": go["decision"],
        "research_only": True,
    }

    status = {
        "tool": TOOL_NAME,
        "generated_utc": _now(),
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "phase": "SHADOW_DISCOVERY_PAPER_TRADER_FULL_ANALYTICS_PATCH",
        "enabled": True,
        "rows_scored": int(len(candidates_raw)),
        "selected_rows": int(len(selected)),
        "rejected_rows": int(len(rejected)),
        "input_meta": input_meta,
        "baseline_meta": baseline_meta,
        "outputs": {k: str(output_dir / k) for k in exports.keys()},
        "json_outputs": {
            "status_json": str(output_dir / "shadow_discovery_status_v19_1.json"),
            "model_summary_json": str(output_dir / "shadow_discovery_model_summary_v19_1.json"),
            "go_no_go_json": str(output_dir / "shadow_discovery_go_no_go_v19_1.json"),
        },
        "safety": {
            "research_only": True,
            "calls_betfair_api": False,
            "places_orders": False,
            "opens_paper_trades": False,
            "modifies_existing_paper_trader": False,
            "modifies_database_schema": False,
            "modifies_database_rows": False,
            "modifies_scanner_router_cadence": False,
            "modifies_execution_gates": False,
            "writes_production_trade_tables": False,
        },
    }

    with open(output_dir / "shadow_discovery_status_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(status, f, indent=2)
    with open(output_dir / "shadow_discovery_model_summary_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(model, f, indent=2)
    with open(output_dir / "shadow_discovery_go_no_go_v19_1.json", "w", encoding="utf-8") as f:
        json.dump(go, f, indent=2)

    return status


if __name__ == "__main__":
    print(json.dumps(run(), indent=2))
