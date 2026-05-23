"""
Longitudinal Data Governance & Baseline Intelligence v19.1
Research-only, additive, export-driven.

Purpose:
- Audit current v19.1 research exports for missing/NaN/impossible values.
- Build a baseline inventory with confidence labels.
- Validate comparisons before showing deltas.
- Produce plain-English data governance outputs.

This engine does not call Betfair, does not modify scanner/cadence/config/DB, and writes only to
Exports/LongitudinalDataGovernance_v19_1.
"""
from __future__ import annotations

import json
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo
except Exception:  # pragma: no cover
    ZoneInfo = None  # type: ignore

import pandas as pd

VERSION = "v19_1"
TOOL_NAME = "Longitudinal Data Governance & Baseline Intelligence v19.1"
OUT_DIR = Path("Exports") / "LongitudinalDataGovernance_v19_1"


KNOWN_EXPORTS = {
    "live_shadow_daily": Path("Exports/LiveShadowPaperTrader_v19_1/daily_operational_report_v19_1.csv"),
    "live_shadow_ledger": Path("Exports/LiveShadowPaperTrader_v19_1/live_shadow_trade_ledger_v19_1.csv"),
    "live_shadow_closed": Path("Exports/LiveShadowPaperTrader_v19_1/live_shadow_closed_trades_v19_1.csv"),
    "live_shadow_status": Path("Exports/LiveShadowPaperTrader_v19_1/live_shadow_status_v19_1.json"),
    "selectivity_profiles": Path("Exports/SelectivityGovernanceRefinement_v19_1/selectivity_profile_comparison_v19_1.csv"),
    "selectivity_status": Path("Exports/SelectivityGovernanceRefinement_v19_1/selectivity_governance_status_v19_1.json"),
    "aus_region_trade_performance": Path("Exports/AUSRegionComparativeIntelligence_v19_1/region_trade_performance_v19_1.csv"),
    "aus_region_profile_comparison": Path("Exports/AUSRegionComparativeIntelligence_v19_1/region_selectivity_profile_comparison_v19_1.csv"),
    "aus_region_status": Path("Exports/AUSRegionComparativeIntelligence_v19_1/aus_region_comparative_status_v19_1.json"),
    "observation_summary": Path("Exports/ObservationControlCentre_v19_1/observation_control_summary_v19_1.json"),
    "observation_daily": Path("Exports/ObservationControlCentre_v19_1/observation_daily_performance_v19_1.csv"),
    "refresh_status": Path("Exports/ResearchReportRefreshOrchestrator_v19_1/refresh_status_v19_1.json"),
    "portfolio_intelligence_status": Path("Exports/PortfolioIntelligenceCentre_v19_1/portfolio_intelligence_status_v19_1.json"),
}

FINANCIAL_COLUMNS = {
    "realistic_pnl",
    "actual_net_profit",
    "expected_net_profit",
    "total_pnl",
    "pnl",
    "profit",
    "profit_loss",
    "equity",
    "worst_drawdown",
    "pnl_vs_baseline",
    "drawdown_vs_baseline",
    "pnl_vs_region_baseline",
    "drawdown_vs_region_baseline",
}

COUNT_COLUMNS = {
    "trades",
    "closed_trades",
    "shadow_trades_taken",
    "trades_allowed",
    "trades_rejected",
    "candidates_identified",
    "profitable_trades",
    "candidate_count",
}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def now_iso() -> str:
    return now_utc().isoformat()


def now_uk_iso() -> str:
    if ZoneInfo is None:
        return now_iso()
    return now_utc().astimezone(ZoneInfo("Europe/London")).isoformat()


def safe_float(value: Any) -> Optional[float]:
    if value is None:
        return None
    try:
        if isinstance(value, str) and value.strip() == "":
            return None
        f = float(value)
        if math.isnan(f) or math.isinf(f):
            return None
        return f
    except Exception:
        return None


def safe_int(value: Any) -> Optional[int]:
    f = safe_float(value)
    if f is None:
        return None
    return int(f)


def safe_money(value: Any) -> str:
    f = safe_float(value)
    if f is None:
        return "Not available"
    sign = "-" if f < 0 else ""
    return f"{sign}£{abs(f):,.2f}"


def safe_percent(value: Any) -> str:
    f = safe_float(value)
    if f is None:
        return "Not available"
    return f"{f:.2f}%"


