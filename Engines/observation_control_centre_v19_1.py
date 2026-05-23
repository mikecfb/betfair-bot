from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


TOOL_NAME = "Observation Control Centre & Longitudinal Data Quality Monitor v19.1"
VERSION = "v19_1"
OUTPUT_DIR = Path("Exports") / "ObservationControlCentre_v19_1"

# Research-only safety contract. This engine is a read-only observer over existing exports.
SAFETY = {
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
}

WATCH_FILES = {
    "live_shadow_trade_ledger": [
        Path("Exports") / "LiveShadowPaperTrader_v19_1" / "live_shadow_trade_ledger_v19_1.csv",
        Path("LiveShadowPaperTrader_v19_1") / "live_shadow_trade_ledger_v19_1.csv",
    ],
    "live_shadow_daily_report": [
        Path("Exports") / "LiveShadowPaperTrader_v19_1" / "daily_operational_report_v19_1.csv",
        Path("LiveShadowPaperTrader_v19_1") / "daily_operational_report_v19_1.csv",
    ],
    "live_shadow_status": [
        Path("Exports") / "LiveShadowPaperTrader_v19_1" / "live_shadow_status_v19_1.json",
        Path("LiveShadowPaperTrader_v19_1") / "live_shadow_status_v19_1.json",
    ],
    "selectivity_profile_comparison": [
        Path("Exports") / "SelectivityGovernanceRefinement_v19_1" / "selectivity_profile_comparison_v19_1.csv",
        Path("SelectivityGovernanceRefinement_v19_1") / "selectivity_profile_comparison_v19_1.csv",
    ],
    "selectivity_filtered_ledger": [
        Path("Exports") / "SelectivityGovernanceRefinement_v19_1" / "selectivity_filtered_trade_ledger_v19_1.csv",
        Path("SelectivityGovernanceRefinement_v19_1") / "selectivity_filtered_trade_ledger_v19_1.csv",
    ],
    "selectivity_longitudinal": [
        Path("Exports") / "SelectivityGovernanceRefinement_v19_1" / "longitudinal_selectivity_progression_v19_1.csv",
        Path("SelectivityGovernanceRefinement_v19_1") / "longitudinal_selectivity_progression_v19_1.csv",
    ],
    "aus_region_profile_comparison": [
        Path("Exports") / "AUSRegionComparativeIntelligence_v19_1" / "region_selectivity_profile_comparison_v19_1.csv",
        Path("AUSRegionComparativeIntelligence_v19_1") / "region_selectivity_profile_comparison_v19_1.csv",
    ],
    "aus_region_verdicts": [
        Path("Exports") / "AUSRegionComparativeIntelligence_v19_1" / "region_operational_verdicts_v19_1.json",
        Path("AUSRegionComparativeIntelligence_v19_1") / "region_operational_verdicts_v19_1.json",
    ],
    "aus_region_candidate_summary": [
        Path("Exports") / "AUSRegionComparativeIntelligence_v19_1" / "region_candidate_summary_v19_1.csv",
        Path("AUSRegionComparativeIntelligence_v19_1") / "region_candidate_summary_v19_1.csv",
    ],
    "candidate_survivability_states": [
        Path("Exports") / "CandidateSurvivability_v19_1" / "candidate_survivability_states_v19_1.csv",
        Path("CandidateSurvivability_v19_1") / "candidate_survivability_states_v19_1.csv",
    ],
    "scanner_hotlist_candidates": [
        Path("Exports") / "hotlist_candidates_v16_3.csv",
    ],
    "scanner_candidate_memory": [
        Path("Exports") / "candidate_memory_v16_3.csv",
    ],
}


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime]) -> str:
    return dt.isoformat() if dt else ""


def resolve_path(root: Path, candidates: Iterable[Path]) -> Optional[Path]:
    for rel in candidates:
        p = root / rel
        if p.exists():
            return p
    return None


def safe_read_csv(path: Optional[Path]) -> Tuple[pd.DataFrame, Optional[str]]:
    if path is None:
        return pd.DataFrame(), "missing"
    try:
        if path.stat().st_size == 0:
            return pd.DataFrame(), "empty_file"
        return pd.read_csv(path), None
    except Exception as exc:  # defensive for schema drift/corruption
        return pd.DataFrame(), f"{type(exc).__name__}: {exc}"


