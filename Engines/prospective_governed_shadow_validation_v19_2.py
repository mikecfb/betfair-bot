from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Tuple

import pandas as pd

VERSION = "v19_2"
TOOL = "Prospective Governed Shadow Validation & Settlement Intelligence v19.2"
UK_TZ_NOTE = "UTC timestamps are preserved in exports; dashboards display Europe/London where useful."

PROSPECTIVE_DIR = Path("Exports/ProspectiveGovernedShadowValidation_v19_2")
SETTLEMENT_DIR = Path("Exports/SettlementIntelligence_v19_2")
REGION_DIR = Path("Exports/RegionHostilityResearch_v19_2")

INPUT_LEDGER = Path("Exports/LiveShadowPaperTrader_v19_1/live_shadow_trade_ledger_v19_1.csv")
INPUT_SETTLEMENT = Path("Exports/LiveShadowPaperTrader_v19_1/settlement_tracker_v19_1.csv")
INPUT_SELECTIVITY = Path("Exports/SelectivityGovernanceRefinement_v19_1/selectivity_profile_comparison_v19_1.csv")
INPUT_REGION_TRADE = Path("Exports/AUSRegionComparativeIntelligence_v19_1/region_trade_performance_v19_1.csv")
INPUT_REGION_CANDIDATE = Path("Exports/AUSRegionComparativeIntelligence_v19_1/region_candidate_summary_v19_1.csv")
INPUT_REGION_REJECT = Path("Exports/AUSRegionComparativeIntelligence_v19_1/region_rejected_trade_reasons_v19_1.csv")

STATE_PATH = PROSPECTIVE_DIR / "prospective_state_v19_2.json"

PROFILES = {
    "BALANCED": {
        "description": "UK/IE TIGHT_SPREAD_PERSISTENCE with strong execution and fill quality.",
        "min_execution_quality": 90.0,
        "min_filled_fraction": 0.80,
    },
    "STRICT": {
        "description": "UK/IE TIGHT_SPREAD_PERSISTENCE with very strong execution and fill quality.",
        "min_execution_quality": 92.0,
        "min_filled_fraction": 0.90,
    },
}

FORBIDDEN_SAFETY = {
    "calls_betfair_api": False,
    "places_orders": False,
    "modifies_scanner": False,
    "modifies_cadence": False,
    "modifies_strategy_config": False,
    "modifies_db_schema": False,
    "writes_production_trade_tables": False,
    "research_only": True,
}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_dirs() -> None:
    for d in (PROSPECTIVE_DIR, SETTLEMENT_DIR, REGION_DIR):
        d.mkdir(parents=True, exist_ok=True)