def normalise_region(value: Any) -> str:
    s = str(value or "").strip().upper()
    if s in {"GB", "IE", "UK", "UK_IE", "GB_IE", "UK/IE", "UK-IE"}:
        return "UK_IE"
    if s in {"AU", "AUS", "AUSTRALIA"}:
        return "AUS"
    if not s:
        return "UNKNOWN"
    return s


def confidence_label(days: int, closed_trades: int, valid_pnl: bool, missing_count: int = 0) -> str:
    if not valid_pnl or closed_trades <= 0:
        return "TOO EARLY"
    if closed_trades < 50 or days < 2:
        return "WATCH"
    if closed_trades < 250 or days < 5:
        return "EMERGING"
    if closed_trades < 1000 or days < 14:
        return "USEFUL"
    if missing_count > 0:
        return "USEFUL_WITH_WARNINGS"
    return "STRONG"


def ensure_output() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)


def read_csv(path: Path) -> Tuple[pd.DataFrame, Optional[str]]:
    if not path.exists():
        return pd.DataFrame(), "missing"
    try:
        if path.stat().st_size == 0:
            return pd.DataFrame(), "empty"
        return pd.read_csv(path), None
    except Exception as exc:
        return pd.DataFrame(), f"read_error: {exc}"


def read_json(path: Path) -> Tuple[Dict[str, Any], Optional[str]]:
    if not path.exists():
        return {}, "missing"
    try:
        if path.stat().st_size == 0:
            return {}, "empty"
        return json.loads(path.read_text(encoding="utf-8")) or {}, None
    except Exception as exc:
        return {}, f"read_error: {exc}"