def safe_read_json(path: Optional[Path]) -> Tuple[Dict[str, Any], Optional[str]]:
    if path is None:
        return {}, "missing"
    try:
        if path.stat().st_size == 0:
            return {}, "empty_file"
        return json.loads(path.read_text(encoding="utf-8")), None
    except Exception as exc:
        return {}, f"{type(exc).__name__}: {exc}"


def file_age_status(age_minutes: Optional[float], exists: bool, error: Optional[str]) -> Tuple[str, str]:
    if not exists:
        return "MISSING", "File is missing. The related research layer may not have run yet."
    if error == "empty_file":
        return "EMPTY", "File exists but is empty. Investigate export generation."
    if error:
        return "BROKEN", f"File could not be read: {error}"
    if age_minutes is None:
        return "UNKNOWN", "File age could not be calculated."
    if age_minutes <= 90:
        return "FRESH", "Recently updated."
    if age_minutes <= 360:
        return "WATCH", "Updated today but not very recent."
    if age_minutes <= 1440:
        return "STALE", "Not updated for several hours."
    return "VERY_STALE", "Not updated for over a day. Check whether the related runner is active."


def freshness(root: Path) -> pd.DataFrame:
    now = utc_now()
    rows: List[Dict[str, Any]] = []
    for label, candidates in WATCH_FILES.items():
        p = resolve_path(root, candidates)
        exists = p is not None and p.exists()
        last_modified = None
        age_minutes = None
        size_bytes = 0
        err = None
        if exists and p:
            try:
                stat = p.stat()
                size_bytes = stat.st_size
                last_modified = datetime.fromtimestamp(stat.st_mtime, timezone.utc)
                age_minutes = (now - last_modified).total_seconds() / 60
                if size_bytes == 0:
                    err = "empty_file"
            except Exception as exc:
                err = f"{type(exc).__name__}: {exc}"
        status, warning = file_age_status(age_minutes, exists, err)
        rows.append({
            "component": label,
            "path": str(p.relative_to(root)) if p else str(candidates[0]),
            "exists": bool(exists),
            "size_bytes": int(size_bytes),
            "last_modified_utc": iso(last_modified),
            "age_minutes": round(age_minutes, 2) if age_minutes is not None else None,
            "freshness_status": status,
            "plain_english_warning": warning,
        })
    return pd.DataFrame(rows)


def normalise_region(value: Any) -> str:
    s = str(value or "").strip().upper()
    if s in {"GB", "IE", "UK", "IRE", "UK_IE", "UK/IE", "GB_IE", "GB/IE"}:
        return "UK_IE"
    if s in {"AU", "AUS", "AUSTRALIA"}:
        return "AUS"
    if "AUS" in s or s == "AU":
        return "AUS"
    if "UK" in s or "GB" in s or "IRE" in s or "IE" == s:
        return "UK_IE"
    return s or "UNKNOWN"


def numeric(series: pd.Series, default: float = 0.0) -> pd.Series:
    return pd.to_numeric(series, errors="coerce").fillna(default)


def ensure_columns(df: pd.DataFrame, defaults: Dict[str, Any]) -> pd.DataFrame:
    out = df.copy()
    for col, value in defaults.items():
        if col not in out.columns:
            out[col] = value
    return out


def classify_confidence(days: int, trades: int, closed: int, settled: int) -> str:
    evidence = max(closed, settled)
    if days < 1 or evidence < 25:
        return "TOO_EARLY"
    if days < 3 or evidence < 100:
        return "WATCH"
    if days < 7 or evidence < 500:
        return "EMERGING"
    if days < 21 or evidence < 1000:
        return "USEFUL"
    return "STRONG"


def load_inputs(root: Path) -> Dict[str, Any]:
    resolved = {name: resolve_path(root, paths) for name, paths in WATCH_FILES.items()}
    csvs = {}
    csv_errors = {}
    for key in [
        "live_shadow_trade_ledger",
        "live_shadow_daily_report",
        "selectivity_profile_comparison",
        "selectivity_filtered_ledger",
        "selectivity_longitudinal",
        "aus_region_profile_comparison",
        "aus_region_candidate_summary",
        "candidate_survivability_states",
    ]:
        df, err = safe_read_csv(resolved.get(key))
        csvs[key] = df
        csv_errors[key] = err
    jsons = {}
    json_errors = {}
    for key in ["live_shadow_status", "aus_region_verdicts"]:
        data, err = safe_read_json(resolved.get(key))
        jsons[key] = data
        json_errors[key] = err
    return {"paths": resolved, "csvs": csvs, "csv_errors": csv_errors, "jsons": jsons, "json_errors": json_errors}