def read_csv_safe(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def write_json(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or (isinstance(value, float) and math.isnan(value)):
            return default
        return float(value)
    except Exception:
        return default


def safe_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    return text in {"true", "1", "yes", "y"}


def load_state() -> Dict[str, Any]:
    if not STATE_PATH.exists():
        return {"seen_trade_ids": [], "created_utc": now_utc(), "runs": 0}
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"seen_trade_ids": [], "created_utc": now_utc(), "runs": 0, "state_read_warning": "state file could not be parsed"}


def save_state(state: Dict[str, Any]) -> None:
    write_json(STATE_PATH, state)


def apply_profile(row: pd.Series, profile: str) -> Tuple[bool, List[str]]:
    rules = PROFILES[profile]
    reasons: List[str] = []

    region = str(row.get("market_region", "")).upper()
    family = str(row.get("behavioural_family", ""))
    eq = safe_float(row.get("execution_quality_score"), -999.0)
    fill = safe_float(row.get("filled_fraction"), 0.0)

    if region != "UK_IE":
        reasons.append("blocked_region_not_uk_ie")
    if family != "TIGHT_SPREAD_PERSISTENCE":
        reasons.append("blocked_family_not_tight_spread_persistence")
    if eq < rules["min_execution_quality"]:
        reasons.append(f"blocked_execution_quality_below_{rules['min_execution_quality']}")
    if fill < rules["min_filled_fraction"]:
        reasons.append(f"blocked_filled_fraction_below_{rules['min_filled_fraction']}")

    return len(reasons) == 0, reasons


def settlement_bucket(row: pd.Series) -> str:
    result_class = str(row.get("result_class", "")).upper()
    backed_won = str(row.get("backed_runner_won", "")).upper()
    winner_known = safe_bool(row.get("actual_winner_known", False))
    settlement_state = str(row.get("settlement_state", "")).upper()

    if "UNRESOLVED" in result_class or "UNRESOLVED" in settlement_state:
        return "UNRESOLVED_CONSERVATIVE"
    if winner_known or backed_won in {"TRUE", "FALSE", "YES", "NO"}:
        return "RESOLVED_RESULT"
    if settlement_state == "CLOSED":
        return "CLOSED_WITHOUT_WINNER_FEED"
    if "OPEN" in settlement_state or "OPEN" in str(row.get("shadow_state", "")).upper():
        return "OPEN_OR_PENDING"
    return "UNKNOWN_SETTLEMENT_QUALITY"


def compute_drawdown(pnls: List[float]) -> float:
    equity = 0.0
    peak = 0.0
    worst = 0.0
    for pnl in pnls:
        equity += pnl
        peak = max(peak, equity)
        worst = min(worst, equity - peak)
    return round(worst, 2)


def confidence_label(days: int, closed_trades: int, resolution_rate: float, worst_drawdown: float, pnl: float, governance_consistency: float) -> str:
    if days < 3 or closed_trades < 50 or resolution_rate < 0.5:
        return "TOO EARLY"
    if days < 7 or closed_trades < 250 or resolution_rate < 0.8:
        return "WATCH"
    if closed_trades >= 500 and resolution_rate >= 0.95 and pnl > 0 and worst_drawdown > -250 and governance_consistency >= 0.65:
        return "PROMISING"
    if closed_trades >= 1000 and resolution_rate >= 0.98 and pnl > 0 and worst_drawdown > -500 and governance_consistency >= 0.75:
        return "STRUCTURALLY CREDIBLE"
    return "EMERGING"


def build_prospective_outputs(ledger: pd.DataFrame, bootstrap_existing: bool = False) -> Dict[str, Any]:
    state = load_state()
    seen = set(str(x) for x in state.get("seen_trade_ids", []))
    if ledger.empty or "trade_id" not in ledger.columns:
        new_rows = pd.DataFrame()
    elif not seen or bootstrap_existing:
        # First install creates a baseline of observed rows. This is marked as bootstrap, not forward proof.
        new_rows = ledger.copy()
    else:
        new_rows = ledger[~ledger["trade_id"].astype(str).isin(seen)].copy()

    if not new_rows.empty:
        state["seen_trade_ids"] = sorted(set(list(seen) + list(new_rows["trade_id"].astype(str))))
    state["runs"] = int(state.get("runs", 0)) + 1
    state["last_run_utc"] = now_utc()
    state["last_new_rows"] = int(len(new_rows))
    state["first_run_bootstrap_note"] = "Rows on first run are installation bootstrap evidence, not clean prospective proof. Subsequent runs are forward-only against newly seen trade IDs."
    save_state(state)

    ledger_records = []
    rejected_records = []
    summary_records = []

    for profile in PROFILES:
        allowed_pnls: List[float] = []
        allowed_count = 0
        closed_count = 0
        profitable_count = 0
        unresolved_pnl = 0.0
        resolved_pnl = 0.0
        unresolved_count = 0
        resolved_count = 0

        for _, row in new_rows.iterrows():
            accepted, reasons = apply_profile(row, profile)
            base = {
                "run_utc": state["last_run_utc"],
                "evidence_mode": "INITIAL_BOOTSTRAP_NOT_FORWARD_PROOF" if state["runs"] == 1 and not bootstrap_existing else "FORWARD_SEEN_ROW_TRACKING",
                "profile": profile,
                "trade_id": row.get("trade_id", ""),
                "candidate_key": row.get("candidate_key", ""),
                "opened_time_utc": row.get("opened_time_utc", ""),
                "market_region": row.get("market_region", ""),
                "market_id": row.get("market_id", ""),
                "selection_id": row.get("selection_id", ""),
                "runner_name": row.get("runner_name", ""),
                "behavioural_family": row.get("behavioural_family", ""),
                "execution_quality_score": safe_float(row.get("execution_quality_score")),
                "filled_fraction": safe_float(row.get("filled_fraction")),
                "settlement_state": row.get("settlement_state", ""),
                "settlement_bucket": settlement_bucket(row),
                "realistic_pnl": safe_float(row.get("realistic_pnl")),
                "result_class": row.get("result_class", ""),
                "research_only": True,
            }
            if accepted:
                allowed_count += 1
                pnl = safe_float(row.get("realistic_pnl"))
                allowed_pnls.append(pnl)
                if str(row.get("settlement_state", "")).upper().startswith("CLOSED") or str(row.get("settlement_state", "")).upper() == "CLOSED":
                    closed_count += 1
                if pnl > 0:
                    profitable_count += 1
                bucket = base["settlement_bucket"]
                if bucket == "UNRESOLVED_CONSERVATIVE":
                    unresolved_count += 1
                    unresolved_pnl += pnl
                elif bucket == "RESOLVED_RESULT":
                    resolved_count += 1
                    resolved_pnl += pnl
                ledger_records.append({**base, "governed_decision": "ACCEPTED", "rejection_reasons": ""})
            else:
                rejected_records.append({**base, "governed_decision": "REJECTED", "rejection_reasons": ";".join(reasons)})

        pnl_sum = round(sum(allowed_pnls), 2)
        dd = compute_drawdown(allowed_pnls)
        resolution_rate = round(resolved_count / closed_count, 4) if closed_count else 0.0
        governance_consistency = round(allowed_count / max(len(new_rows), 1), 4)
        summary_records.append({
            "profile": profile,
            "run_utc": state["last_run_utc"],
            "evidence_mode": "INITIAL_BOOTSTRAP_NOT_FORWARD_PROOF" if state["runs"] == 1 and not bootstrap_existing else "FORWARD_SEEN_ROW_TRACKING",
            "input_rows_seen_this_run": int(len(new_rows)),
            "trades_allowed": int(allowed_count),
            "trades_rejected": int(max(len(new_rows) - allowed_count, 0)),
            "closed_trades": int(closed_count),
            "profitable_trades": int(profitable_count),
            "strike_rate_percent": round((profitable_count / closed_count * 100), 2) if closed_count else 0.0,
            "combined_pnl": pnl_sum,
            "resolved_only_pnl": round(resolved_pnl, 2),
            "unresolved_conservative_pnl": round(unresolved_pnl, 2),
            "resolved_trade_count": int(resolved_count),
            "unresolved_conservative_count": int(unresolved_count),
            "result_resolution_rate_percent": round(resolution_rate * 100, 2),
            "worst_drawdown": dd,
            "governance_acceptance_rate_percent": round(governance_consistency * 100, 2),
            "confidence_label": confidence_label(1, closed_count, resolution_rate, dd, pnl_sum, governance_consistency),
            "plain_english_verdict": "Forward evidence is not mature yet. Treat as observation until enough newly accepted governed trades settle with result coverage.",
        })

    pd.DataFrame(ledger_records).to_csv(PROSPECTIVE_DIR / "prospective_governed_trade_ledger_v19_2.csv", index=False)
    pd.DataFrame(rejected_records).to_csv(PROSPECTIVE_DIR / "prospective_governed_rejections_v19_2.csv", index=False)
    pd.DataFrame(summary_records).to_csv(PROSPECTIVE_DIR / "prospective_governed_profile_summary_v19_2.csv", index=False)

    return {"state": state, "summary_records": summary_records, "new_rows": int(len(new_rows))}


def build_settlement_outputs(ledger: pd.DataFrame, settlement: pd.DataFrame) -> Dict[str, Any]:
    df = settlement.copy() if not settlement.empty else ledger.copy()
    records = []
    if not df.empty:
        df["settlement_bucket"] = df.apply(settlement_bucket, axis=1)
        df["realistic_pnl"] = pd.to_numeric(df.get("realistic_pnl", 0), errors="coerce").fillna(0.0)
        grouped = df.groupby("settlement_bucket", dropna=False).agg(
            trade_count=("trade_id", "count"),
            pnl=("realistic_pnl", "sum"),
        ).reset_index()
        for _, row in grouped.iterrows():
            records.append({
                "settlement_bucket": row["settlement_bucket"],
                "trade_count": int(row["trade_count"]),
                "pnl": round(float(row["pnl"]), 2),
            })
    pd.DataFrame(records).to_csv(SETTLEMENT_DIR / "settlement_resolution_quality_v19_2.csv", index=False)

    total = sum(r["trade_count"] for r in records) or 0
    unresolved = sum(r["trade_count"] for r in records if r["settlement_bucket"] == "UNRESOLVED_CONSERVATIVE")
    resolved = sum(r["trade_count"] for r in records if r["settlement_bucket"] == "RESOLVED_RESULT")
    unresolved_pnl = sum(r["pnl"] for r in records if r["settlement_bucket"] == "UNRESOLVED_CONSERVATIVE")
    resolved_pnl = sum(r["pnl"] for r in records if r["settlement_bucket"] == "RESOLVED_RESULT")
    combined_pnl = sum(r["pnl"] for r in records)

    summary = {
        "tool": "Settlement Intelligence v19.2",
        "generated_utc": now_utc(),
        "total_rows": total,
        "resolved_result_rows": resolved,
        "unresolved_conservative_rows": unresolved,
        "winner_feed_resolution_rate_percent": round((resolved / total * 100), 2) if total else 0.0,
        "unresolved_rate_percent": round((unresolved / total * 100), 2) if total else 0.0,
        "resolved_only_pnl": round(resolved_pnl, 2),
        "unresolved_conservative_pnl": round(unresolved_pnl, 2),
        "combined_pnl": round(combined_pnl, 2),
        "interpretation": "Settlement uncertainty is visible. Unresolved conservative losses are not hidden and should not be interpreted as fully resolved race-outcome truth.",
        "safety": FORBIDDEN_SAFETY,
    }
    write_json(SETTLEMENT_DIR / "settlement_intelligence_summary_v19_2.json", summary)

    lines = [
        "# Settlement Intelligence v19.2",
        "",
        f"Generated UTC: {summary['generated_utc']}",
        "",
        f"- Total settlement rows: {total}",
        f"- Resolved result rows: {resolved}",
        f"- Unresolved conservative rows: {unresolved}",
        f"- Winner/result resolution rate: {summary['winner_feed_resolution_rate_percent']}%",
        f"- Resolved-only P&L: £{summary['resolved_only_pnl']}",
        f"- Unresolved conservative P&L: £{summary['unresolved_conservative_pnl']}",
        f"- Combined P&L: £{summary['combined_pnl']}",
        "",
        "Interpretation: unresolved losses are separated, not hidden. Treat headline combined P&L as operationally conservative until result coverage improves.",
    ]
    (SETTLEMENT_DIR / "settlement_plain_english_report_v19_2.md").write_text("\n".join(lines), encoding="utf-8")
    return summary


def build_region_hostility_outputs(region_trade: pd.DataFrame, region_candidate: pd.DataFrame, region_reject: pd.DataFrame) -> Dict[str, Any]:
    rows = []
    regions = set()
    if not region_trade.empty and "region" in region_trade.columns:
        regions.update(region_trade["region"].astype(str).tolist())
    if not region_candidate.empty and "region" in region_candidate.columns:
        regions.update(region_candidate["region"].astype(str).tolist())

    for region in sorted(regions):
        t = region_trade[region_trade.get("region", pd.Series(dtype=str)).astype(str) == region] if not region_trade.empty else pd.DataFrame()
        c = region_candidate[region_candidate.get("region", pd.Series(dtype=str)).astype(str) == region] if not region_candidate.empty else pd.DataFrame()
        avg_fill = safe_float(t.iloc[0].get("avg_filled_fraction")) if not t.empty else 0.0
        avg_exec = safe_float(t.iloc[0].get("avg_execution_quality")) if not t.empty else 0.0
        hostile_trade = safe_float(t.iloc[0].get("hostile_trade_rate_percent")) if not t.empty else 0.0
        unclassified = safe_float(t.iloc[0].get("unclassified_rate_percent")) if not t.empty else 0.0
        spread = safe_float(c.iloc[0].get("avg_spread_ticks")) if not c.empty else 0.0
        matched = safe_float(c.iloc[0].get("avg_total_matched")) if not c.empty else 0.0

        liquidity_hostility = min(100.0, max(0.0, (spread * 1.5) + (50.0 if matched < 1000 else 0.0)))
        fill_hostility = round(max(0.0, 100.0 - avg_fill * 100.0), 2)
        execution_hostility = round(max(0.0, 100.0 - avg_exec), 2)
        combined = round((liquidity_hostility * 0.35) + (fill_hostility * 0.25) + (execution_hostility * 0.2) + (hostile_trade * 0.1) + (unclassified * 0.1), 2)
        verdict = "RESEARCH_ONLY_HOSTILE" if combined >= 70 else "WATCH_REGION" if combined >= 40 else "STABLE_RESEARCH_REGION"
        rows.append({
            "region": region,
            "avg_spread_ticks": spread,
            "avg_total_matched": matched,
            "avg_filled_fraction": avg_fill,
            "avg_execution_quality": avg_exec,
            "hostile_trade_rate_percent": hostile_trade,
            "unclassified_rate_percent": unclassified,
            "liquidity_hostility_score": round(liquidity_hostility, 2),
            "fill_hostility_score": fill_hostility,
            "execution_hostility_score": execution_hostility,
            "combined_hostility_score": combined,
            "region_research_verdict": verdict,
        })
    df = pd.DataFrame(rows)
    df.to_csv(REGION_DIR / "region_hostility_scores_v19_2.csv", index=False)

    summary = {
        "tool": "Region Hostility Research v19.2",
        "generated_utc": now_utc(),
        "regions_seen": sorted(regions),
        "aus_posture": "AUS remains discovery/research only unless hostility and settlement evidence materially improve.",
        "rows": rows,
        "safety": FORBIDDEN_SAFETY,
    }
    write_json(REGION_DIR / "region_hostility_summary_v19_2.json", summary)
    return summary


def build_retrospective_comparison(prospective_summary: List[Dict[str, Any]], selectivity: pd.DataFrame) -> None:
    rows = []
    for profile in PROFILES:
        p = next((x for x in prospective_summary if x.get("profile") == profile), {})
        r = selectivity[selectivity.get("profile", pd.Series(dtype=str)).astype(str) == profile] if not selectivity.empty else pd.DataFrame()
        retrospective_pnl = safe_float(r.iloc[0].get("realistic_pnl")) if not r.empty else None
        retrospective_trades = int(safe_float(r.iloc[0].get("trades_allowed"))) if not r.empty else 0
        prospective_pnl = safe_float(p.get("combined_pnl"))
        rows.append({
            "profile": profile,
            "retrospective_available": not r.empty,
            "retrospective_trades_allowed": retrospective_trades,
            "retrospective_pnl": retrospective_pnl if retrospective_pnl is not None else "Not available",
            "prospective_evidence_mode": p.get("evidence_mode", "NO_PROSPECTIVE_RUN_YET"),
            "prospective_trades_allowed_this_run": p.get("trades_allowed", 0),
            "prospective_pnl_this_run": prospective_pnl,
            "divergence_note": "Do not treat retrospective success as proof. Forward rows must accumulate after installation.",
        })
    pd.DataFrame(rows).to_csv(PROSPECTIVE_DIR / "prospective_vs_retrospective_comparison_v19_2.csv", index=False)


def build_plain_english_reports(status: Dict[str, Any]) -> None:
    prospective_summary = status.get("prospective_summary", [])
    settlement = status.get("settlement_summary", {})
    region = status.get("region_summary", {})
    lines = [
        "# Prospective Governed Shadow Validation v19.2",
        "",
        f"Generated UTC: {status['generated_utc']}",
        "",
        "## What this phase is testing",
        "This phase does not prove an edge. It starts a forward evidence trail for governed UK/IE BALANCED and STRICT tracks while keeping broad baseline evidence as a control.",
        "",
        "## Governed profile status",
    ]
    for rec in prospective_summary:
        lines.extend([
            f"### {rec.get('profile')}",
            f"- Evidence mode: {rec.get('evidence_mode')}",
            f"- Trades allowed this run: {rec.get('trades_allowed')}",
            f"- Closed trades: {rec.get('closed_trades')}",
            f"- Combined P&L: £{rec.get('combined_pnl')}",
            f"- Resolved-only P&L: £{rec.get('resolved_only_pnl')}",
            f"- Unresolved conservative P&L: £{rec.get('unresolved_conservative_pnl')}",
            f"- Confidence: {rec.get('confidence_label')}",
            "",
        ])
    lines.extend([
        "## Settlement truth warning",
        f"Winner/result resolution rate: {settlement.get('winner_feed_resolution_rate_percent', 0)}%",
        f"Unresolved conservative rows: {settlement.get('unresolved_conservative_rows', 0)}",
        "",
        "## Region posture",
        str(region.get("aus_posture", "AUS remains research only.")),
        "",
        "## Honest interpretation",
        "Treat early positive governed results as a hypothesis. The platform needs prospective closed trades with high result coverage before confidence can be upgraded.",
    ])
    (PROSPECTIVE_DIR / "prospective_governed_plain_english_report_v19_2.md").write_text("\n".join(lines), encoding="utf-8")


def run(bootstrap_existing: bool = False) -> Dict[str, Any]:
    ensure_dirs()
    ledger = read_csv_safe(INPUT_LEDGER)
    settlement = read_csv_safe(INPUT_SETTLEMENT)
    selectivity = read_csv_safe(INPUT_SELECTIVITY)
    region_trade = read_csv_safe(INPUT_REGION_TRADE)
    region_candidate = read_csv_safe(INPUT_REGION_CANDIDATE)
    region_reject = read_csv_safe(INPUT_REGION_REJECT)

    prospective = build_prospective_outputs(ledger, bootstrap_existing=bootstrap_existing)
    settlement_summary = build_settlement_outputs(ledger, settlement)
    region_summary = build_region_hostility_outputs(region_trade, region_candidate, region_reject)
    build_retrospective_comparison(prospective["summary_records"], selectivity)

    status = {
        "tool": TOOL,
        "version": VERSION,
        "generated_utc": now_utc(),
        "mode": "RESEARCH_ONLY_PROSPECTIVE_VALIDATION",
        "new_input_rows_this_run": prospective["new_rows"],
        "prospective_summary": prospective["summary_records"],
        "settlement_summary": settlement_summary,
        "region_summary": region_summary,
        "outputs": {
            "prospective_dir": str(PROSPECTIVE_DIR),
            "settlement_dir": str(SETTLEMENT_DIR),
            "region_dir": str(REGION_DIR),
        },
        "confidence_upgrade_thresholds": {
            "minimum_additional_continuous_days": 7,
            "minimum_closed_prospective_uk_ie_governed_trades": 500,
            "minimum_result_resolution_rate_percent": 95,
            "portfolio_snapshots_needed": 5,
        },
        "safety": FORBIDDEN_SAFETY,
        "known_limitations": [
            "First run may bootstrap from existing ledger rows and is explicitly labelled not forward proof.",
            "True prospective evidence begins after the state file exists and newly seen trade IDs accumulate.",
            "Settlement truth depends on result/winner feed quality; unresolved conservative losses are separated, not hidden.",
        ],
    }
    write_json(PROSPECTIVE_DIR / "prospective_governed_shadow_status_v19_2.json", status)
    build_plain_english_reports(status)
    return status


def main() -> None:
    parser = argparse.ArgumentParser(description=TOOL)
    parser.add_argument("--once", action="store_true", help="Run once and write v19.2 outputs")
    parser.add_argument("--bootstrap-existing", action="store_true", help="Use current ledger rows for an initial labelled bootstrap/reference run")
    parser.add_argument("--reset-state", action="store_true", help="Delete prospective state file before running")
    args = parser.parse_args()
    if args.reset_state and STATE_PATH.exists():
        STATE_PATH.unlink()
    status = run(bootstrap_existing=args.bootstrap_existing)
    print(json.dumps(status, indent=2, default=str))


if __name__ == "__main__":
    main()