def write_json(path: Path, data: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")


def rows_to_csv(path: Path, rows: List[Dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(path, index=False)


def audit_dataframe(name: str, path: Path, df: pd.DataFrame, error: Optional[str]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if error:
        rows.append({
            "generated_utc": now_iso(),
            "source_key": name,
            "source_path": str(path),
            "severity": "HIGH" if error in {"missing", "empty"} else "MEDIUM",
            "finding_type": error,
            "column": "",
            "row_count": 0,
            "affected_count": 1,
            "plain_english": f"{name} is {error}. Comparisons depending on it may be unavailable.",
        })
        return rows

    rows.append({
        "generated_utc": now_iso(),
        "source_key": name,
        "source_path": str(path),
        "severity": "INFO",
        "finding_type": "file_loaded",
        "column": "",
        "row_count": len(df),
        "affected_count": 0,
        "plain_english": f"{name} loaded with {len(df)} rows and {len(df.columns)} columns.",
    })

    if df.empty:
        rows.append({
            "generated_utc": now_iso(),
            "source_key": name,
            "source_path": str(path),
            "severity": "MEDIUM",
            "finding_type": "empty_dataframe",
            "column": "",
            "row_count": 0,
            "affected_count": 0,
            "plain_english": f"{name} has no rows. Treat comparisons as unavailable.",
        })
        return rows

    for col in df.columns:
        series = df[col]
        missing = int(series.isna().sum())
        blanks = 0
        if series.dtype == object:
            blanks = int(series.astype(str).str.strip().isin(["", "nan", "NaN", "None", "NULL"]).sum())
        affected = max(missing, blanks)
        if affected:
            rows.append({
                "generated_utc": now_iso(),
                "source_key": name,
                "source_path": str(path),
                "severity": "MEDIUM" if col in FINANCIAL_COLUMNS or col in COUNT_COLUMNS else "LOW",
                "finding_type": "missing_or_blank_values",
                "column": col,
                "row_count": len(df),
                "affected_count": affected,
                "plain_english": f"{name}.{col} contains {affected} missing/blank values.",
            })

        lower = col.lower()
        if lower in FINANCIAL_COLUMNS or lower in COUNT_COLUMNS or any(token in lower for token in ["pnl", "profit", "drawdown", "equity", "trade", "candidate", "stake"]):
            coerced = pd.to_numeric(series, errors="coerce")
            invalid = int(coerced.isna().sum() - series.isna().sum())
            nonfinite = int((~pd.Series([math.isfinite(x) if pd.notna(x) else True for x in coerced])).sum())
            if invalid > 0 or nonfinite > 0:
                rows.append({
                    "generated_utc": now_iso(),
                    "source_key": name,
                    "source_path": str(path),
                    "severity": "MEDIUM",
                    "finding_type": "numeric_coercion_problem",
                    "column": col,
                    "row_count": len(df),
                    "affected_count": invalid + nonfinite,
                    "plain_english": f"{name}.{col} contains values that cannot be trusted as numbers.",
                })
    if "trade_id" in df.columns:
        dup = int(df["trade_id"].duplicated().sum())
        if dup:
            rows.append({
                "generated_utc": now_iso(),
                "source_key": name,
                "source_path": str(path),
                "severity": "HIGH",
                "finding_type": "duplicate_trade_id",
                "column": "trade_id",
                "row_count": len(df),
                "affected_count": dup,
                "plain_english": f"{name} has {dup} duplicate trade IDs. Ledger interpretation may be contaminated.",
            })
    if "market_region" in df.columns:
        regions = {normalise_region(x) for x in df["market_region"].dropna().unique()}
        if "UNKNOWN" in regions:
            rows.append({
                "generated_utc": now_iso(),
                "source_key": name,
                "source_path": str(path),
                "severity": "MEDIUM",
                "finding_type": "unknown_region_labels",
                "column": "market_region",
                "row_count": len(df),
                "affected_count": int((df["market_region"].isna() | (df["market_region"].astype(str).str.strip() == "")).sum()),
                "plain_english": f"{name} contains unknown region labels. Region comparisons may be weakened.",
            })
    return rows


def baseline_from_live_shadow(df: pd.DataFrame, path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if df.empty:
        return rows
    dates = sorted(df["date"].dropna().astype(str).unique().tolist()) if "date" in df.columns else []
    total_pnl = safe_float(df.get("realistic_pnl", pd.Series(dtype=float)).sum())
    closed = safe_int(df.get("closed_trades", pd.Series(dtype=float)).sum()) or 0
    candidates = safe_int(df.get("candidates_identified", pd.Series(dtype=float)).sum()) or 0
    days = len(dates)
    rows.append({
        "baseline_key": "live_shadow_baseline",
        "baseline_label": "Live-shadow baseline",
        "source_file": str(path),
        "date_start": dates[0] if dates else "",
        "date_end": dates[-1] if dates else "",
        "days_observed": days,
        "trades_or_candidates": closed,
        "candidates": candidates,
        "profit_loss": total_pnl,
        "profit_loss_display": safe_money(total_pnl),
        "sample_sufficient": closed >= 250 and days >= 3,
        "valid_for_comparison": total_pnl is not None and closed > 0,
        "confidence_label": confidence_label(days, closed, total_pnl is not None),
        "plain_english": "Current live-shadow baseline generated from daily operational reports.",
    })
    return rows


def baseline_from_selectivity(df: pd.DataFrame, path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if df.empty or "profile" not in df.columns:
        return rows
    for _, r in df.iterrows():
        profile = str(r.get("profile", "UNKNOWN"))
        pnl = safe_float(r.get("realistic_pnl"))
        closed = safe_int(r.get("closed_trades")) or 0
        rows.append({
            "baseline_key": f"selectivity_{profile.lower()}",
            "baseline_label": f"Selectivity profile: {profile}",
            "source_file": str(path),
            "date_start": "",
            "date_end": "",
            "days_observed": 1,
            "trades_or_candidates": closed,
            "candidates": safe_int(r.get("trades_allowed")) or 0,
            "profit_loss": pnl,
            "profit_loss_display": safe_money(pnl),
            "sample_sufficient": closed >= 50,
            "valid_for_comparison": pnl is not None and closed > 0,
            "confidence_label": confidence_label(1, closed, pnl is not None),
            "plain_english": f"Counterfactual selectivity baseline for {profile}.",
        })
    return rows


def baseline_from_regions(df: pd.DataFrame, path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if df.empty or "region" not in df.columns:
        return rows
    for _, r in df.iterrows():
        region = normalise_region(r.get("region"))
        pnl = safe_float(r.get("realistic_pnl"))
        closed = safe_int(r.get("closed_trades")) or 0
        rows.append({
            "baseline_key": f"region_{region.lower()}_baseline",
            "baseline_label": f"Region baseline: {region}",
            "source_file": str(path),
            "date_start": "",
            "date_end": "",
            "days_observed": 1,
            "trades_or_candidates": closed,
            "candidates": safe_int(r.get("shadow_trades_taken")) or 0,
            "profit_loss": pnl,
            "profit_loss_display": safe_money(pnl),
            "sample_sufficient": closed >= 250,
            "valid_for_comparison": pnl is not None and closed > 0,
            "confidence_label": confidence_label(1, closed, pnl is not None),
            "plain_english": f"Region-specific baseline for {region}. Treat low settled samples cautiously.",
        })
    return rows


def add_missing_expected_baselines(rows: List[Dict[str, Any]]) -> None:
    existing = {r["baseline_key"] for r in rows}
    expected = [
        ("early_stage_bot_baseline", "Early-stage bot baseline", "No valid early-stage baseline export was found."),
        ("portfolio_realism_baseline", "Portfolio realism baseline", "No current portfolio intelligence status export was found."),
    ]
    for key, label, reason in expected:
        if key not in existing:
            rows.append({
                "baseline_key": key,
                "baseline_label": label,
                "source_file": "",
                "date_start": "",
                "date_end": "",
                "days_observed": 0,
                "trades_or_candidates": 0,
                "candidates": 0,
                "profit_loss": None,
                "profit_loss_display": "Not available",
                "sample_sufficient": False,
                "valid_for_comparison": False,
                "confidence_label": "TOO EARLY",
                "plain_english": reason,
            })


def comparison_rows(baselines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_key = {b["baseline_key"]: b for b in baselines}
    comparisons = [
        ("early_vs_live_shadow", "Early-stage bot vs current live-shadow", "early_stage_bot_baseline", "live_shadow_baseline"),
        ("live_shadow_vs_balanced", "Live-shadow baseline vs BALANCED selectivity", "live_shadow_baseline", "selectivity_balanced"),
        ("uk_ie_vs_aus", "UK/IE region baseline vs AUS region baseline", "region_uk_ie_baseline", "region_aus_baseline"),
        ("balanced_vs_strict", "BALANCED vs STRICT selectivity", "selectivity_balanced", "selectivity_strict"),
    ]
    out: List[Dict[str, Any]] = []
    for key, label, a_key, b_key in comparisons:
        a, b = by_key.get(a_key), by_key.get(b_key)
        valid = False
        reasons: List[str] = []
        if a is None:
            reasons.append(f"Missing baseline: {a_key}")
        if b is None:
            reasons.append(f"Missing baseline: {b_key}")
        if a is not None and not a.get("valid_for_comparison"):
            reasons.append(f"{a.get('baseline_label')} is not valid for comparison: {a.get('plain_english')}")
        if b is not None and not b.get("valid_for_comparison"):
            reasons.append(f"{b.get('baseline_label')} is not valid for comparison: {b.get('plain_english')}")
        a_pnl = safe_float(a.get("profit_loss") if a else None)
        b_pnl = safe_float(b.get("profit_loss") if b else None)
        if a_pnl is None or b_pnl is None:
            reasons.append("Both sides need valid numeric profit/loss before the comparison can be trusted.")
        if not reasons:
            valid = True
        delta = (b_pnl - a_pnl) if valid and a_pnl is not None and b_pnl is not None else None
        out.append({
            "comparison_key": key,
            "comparison_label": label,
            "left_baseline": a_key,
            "right_baseline": b_key,
            "valid_comparison": valid,
            "left_profit_loss": a_pnl,
            "right_profit_loss": b_pnl,
            "change_profit_loss": delta,
            "left_profit_loss_display": safe_money(a_pnl),
            "right_profit_loss_display": safe_money(b_pnl),
            "change_display": safe_money(delta) if valid else "Comparison unavailable",
            "reason": "; ".join(reasons) if reasons else "Valid comparison.",
            "what_data_is_needed": "" if valid else "Provide compatible, numeric baseline exports with sufficient settled/closed sample.",
        })
    return out


def continuity_report(frames: Dict[str, pd.DataFrame], findings: List[Dict[str, Any]], baselines: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    live = frames.get("live_shadow_daily", pd.DataFrame())
    select = frames.get("selectivity_profiles", pd.DataFrame())
    regions = frames.get("aus_region_trade_performance", pd.DataFrame())
    days = 0
    if not live.empty and "date" in live.columns:
        days = len(live["date"].dropna().astype(str).unique())
    available_baselines = sum(1 for b in baselines if b.get("valid_for_comparison"))
    missing_high = sum(1 for f in findings if f.get("severity") == "HIGH")
    nan_financial = sum(1 for f in findings if f.get("finding_type") in {"missing_or_blank_values", "numeric_coercion_problem"} and str(f.get("column", "")).lower() in FINANCIAL_COLUMNS)
    rows = [{
        "generated_utc": now_iso(),
        "observed_days": days,
        "live_shadow_daily_rows": len(live),
        "selectivity_profiles": len(select) if not select.empty else 0,
        "regions_reported": len(regions) if not regions.empty else 0,
        "valid_baselines": available_baselines,
        "total_baselines": len(baselines),
        "high_severity_findings": missing_high,
        "financial_missing_or_invalid_findings": nan_financial,
        "continuity_label": confidence_label(days, sum(safe_int(b.get("trades_or_candidates")) or 0 for b in baselines), available_baselines > 0, missing_high),
        "plain_english": "Longitudinal evidence is improving as observed days and valid baselines increase. Missing baseline exports should not be interpreted as losses.",
    }]
    return rows


def build_plain_english(baselines: List[Dict[str, Any]], comparisons: List[Dict[str, Any]], findings: List[Dict[str, Any]], continuity: List[Dict[str, Any]]) -> str:
    high = [f for f in findings if f.get("severity") == "HIGH"]
    invalid = [c for c in comparisons if not c.get("valid_comparison")]
    valid = [c for c in comparisons if c.get("valid_comparison")]
    lines = [
        f"# {TOOL_NAME}",
        "",
        f"Generated UTC: {now_iso()}",
        f"Generated UK local: {now_uk_iso()}",
        "",
        "## Main verdict",
        "",
    ]
    if invalid:
        lines.append("Some comparisons are not valid yet. They should be displayed as unavailable, not as £nan or -£nan.")
    else:
        lines.append("All configured core comparisons currently have enough numeric data to display safely.")
    lines += ["", "## Baseline confidence", ""]
    for b in baselines:
        lines.append(f"- **{b['baseline_label']}**: {b['confidence_label']} | P/L: {b['profit_loss_display']} | {b['plain_english']}")
    lines += ["", "## Comparison validity", ""]
    for c in comparisons:
        status = "VALID" if c["valid_comparison"] else "UNAVAILABLE"
        lines.append(f"- **{c['comparison_label']}**: {status}. {c['reason']}")
    lines += ["", "## Data quality", ""]
    lines.append(f"High-severity findings: {len(high)}")
    if high:
        for f in high[:10]:
            lines.append(f"- {f['plain_english']}")
    else:
        lines.append("No high-severity data governance findings detected in the configured export set.")
    if continuity:
        lines += ["", "## Longitudinal continuity", "", continuity[0].get("plain_english", "")]
    lines += ["", "## Dashboard instruction", "", "Dashboards should use the governance outputs here to display missing comparisons as clear labels rather than raw NaN values."]
    return "\n".join(lines) + "\n"


def run(project_root: Optional[Path] = None) -> Dict[str, Any]:
    if project_root is None:
        project_root = Path.cwd()
    os.chdir(project_root)
    ensure_output()

    frames: Dict[str, pd.DataFrame] = {}
    jsons: Dict[str, Dict[str, Any]] = {}
    findings: List[Dict[str, Any]] = []

    for key, rel in KNOWN_EXPORTS.items():
        path = Path(rel)
        if path.suffix.lower() == ".csv":
            df, error = read_csv(path)
            frames[key] = df
            findings.extend(audit_dataframe(key, path, df, error))
        elif path.suffix.lower() == ".json":
            data, error = read_json(path)
            jsons[key] = data
            if error:
                findings.append({
                    "generated_utc": now_iso(),
                    "source_key": key,
                    "source_path": str(path),
                    "severity": "MEDIUM" if error == "missing" else "LOW",
                    "finding_type": error,
                    "column": "",
                    "row_count": 0,
                    "affected_count": 1,
                    "plain_english": f"{key} JSON is {error}.",
                })

    baselines: List[Dict[str, Any]] = []
    baselines.extend(baseline_from_live_shadow(frames.get("live_shadow_daily", pd.DataFrame()), KNOWN_EXPORTS["live_shadow_daily"]))
    baselines.extend(baseline_from_selectivity(frames.get("selectivity_profiles", pd.DataFrame()), KNOWN_EXPORTS["selectivity_profiles"]))
    baselines.extend(baseline_from_regions(frames.get("aus_region_trade_performance", pd.DataFrame()), KNOWN_EXPORTS["aus_region_trade_performance"]))
    add_missing_expected_baselines(baselines)

    comparisons = comparison_rows(baselines)
    missing_audit = [f for f in findings if f.get("finding_type") in {"missing", "empty", "missing_or_blank_values", "numeric_coercion_problem"}]
    continuity = continuity_report(frames, findings, baselines)

    rows_to_csv(OUT_DIR / "data_governance_findings_v19_1.csv", findings)
    rows_to_csv(OUT_DIR / "baseline_inventory_v19_1.csv", baselines)
    rows_to_csv(OUT_DIR / "comparison_validity_report_v19_1.csv", comparisons)
    rows_to_csv(OUT_DIR / "missing_value_audit_v19_1.csv", missing_audit)
    rows_to_csv(OUT_DIR / "longitudinal_continuity_report_v19_1.csv", continuity)

    valid_comparisons = sum(1 for c in comparisons if c.get("valid_comparison"))
    invalid_comparisons = len(comparisons) - valid_comparisons
    confidence_summary = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": now_iso(),
        "generated_uk_local": now_uk_iso(),
        "research_only": True,
        "baseline_count": len(baselines),
        "valid_baselines": sum(1 for b in baselines if b.get("valid_for_comparison")),
        "valid_comparisons": valid_comparisons,
        "invalid_comparisons": invalid_comparisons,
        "confidence_by_baseline": {b["baseline_key"]: b["confidence_label"] for b in baselines},
        "dashboard_policy": {
            "display_raw_nan": False,
            "missing_money_label": "Not available",
            "invalid_comparison_label": "Comparison unavailable",
            "negative_values_are_real_only_if_numeric": True,
        },
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_strategy_config": False,
            "modifies_db_schema": False,
            "writes_only": str(OUT_DIR),
        },
    }
    write_json(OUT_DIR / "baseline_confidence_summary_v19_1.json", confidence_summary)

    plain = build_plain_english(baselines, comparisons, findings, continuity)
    (OUT_DIR / "plain_english_data_governance_report_v19_1.md").write_text(plain, encoding="utf-8")

    status = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": now_iso(),
        "generated_uk_local": now_uk_iso(),
        "mode": "RESEARCH_ONLY_DATA_GOVERNANCE",
        "outputs": {
            "data_governance_findings": str(OUT_DIR / "data_governance_findings_v19_1.csv"),
            "baseline_inventory": str(OUT_DIR / "baseline_inventory_v19_1.csv"),
            "comparison_validity_report": str(OUT_DIR / "comparison_validity_report_v19_1.csv"),
            "missing_value_audit": str(OUT_DIR / "missing_value_audit_v19_1.csv"),
            "longitudinal_continuity_report": str(OUT_DIR / "longitudinal_continuity_report_v19_1.csv"),
            "baseline_confidence_summary": str(OUT_DIR / "baseline_confidence_summary_v19_1.json"),
            "plain_english": str(OUT_DIR / "plain_english_data_governance_report_v19_1.md"),
            "status": str(OUT_DIR / "longitudinal_data_governance_status_v19_1.json"),
        },
        "summary": {
            "findings": len(findings),
            "high_severity_findings": sum(1 for f in findings if f.get("severity") == "HIGH"),
            "baseline_count": len(baselines),
            "valid_comparisons": valid_comparisons,
            "invalid_comparisons": invalid_comparisons,
            "raw_nan_dashboard_policy": "BLOCK_AND_LABEL",
        },
        "safety": confidence_summary["safety"],
        "known_limitations": [
            "This phase audits and explains data quality; it does not reconstruct missing historical baselines.",
            "Comparison validity depends on available export schemas and sample sizes.",
            "Dedicated dashboard avoids raw NaN display; existing dashboards should be patched separately only when safe.",
        ],
    }
    write_json(OUT_DIR / "longitudinal_data_governance_status_v19_1.json", status)
    return status


if __name__ == "__main__":
    print(json.dumps(run(), indent=2, default=str))