def daily_performance(inputs: Dict[str, Any]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []

    live = inputs["csvs"]["live_shadow_daily_report"]
    if not live.empty:
        live = ensure_columns(live, {
            "date": "",
            "realistic_pnl": 0,
            "equity": 0,
            "worst_drawdown": 0,
            "strike_rate_percent": 0,
            "shadow_trades_taken": 0,
            "candidates_identified": 0,
            "profitable_trades": 0,
            "operational_verdict": "",
        })
        for _, r in live.iterrows():
            rows.append({
                "layer": "LIVE_SHADOW_BASELINE",
                "region": "COMBINED",
                "profile": "BASELINE",
                "date": r.get("date", ""),
                "realistic_pnl": float(pd.to_numeric(r.get("realistic_pnl", 0), errors="coerce") or 0),
                "equity": float(pd.to_numeric(r.get("equity", 0), errors="coerce") or 0),
                "worst_drawdown": float(pd.to_numeric(r.get("worst_drawdown", 0), errors="coerce") or 0),
                "strike_rate_percent": float(pd.to_numeric(r.get("strike_rate_percent", 0), errors="coerce") or 0),
                "trades_taken": int(pd.to_numeric(r.get("shadow_trades_taken", 0), errors="coerce") or 0),
                "candidates_identified": int(pd.to_numeric(r.get("candidates_identified", 0), errors="coerce") or 0),
                "profitable_trades": int(pd.to_numeric(r.get("profitable_trades", 0), errors="coerce") or 0),
                "operational_verdict": str(r.get("operational_verdict", "")),
            })

    profiles = inputs["csvs"]["selectivity_profile_comparison"]
    if not profiles.empty:
        profiles = ensure_columns(profiles, {
            "profile": "",
            "realistic_pnl": 0,
            "equity": 0,
            "worst_drawdown": 0,
            "strike_rate_percent": 0,
            "trades_allowed": 0,
            "profitable_trades": 0,
            "operational_verdict": "",
        })
        run_date = utc_now().date().isoformat()
        for _, r in profiles.iterrows():
            rows.append({
                "layer": "SELECTIVITY_GOVERNANCE",
                "region": "COMBINED",
                "profile": str(r.get("profile", "")),
                "date": run_date,
                "realistic_pnl": float(pd.to_numeric(r.get("realistic_pnl", 0), errors="coerce") or 0),
                "equity": float(pd.to_numeric(r.get("equity", 0), errors="coerce") or 0),
                "worst_drawdown": float(pd.to_numeric(r.get("worst_drawdown", 0), errors="coerce") or 0),
                "strike_rate_percent": float(pd.to_numeric(r.get("strike_rate_percent", 0), errors="coerce") or 0),
                "trades_taken": int(pd.to_numeric(r.get("trades_allowed", 0), errors="coerce") or 0),
                "candidates_identified": None,
                "profitable_trades": int(pd.to_numeric(r.get("profitable_trades", 0), errors="coerce") or 0),
                "operational_verdict": str(r.get("operational_verdict", "")),
            })

    aus_profiles = inputs["csvs"]["aus_region_profile_comparison"]
    if not aus_profiles.empty:
        aus_profiles = ensure_columns(aus_profiles, {
            "region": "UNKNOWN",
            "profile": "",
            "realistic_pnl": 0,
            "equity": 0,
            "worst_drawdown": 0,
            "strike_rate_percent": 0,
            "trades_allowed": 0,
            "profitable_trades": 0,
            "operational_verdict": "",
        })
        run_date = utc_now().date().isoformat()
        for _, r in aus_profiles.iterrows():
            rows.append({
                "layer": "REGION_COMPARATIVE",
                "region": normalise_region(r.get("region", "UNKNOWN")),
                "profile": str(r.get("profile", "")),
                "date": run_date,
                "realistic_pnl": float(pd.to_numeric(r.get("realistic_pnl", 0), errors="coerce") or 0),
                "equity": float(pd.to_numeric(r.get("equity", 0), errors="coerce") or 0),
                "worst_drawdown": float(pd.to_numeric(r.get("worst_drawdown", 0), errors="coerce") or 0),
                "strike_rate_percent": float(pd.to_numeric(r.get("strike_rate_percent", 0), errors="coerce") or 0),
                "trades_taken": int(pd.to_numeric(r.get("trades_allowed", 0), errors="coerce") or 0),
                "candidates_identified": None,
                "profitable_trades": int(pd.to_numeric(r.get("profitable_trades", 0), errors="coerce") or 0),
                "operational_verdict": str(r.get("operational_verdict", "")),
            })

    return pd.DataFrame(rows)


def sample_confidence(inputs: Dict[str, Any]) -> pd.DataFrame:
    ledger = inputs["csvs"]["live_shadow_trade_ledger"]
    rows: List[Dict[str, Any]] = []

    if not ledger.empty:
        ledger = ensure_columns(ledger, {
            "market_region": "UNKNOWN",
            "shadow_state": "",
            "settlement_state": "",
            "realistic_pnl": 0,
            "opened_time_utc": "",
            "actual_winner_known": False,
        })
        ledger["region_norm"] = ledger["market_region"].map(normalise_region)
        ledger["is_closed"] = ledger["settlement_state"].astype(str).str.upper().isin(["CLOSED", "SETTLED", "FINAL", "RESOLVED"]) | ledger["shadow_state"].astype(str).str.upper().isin(["CLOSED", "SETTLED"])
        ledger["is_settled"] = ledger["settlement_state"].astype(str).str.upper().isin(["CLOSED", "SETTLED", "FINAL", "RESOLVED"])
        ledger["date"] = pd.to_datetime(ledger["opened_time_utc"], errors="coerce", utc=True).dt.date.astype(str)
        for region, g in ledger.groupby("region_norm", dropna=False):
            trades = len(g)
            closed = int(g["is_closed"].sum())
            settled = int(g["is_settled"].sum())
            days = int(g["date"].replace("NaT", pd.NA).dropna().nunique())
            winner_known = int(g["actual_winner_known"].astype(str).str.upper().isin(["TRUE", "1", "YES"]).sum())
            rows.append({
                "scope": f"REGION_{region}",
                "region": region,
                "profile": "",
                "trades": trades,
                "closed_trades": closed,
                "settled_trades": settled,
                "days_observed": days,
                "winner_feed_known_rows": winner_known,
                "confidence_label": classify_confidence(days, trades, closed, settled),
            })

        trades = len(ledger)
        closed = int(ledger["is_closed"].sum())
        settled = int(ledger["is_settled"].sum())
        days = int(ledger["date"].replace("NaT", pd.NA).dropna().nunique())
        rows.append({
            "scope": "LIVE_SHADOW_COMBINED",
            "region": "COMBINED",
            "profile": "BASELINE",
            "trades": trades,
            "closed_trades": closed,
            "settled_trades": settled,
            "days_observed": days,
            "winner_feed_known_rows": int(ledger["actual_winner_known"].astype(str).str.upper().isin(["TRUE", "1", "YES"]).sum()),
            "confidence_label": classify_confidence(days, trades, closed, settled),
        })

    profiles = inputs["csvs"]["selectivity_profile_comparison"]
    if not profiles.empty:
        profiles = ensure_columns(profiles, {"profile": "", "trades_allowed": 0, "closed_trades": 0})
        for _, r in profiles.iterrows():
            trades = int(pd.to_numeric(r.get("trades_allowed", 0), errors="coerce") or 0)
            closed = int(pd.to_numeric(r.get("closed_trades", 0), errors="coerce") or 0)
            rows.append({
                "scope": "SELECTIVITY_PROFILE",
                "region": "COMBINED",
                "profile": str(r.get("profile", "")),
                "trades": trades,
                "closed_trades": closed,
                "settled_trades": closed,
                "days_observed": 1,
                "winner_feed_known_rows": 0,
                "confidence_label": classify_confidence(1, trades, closed, closed),
            })

    return pd.DataFrame(rows)


def data_quality(inputs: Dict[str, Any]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    freshness_df = inputs.get("freshness_df", pd.DataFrame())

    for _, r in freshness_df.iterrows():
        if str(r.get("freshness_status")) in {"MISSING", "EMPTY", "BROKEN", "VERY_STALE"}:
            rows.append({
                "severity": "HIGH" if str(r.get("freshness_status")) in {"MISSING", "BROKEN"} else "MEDIUM",
                "category": "freshness",
                "component": r.get("component"),
                "issue": r.get("freshness_status"),
                "detail": r.get("plain_english_warning"),
            })

    ledger = inputs["csvs"]["live_shadow_trade_ledger"]
    if not ledger.empty:
        required = ["trade_id", "opened_time_utc", "market_region", "behavioural_family", "realistic_pnl", "stake", "filled_fraction"]
        for col in required:
            if col not in ledger.columns:
                rows.append({"severity": "HIGH", "category": "schema", "component": "live_shadow_trade_ledger", "issue": "missing_column", "detail": col})

        if "trade_id" in ledger.columns:
            duplicate_count = int(ledger["trade_id"].duplicated().sum())
            if duplicate_count:
                rows.append({"severity": "MEDIUM", "category": "duplicates", "component": "live_shadow_trade_ledger", "issue": "duplicate_trade_ids", "detail": duplicate_count})

        for col in ["opened_time_utc", "market_region", "behavioural_family", "realistic_pnl"]:
            if col in ledger.columns:
                missing = int(ledger[col].isna().sum() + (ledger[col].astype(str).str.strip() == "").sum())
                if missing:
                    rows.append({"severity": "MEDIUM", "category": "missing_values", "component": "live_shadow_trade_ledger", "issue": f"missing_{col}", "detail": missing})

        if "market_region" in ledger.columns:
            regions = set(ledger["market_region"].map(normalise_region).unique())
            if "AUS" in regions and "UK_IE" in regions:
                rows.append({"severity": "INFO", "category": "region", "component": "live_shadow_trade_ledger", "issue": "regions_present", "detail": "AUS and UK_IE both present. Region separation must remain active."})
            if "UNKNOWN" in regions:
                rows.append({"severity": "MEDIUM", "category": "region", "component": "live_shadow_trade_ledger", "issue": "unknown_region_labels", "detail": "Some trades do not have a usable region label."})

        if "stake" in ledger.columns:
            bad_stake = int((numeric(ledger["stake"]) < 0).sum())
            if bad_stake:
                rows.append({"severity": "HIGH", "category": "impossible_values", "component": "live_shadow_trade_ledger", "issue": "negative_stake", "detail": bad_stake})

        if "filled_fraction" in ledger.columns:
            ff = numeric(ledger["filled_fraction"], default=0)
            bad_fill = int(((ff < 0) | (ff > 1)).sum())
            if bad_fill:
                rows.append({"severity": "HIGH", "category": "impossible_values", "component": "live_shadow_trade_ledger", "issue": "filled_fraction_outside_0_1", "detail": bad_fill})

        if {"shadow_state", "opened_time_utc"}.issubset(ledger.columns):
            opened = pd.to_datetime(ledger["opened_time_utc"], errors="coerce", utc=True)
            age_hours = (utc_now() - opened).dt.total_seconds() / 3600
            open_old = int((ledger["shadow_state"].astype(str).str.upper().str.contains("OPEN", na=False) & (age_hours > 12)).sum())
            if open_old:
                rows.append({"severity": "MEDIUM", "category": "settlement", "component": "live_shadow_trade_ledger", "issue": "open_trades_older_than_12h", "detail": open_old})

    daily = inputs["csvs"]["live_shadow_daily_report"]
    if not daily.empty and "shadow_trades_taken" in daily.columns and len(daily) >= 2:
        counts = numeric(daily["shadow_trades_taken"])
        if len(counts) >= 2 and counts.iloc[-2] > 0:
            jump = (counts.iloc[-1] - counts.iloc[-2]) / max(counts.iloc[-2], 1)
            if jump > 2:
                rows.append({"severity": "MEDIUM", "category": "spike", "component": "daily_operational_report", "issue": "sudden_trade_count_spike", "detail": round(float(jump), 2)})

    if not rows:
        rows.append({"severity": "INFO", "category": "data_quality", "component": "all", "issue": "no_major_warnings_detected", "detail": "No major structural warnings detected in available exports."})

    return pd.DataFrame(rows)


def region_integrity(inputs: Dict[str, Any]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []

    ledger = inputs["csvs"]["live_shadow_trade_ledger"]
    candidate_states = inputs["csvs"]["candidate_survivability_states"]
    aus_verdicts = inputs["jsons"].get("aus_region_verdicts", {})

    for label, df in [("live_shadow_trade_ledger", ledger), ("candidate_survivability_states", candidate_states)]:
        if df.empty:
            rows.append({"component": label, "check": "available", "status": "MISSING_OR_EMPTY", "detail": "No region integrity check possible."})
            continue
        region_col = "market_region" if "market_region" in df.columns else None
        if not region_col:
            rows.append({"component": label, "check": "region_column", "status": "WARNING", "detail": "No market_region column found."})
            continue
        regions = sorted(set(df[region_col].map(normalise_region).astype(str).unique()))
        rows.append({"component": label, "check": "regions_seen", "status": "PASS", "detail": ",".join(regions)})
        if "AUS" in regions:
            rows.append({"component": label, "check": "aus_separation", "status": "PASS", "detail": "AUS rows are identifiable."})
        else:
            rows.append({"component": label, "check": "aus_separation", "status": "WATCH", "detail": "No AUS rows currently visible."})
        if "UK_IE" in regions:
            rows.append({"component": label, "check": "uk_ie_separation", "status": "PASS", "detail": "UK/IE rows are identifiable."})
        if "UNKNOWN" in regions:
            rows.append({"component": label, "check": "unknown_region", "status": "WARNING", "detail": "Unknown region rows exist."})

    combined_status = ""
    if isinstance(aus_verdicts, dict):
        combined_status = str(aus_verdicts.get("combined_status") or aus_verdicts.get("region_verdicts", {}).get("combined_status", ""))
    if "LIVE" in combined_status.upper() and "NO_PROMOTION" not in combined_status.upper():
        rows.append({"component": "aus_region_verdicts", "check": "research_only", "status": "WARNING", "detail": f"Review combined status: {combined_status}"})
    else:
        rows.append({"component": "aus_region_verdicts", "check": "research_only", "status": "PASS", "detail": combined_status or "AUS verdict file absent or no promotion detected."})

    return pd.DataFrame(rows)


def governance_stability(inputs: Dict[str, Any]) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    profiles = inputs["csvs"]["selectivity_profile_comparison"]
    if not profiles.empty:
        profiles = ensure_columns(profiles, {"profile": "", "realistic_pnl": 0, "worst_drawdown": 0, "trades_allowed": 0, "operational_verdict": ""})
        profiles["_pnl"] = numeric(profiles["realistic_pnl"])
        best = profiles.sort_values("_pnl", ascending=False).iloc[0]
        for _, r in profiles.iterrows():
            rows.append({
                "scope": "current_selectivity",
                "date": utc_now().date().isoformat(),
                "profile": str(r.get("profile", "")),
                "realistic_pnl": float(pd.to_numeric(r.get("realistic_pnl", 0), errors="coerce") or 0),
                "worst_drawdown": float(pd.to_numeric(r.get("worst_drawdown", 0), errors="coerce") or 0),
                "trades_allowed": int(pd.to_numeric(r.get("trades_allowed", 0), errors="coerce") or 0),
                "is_best_profile": str(r.get("profile", "")) == str(best.get("profile", "")),
                "stability_note": "BALANCED currently best" if str(best.get("profile", "")).upper() == "BALANCED" else f"Best profile currently {best.get('profile','')}",
                "operational_verdict": str(r.get("operational_verdict", "")),
            })
    else:
        rows.append({
            "scope": "current_selectivity",
            "date": utc_now().date().isoformat(),
            "profile": "",
            "realistic_pnl": 0,
            "worst_drawdown": 0,
            "trades_allowed": 0,
            "is_best_profile": False,
            "stability_note": "No selectivity profile export available.",
            "operational_verdict": "MISSING",
        })

    region_profiles = inputs["csvs"]["aus_region_profile_comparison"]
    if not region_profiles.empty:
        region_profiles = ensure_columns(region_profiles, {"region": "UNKNOWN", "profile": "", "realistic_pnl": 0})
        region_profiles["_pnl"] = numeric(region_profiles["realistic_pnl"])
        for region, g in region_profiles.groupby(region_profiles["region"].map(normalise_region)):
            best = g.sort_values("_pnl", ascending=False).iloc[0]
            rows.append({
                "scope": f"region_{region}",
                "date": utc_now().date().isoformat(),
                "profile": str(best.get("profile", "")),
                "realistic_pnl": float(best.get("_pnl", 0)),
                "worst_drawdown": float(pd.to_numeric(best.get("worst_drawdown", 0), errors="coerce") or 0),
                "trades_allowed": int(pd.to_numeric(best.get("trades_allowed", 0), errors="coerce") or 0),
                "is_best_profile": True,
                "stability_note": f"Best observed profile for {region}: {best.get('profile','')}",
                "operational_verdict": str(best.get("operational_verdict", "")),
            })

    return pd.DataFrame(rows)


def make_longitudinal(root: Path, daily: pd.DataFrame, confidence: pd.DataFrame, freshness_df: pd.DataFrame) -> pd.DataFrame:
    output_path = root / OUTPUT_DIR / "longitudinal_observation_progression_v19_1.csv"
    today = utc_now().date().isoformat()
    issues = int((freshness_df["freshness_status"].astype(str).isin(["MISSING", "EMPTY", "BROKEN", "VERY_STALE"])).sum()) if not freshness_df.empty else 0
    best_conf = ""
    if not confidence.empty and "confidence_label" in confidence.columns:
        # Sort roughly by strength
        order = {"TOO_EARLY": 0, "WATCH": 1, "EMERGING": 2, "USEFUL": 3, "STRONG": 4}
        best_conf = max(confidence["confidence_label"].astype(str), key=lambda x: order.get(x, -1))
    pnl = float(daily["realistic_pnl"].sum()) if not daily.empty and "realistic_pnl" in daily.columns else 0.0
    row = pd.DataFrame([{
        "date": today,
        "generated_utc": iso(utc_now()),
        "observed_layers": int(daily["layer"].nunique()) if not daily.empty and "layer" in daily.columns else 0,
        "freshness_warnings": issues,
        "total_observed_pnl": round(pnl, 2),
        "best_sample_confidence": best_conf,
        "recommended_posture": "OBSERVE" if issues == 0 else "INVESTIGATE_DATA_QUALITY",
    }])
    if output_path.exists():
        existing, _ = safe_read_csv(output_path)
        if not existing.empty and "date" in existing.columns:
            existing = existing[existing["date"].astype(str) != today]
            return pd.concat([existing, row], ignore_index=True)
    return row


def plain_english(summary: Dict[str, Any], freshness_df: pd.DataFrame, confidence: pd.DataFrame, warnings: pd.DataFrame, gov: pd.DataFrame) -> str:
    generated = summary["generated_utc"]
    stale_count = int(summary["freshness"]["problem_files"])
    high_warnings = int((warnings["severity"].astype(str) == "HIGH").sum()) if not warnings.empty and "severity" in warnings.columns else 0
    best_profile = summary["governance"].get("current_best_profile", "UNKNOWN")
    confidence_top = summary["sample_confidence"].get("best_label", "UNKNOWN")
    posture = summary["recommended_posture"]

    lines = [
        "# Observation Control Centre v19.1",
        "",
        f"Generated UTC: `{generated}`",
        "",
        "## Plain-English Verdict",
        "",
        f"- Current posture: **{posture}**",
        f"- Freshness problems: **{stale_count}**",
        f"- High-severity data warnings: **{high_warnings}**",
        f"- Strongest current governance profile: **{best_profile}**",
        f"- Best available sample confidence: **{confidence_top}**",
        "",
    ]

    if posture == "OBSERVE":
        lines.append("The research stack appears suitable for continued observation. Do not change strategy logic just because one dashboard twitches.")
    elif posture == "INVESTIGATE_DATA_QUALITY":
        lines.append("Data quality or freshness warnings need review before drawing conclusions. The spreadsheet gremlins are knocking.")
    else:
        lines.append("The system should be checked before relying on the latest conclusions.")

    lines.extend([
        "",
        "## What To Check Daily",
        "",
        "1. Confirm freshness is not stale.",
        "2. Confirm live-shadow and selectivity outputs are updating.",
        "3. Confirm AUS remains research-only until sample size improves.",
        "4. Watch whether BALANCED remains the healthiest governance profile.",
        "5. Avoid changing strategy based on one noisy day.",
        "",
        "## Top Warnings",
        "",
    ])

    if warnings.empty:
        lines.append("- No warnings generated.")
    else:
        for _, r in warnings.head(10).iterrows():
            lines.append(f"- **{r.get('severity','')}** `{r.get('component','')}`: {r.get('issue','')} - {r.get('detail','')}")

    return "\n".join(lines) + "\n"


def run(project_root: Path) -> Dict[str, Any]:
    project_root = project_root.resolve()
    out_dir = project_root / OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)

    fresh = freshness(project_root)
    inputs = load_inputs(project_root)
    inputs["freshness_df"] = fresh

    daily = daily_performance(inputs)
    confidence = sample_confidence(inputs)
    warnings = data_quality(inputs)
    region = region_integrity(inputs)
    gov = governance_stability(inputs)
    longitudinal = make_longitudinal(project_root, daily, confidence, fresh)

    best_profile = "UNKNOWN"
    if not gov.empty and "is_best_profile" in gov.columns:
        best_rows = gov[(gov["scope"] == "current_selectivity") & (gov["is_best_profile"] == True)]
        if not best_rows.empty:
            best_profile = str(best_rows.iloc[0].get("profile", "UNKNOWN"))

    conf_label = "UNKNOWN"
    if not confidence.empty and "confidence_label" in confidence.columns:
        order = {"TOO_EARLY": 0, "WATCH": 1, "EMERGING": 2, "USEFUL": 3, "STRONG": 4}
        conf_label = max(confidence["confidence_label"].astype(str), key=lambda x: order.get(x, -1))

    problem_files = int(fresh["freshness_status"].astype(str).isin(["MISSING", "EMPTY", "BROKEN", "VERY_STALE"]).sum()) if not fresh.empty else 0
    high_warnings = int((warnings["severity"].astype(str) == "HIGH").sum()) if not warnings.empty and "severity" in warnings.columns else 0
    recommended = "OBSERVE"
    if high_warnings or problem_files:
        recommended = "INVESTIGATE_DATA_QUALITY"

    summary = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": iso(utc_now()),
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "freshness": {
            "components_checked": int(len(fresh)),
            "problem_files": problem_files,
            "fresh_files": int((fresh["freshness_status"] == "FRESH").sum()) if not fresh.empty else 0,
        },
        "performance": {
            "daily_rows": int(len(daily)),
            "layers_seen": sorted(daily["layer"].dropna().unique().tolist()) if not daily.empty and "layer" in daily.columns else [],
        },
        "sample_confidence": {
            "rows": int(len(confidence)),
            "best_label": conf_label,
        },
        "data_quality": {
            "warning_rows": int(len(warnings)),
            "high_severity": high_warnings,
        },
        "region_integrity": {
            "rows": int(len(region)),
            "statuses": sorted(region["status"].dropna().unique().tolist()) if not region.empty and "status" in region.columns else [],
        },
        "governance": {
            "rows": int(len(gov)),
            "current_best_profile": best_profile,
            "balanced_still_best": best_profile.upper() == "BALANCED",
        },
        "recommended_posture": recommended,
        "safety": SAFETY,
        "outputs": {
            "freshness": str(OUTPUT_DIR / "observation_system_freshness_v19_1.csv"),
            "daily_performance": str(OUTPUT_DIR / "observation_daily_performance_v19_1.csv"),
            "sample_confidence": str(OUTPUT_DIR / "observation_sample_confidence_v19_1.csv"),
            "data_quality_warnings": str(OUTPUT_DIR / "observation_data_quality_warnings_v19_1.csv"),
            "governance_stability": str(OUTPUT_DIR / "observation_governance_stability_v19_1.csv"),
            "region_integrity": str(OUTPUT_DIR / "observation_region_integrity_v19_1.csv"),
            "summary": str(OUTPUT_DIR / "observation_control_summary_v19_1.json"),
            "plain_english": str(OUTPUT_DIR / "observation_plain_english_report_v19_1.md"),
            "longitudinal": str(OUTPUT_DIR / "longitudinal_observation_progression_v19_1.csv"),
        },
        "known_limitations": [
            "This is a monitoring layer only. It does not decide trades or change strategy.",
            "Freshness depends on file modification times. If files are copied, freshness can reflect copy time.",
            "Winner confidence remains limited when upstream winner feed is unavailable.",
            "Sample confidence is a research heuristic, not proof of future profitability.",
        ],
    }

    fresh.to_csv(out_dir / "observation_system_freshness_v19_1.csv", index=False)
    daily.to_csv(out_dir / "observation_daily_performance_v19_1.csv", index=False)
    confidence.to_csv(out_dir / "observation_sample_confidence_v19_1.csv", index=False)
    warnings.to_csv(out_dir / "observation_data_quality_warnings_v19_1.csv", index=False)
    gov.to_csv(out_dir / "observation_governance_stability_v19_1.csv", index=False)
    region.to_csv(out_dir / "observation_region_integrity_v19_1.csv", index=False)
    longitudinal.to_csv(out_dir / "longitudinal_observation_progression_v19_1.csv", index=False)
    (out_dir / "observation_control_summary_v19_1.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out_dir / "observation_plain_english_report_v19_1.md").write_text(plain_english(summary, fresh, confidence, warnings, gov), encoding="utf-8")

    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--project-root", default=".", help="Project root. Defaults to current directory.")
    args = parser.parse_args()
    summary = run(Path(args.project_root))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
