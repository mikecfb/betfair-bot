from __future__ import annotations

import json
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

VERSION = "v19_2"
TOOL_NAME = "Settlement Resolution Diagnostic & Asynchronous Result Reconciliation v19.2"
OUTPUT_DIR = Path("Exports") / "SettlementResolution_v19_2"

SAFE_DELAY_MINUTES = 30

STAGE_SOURCES = {
    "candidate_source": [
        Path("Exports") / "LiveShadowPaperTrader_v19_1" / "live_shadow_candidate_feed_v19_1.csv",
        Path("Exports") / "CandidateSurvivability_v19_1" / "candidate_survivability_states_v19_1.csv",
    ],
    "live_shadow_ledger": [
        Path("Exports") / "LiveShadowPaperTrader_v19_1" / "live_shadow_trade_ledger_v19_1.csv",
    ],
    "settlement_tracker": [
        Path("Exports") / "LiveShadowPaperTrader_v19_1" / "settlement_tracker_v19_1.csv",
    ],
    "prospective_governed_ledger": [
        Path("Exports") / "ProspectiveGovernedShadowValidation_v19_2" / "prospective_governed_trade_ledger_v19_2.csv",
    ],
}

RESULT_FEED_CANDIDATES = [
    Path("Exports") / "SettlementResolution_v19_2" / "official_results_input_v19_2.csv",
    Path("Exports") / "SettlementResolution_v19_2" / "manual_results_input_v19_2.csv",
    Path("Exports") / "BetfairMarketResults_v19_2" / "market_results_v19_2.csv",
]

FIELDS_TO_AUDIT = [
    "market_id",
    "selection_id",
    "event_id",
    "market_start_time",
    "scheduled_off_time",
    "start_time_utc",
    "runner_name",
    "selection_name",
    "trade_id",
    "candidate_key",
    "governance_profile",
    "profile",
    "behavioural_family",
    "market_region",
    "settlement_state",
    "actual_winner_known",
    "backed_runner_won",
    "result_class",
]


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime]) -> Optional[str]:
    if dt is None:
        return None
    return dt.astimezone(timezone.utc).isoformat()


def safe_read_csv(path: Path, max_rows: Optional[int] = None) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    try:
        return pd.read_csv(path, nrows=max_rows, low_memory=False)
    except Exception:
        try:
            return pd.read_csv(path, nrows=max_rows, encoding="utf-8-sig", low_memory=False)
        except Exception:
            return pd.DataFrame()


def first_existing(paths: List[Path]) -> Tuple[Optional[Path], pd.DataFrame]:
    for path in paths:
        df = safe_read_csv(path)
        if not df.empty:
            return path, df
        if path.exists():
            return path, df
    return None, pd.DataFrame()


def present_value(v: Any) -> bool:
    if v is None:
        return False
    if isinstance(v, float) and math.isnan(v):
        return False
    s = str(v).strip()
    if s == "" or s.lower() in {"nan", "none", "null", "nat"}:
        return False
    return True


def normalise_str(v: Any) -> str:
    if not present_value(v):
        return ""
    return str(v).strip()


def parse_dt(v: Any) -> Optional[datetime]:
    if not present_value(v):
        return None
    try:
        ts = pd.to_datetime(v, utc=True, errors="coerce")
        if pd.isna(ts):
            return None
        return ts.to_pydatetime()
    except Exception:
        return None


def numeric(v: Any, default: float = 0.0) -> float:
    try:
        if not present_value(v):
            return default
        out = float(v)
        if math.isnan(out) or math.isinf(out):
            return default
        return out
    except Exception:
        return default


def choose_col(row: pd.Series, names: List[str]) -> Any:
    for n in names:
        if n in row.index and present_value(row.get(n)):
            return row.get(n)
    return None


def stage_field_audit(stage: str, path: Optional[Path], df: pd.DataFrame) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    total = int(len(df))
    for field in FIELDS_TO_AUDIT:
        exists = field in df.columns
        populated = 0
        if exists and total:
            populated = int(df[field].apply(present_value).sum())
        rows.append({
            "stage": stage,
            "source_file": str(path) if path else "MISSING",
            "field": field,
            "field_exists": bool(exists),
            "rows": total,
            "populated_rows": populated,
            "population_rate_percent": round((populated / total * 100.0), 2) if total else 0.0,
            "diagnosis": "OK" if exists and populated else ("FIELD_MISSING" if not exists else "FIELD_EMPTY"),
        })
    return rows


def result_feed_status() -> Dict[str, Any]:
    available = []
    for path in RESULT_FEED_CANDIDATES:
        if path.exists():
            df = safe_read_csv(path, max_rows=5)
            available.append({"path": str(path), "rows_sampled": int(len(df)), "columns": list(df.columns)})
    return {
        "result_feed_available": bool(available),
        "available_feeds": available,
        "supported_future_inputs": [str(p) for p in RESULT_FEED_CANDIDATES],
    }


def infer_failure(row: pd.Series, result_feed_available: bool, now: datetime) -> Tuple[str, str, Optional[str]]:
    market_id = choose_col(row, ["market_id"])
    selection_id = choose_col(row, ["selection_id"])
    start_val = choose_col(row, ["start_time_utc", "market_start_time", "scheduled_off_time"])
    trade_id = choose_col(row, ["trade_id"])
    candidate_key = choose_col(row, ["candidate_key"])

    if not present_value(market_id):
        return "MISSING_MARKET_ID", "Settlement cannot be resolved because market_id is missing.", None
    if not present_value(selection_id):
        return "MISSING_SELECTION_ID", "Settlement cannot be resolved because selection_id is missing.", None
    if not present_value(start_val):
        return "MISSING_START_TIME", "Settlement cannot be timed because race start/off time is missing.", None
    if not present_value(trade_id):
        return "TRADE_ID_NOT_PERSISTED", "Settlement cannot be reliably tracked because trade_id is missing.", None
    if not present_value(candidate_key):
        # Warning, not a hard blocker for market settlement, but important for identity continuity.
        pass

    start_dt = parse_dt(start_val)
    if start_dt is None:
        return "MISSING_START_TIME", "Settlement cannot be timed because race start/off time could not be parsed.", None

    eligible_dt = start_dt + timedelta(minutes=SAFE_DELAY_MINUTES)
    if now < eligible_dt:
        return "RESULT_LOOKUP_TOO_EARLY", "Settlement retry delay required. Race has not passed the safe post-off delay yet.", iso(eligible_dt)

    if not result_feed_available:
        return "RESULT_FEED_NOT_AVAILABLE", "Result truth is missing. No supported official/manual result feed was found.", iso(eligible_dt)

    return "RESULT_LOOKUP_READY", "Identifiers are present and the row is eligible for result reconciliation when a feed is loaded.", iso(eligible_dt)


def merge_prior_queue(queue: pd.DataFrame, prior_path: Path) -> pd.DataFrame:
    if not prior_path.exists() or queue.empty:
        return queue
    prior = safe_read_csv(prior_path)
    if prior.empty or "trade_id" not in prior.columns:
        return queue
    keep_cols = [c for c in ["trade_id", "attempt_count", "first_seen_utc", "last_attempt_utc", "resolution_status"] if c in prior.columns]
    if not keep_cols:
        return queue
    prior_small = prior[keep_cols].drop_duplicates(subset=["trade_id"], keep="last")
    out = queue.merge(prior_small, on="trade_id", how="left", suffixes=("", "_prior"))
    if "attempt_count_prior" in out.columns:
        out["attempt_count"] = out["attempt_count_prior"].fillna(out.get("attempt_count", 0)).fillna(0).astype(int)
        out.drop(columns=["attempt_count_prior"], inplace=True)
    if "first_seen_utc_prior" in out.columns:
        out["first_seen_utc"] = out["first_seen_utc_prior"].fillna(out["first_seen_utc"])
        out.drop(columns=["first_seen_utc_prior"], inplace=True)
    if "last_attempt_utc_prior" in out.columns:
        out["last_attempt_utc"] = out["last_attempt_utc_prior"]
        out.drop(columns=["last_attempt_utc_prior"], inplace=True)
    if "resolution_status_prior" in out.columns:
        out["prior_resolution_status"] = out["resolution_status_prior"]
        out.drop(columns=["resolution_status_prior"], inplace=True)
    return out


def build_pending_queue(live_ledger: pd.DataFrame, prospective: pd.DataFrame, now: datetime, feed_available: bool) -> pd.DataFrame:
    frames = []
    if not live_ledger.empty:
        df = live_ledger.copy()
        df["queue_source"] = "live_shadow_trade_ledger"
        frames.append(df)
    if not prospective.empty:
        df = prospective.copy()
        df["queue_source"] = "prospective_governed_trade_ledger"
        frames.append(df)
    if not frames:
        return pd.DataFrame()

    all_rows = pd.concat(frames, ignore_index=True, sort=False)
    if "trade_id" in all_rows.columns:
        all_rows = all_rows.drop_duplicates(subset=["trade_id"], keep="last")

    # Keep unresolved or unknown rows plus all rows without resolved winner truth for diagnostic completeness.
    def unsettled(row: pd.Series) -> bool:
        state = normalise_str(row.get("settlement_state")).upper()
        winner_known = normalise_str(row.get("actual_winner_known")).upper()
        result = normalise_str(row.get("result_class")).upper()
        return (
            "UNRESOLVED" in state or
            "UNKNOWN" in result or
            winner_known in {"", "FALSE", "0", "UNKNOWN"} or
            "UNRESOLVED" in result
        )

    subset = all_rows[all_rows.apply(unsettled, axis=1)].copy()
    records: List[Dict[str, Any]] = []
    for _, row in subset.iterrows():
        reason, plain, eligible = infer_failure(row, feed_available, now)
        start_val = choose_col(row, ["start_time_utc", "market_start_time", "scheduled_off_time"])
        rec = {
            "trade_id": normalise_str(choose_col(row, ["trade_id"])),
            "candidate_key": normalise_str(choose_col(row, ["candidate_key"])),
            "market_id": normalise_str(choose_col(row, ["market_id"])),
            "selection_id": normalise_str(choose_col(row, ["selection_id"])),
            "event_id": normalise_str(choose_col(row, ["event_id"])),
            "runner_name": normalise_str(choose_col(row, ["runner_name", "selection_name"])),
            "market_region": normalise_str(choose_col(row, ["market_region"])),
            "profile": normalise_str(choose_col(row, ["profile", "governance_profile"])),
            "behavioural_family": normalise_str(choose_col(row, ["behavioural_family"])),
            "start_time_utc": normalise_str(start_val),
            "first_seen_utc": iso(now),
            "eligible_for_resolution_utc": eligible,
            "last_attempt_utc": None,
            "attempt_count": 0,
            "resolution_status": "PENDING" if reason in {"RESULT_FEED_NOT_AVAILABLE", "RESULT_LOOKUP_READY", "RESULT_LOOKUP_TOO_EARLY"} else "BLOCKED",
            "failure_reason": reason,
            "plain_english": plain,
            "settlement_state": normalise_str(choose_col(row, ["settlement_state"])),
            "actual_winner_known": normalise_str(choose_col(row, ["actual_winner_known"])),
            "backed_runner_won": normalise_str(choose_col(row, ["backed_runner_won"])),
            "result_class": normalise_str(choose_col(row, ["result_class"])),
            "realistic_pnl": numeric(choose_col(row, ["realistic_pnl"]), 0.0),
            "queue_source": normalise_str(row.get("queue_source")),
            "research_only": normalise_str(choose_col(row, ["research_only"])),
        }
        records.append(rec)
    queue = pd.DataFrame(records)
    if not queue.empty:
        queue = merge_prior_queue(queue, OUTPUT_DIR / "pending_settlement_queue_v19_2.csv")
    return queue


def identity_continuity(live_ledger: pd.DataFrame, settlement: pd.DataFrame, prospective: pd.DataFrame, candidate: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    if live_ledger.empty:
        return pd.DataFrame(rows)

    settlement_ids = set(settlement["trade_id"].dropna().astype(str)) if "trade_id" in settlement.columns else set()
    prospective_ids = set(prospective["trade_id"].dropna().astype(str)) if "trade_id" in prospective.columns else set()
    candidate_keys = set(candidate["candidate_key"].dropna().astype(str)) if "candidate_key" in candidate.columns else set()

    for _, row in live_ledger.iterrows():
        trade_id = normalise_str(row.get("trade_id"))
        candidate_key = normalise_str(row.get("candidate_key"))
        failures = []
        for col, code in [
            ("market_id", "MISSING_MARKET_ID"),
            ("selection_id", "MISSING_SELECTION_ID"),
            ("start_time_utc", "MISSING_START_TIME"),
            ("trade_id", "TRADE_ID_NOT_PERSISTED"),
            ("candidate_key", "CANDIDATE_KEY_NOT_PERSISTED"),
        ]:
            if not present_value(row.get(col)):
                failures.append(code)
        if trade_id and settlement_ids and trade_id not in settlement_ids:
            failures.append("SETTLEMENT_ROW_UNMATCHED")
        if candidate_key and candidate_keys and candidate_key not in candidate_keys:
            failures.append("CANDIDATE_SOURCE_UNMATCHED")
        if not present_value(row.get("selection_id")) and present_value(row.get("runner_name")):
            failures.append("RUNNER_NAME_ONLY_MATCHING_RISK")
        rows.append({
            "trade_id": trade_id,
            "candidate_key": candidate_key,
            "market_id": normalise_str(row.get("market_id")),
            "selection_id": normalise_str(row.get("selection_id")),
            "market_region": normalise_str(row.get("market_region")),
            "behavioural_family": normalise_str(row.get("behavioural_family")),
            "in_live_shadow_ledger": True,
            "in_settlement_tracker": bool(trade_id in settlement_ids) if trade_id else False,
            "in_prospective_governed_ledger": bool(trade_id in prospective_ids) if trade_id else False,
            "candidate_key_in_candidate_source": bool(candidate_key in candidate_keys) if candidate_key else False,
            "identity_failure_count": len(failures),
            "identity_failures": ";".join(failures) if failures else "OK",
        })
    return pd.DataFrame(rows)


def write_plain_english(summary: Dict[str, Any], failure_counts: pd.DataFrame) -> str:
    lines = []
    lines.append("# Settlement Resolution v19.2 Plain-English Report")
    lines.append("")
    lines.append(f"Generated UTC: {summary['generated_utc']}")
    lines.append("")
    lines.append("## What this phase found")
    lines.append("")
    if summary["result_feed_available"]:
        lines.append("A supported result feed was found. Rows with complete market_id and selection_id can be reconciled by future resolver logic.")
    else:
        lines.append("Result truth is missing. No supported official/manual result feed was found, so the system must not pretend winners are known.")
    lines.append("")
    lines.append(f"Pending/unresolved queue rows: **{summary['pending_queue_rows']}**")
    lines.append(f"Rows blocked by missing identifiers: **{summary['blocked_by_missing_identifiers']}**")
    lines.append(f"Rows blocked by missing result feed: **{summary['blocked_by_missing_result_feed']}**")
    lines.append(f"Rows too early for retry: **{summary['too_early_rows']}**")
    lines.append(f"Rows with market_id populated: **{summary['market_id_population_rate_percent']}%**")
    lines.append(f"Rows with selection_id populated: **{summary['selection_id_population_rate_percent']}%**")
    lines.append("")
    lines.append("## Failure reason breakdown")
    lines.append("")
    if failure_counts.empty:
        lines.append("No failure rows were produced.")
    else:
        for _, r in failure_counts.iterrows():
            lines.append(f"- {r['failure_reason']}: {int(r['rows'])} rows")
    lines.append("")
    lines.append("## Operational meaning")
    lines.append("")
    lines.append("This phase does not change P&L, does not place orders, and does not alter the scanner. It exposes why race outcome truth is missing and creates a research-only queue for later reconciliation.")
    lines.append("")
    lines.append("Until winner resolution improves, economic conclusions should continue to separate resolved P&L from unresolved conservative P&L.")
    return "\n".join(lines)


def run_once(project_root: Path = Path(".")) -> Dict[str, Any]:
    project_root = project_root.resolve()
    out_dir = project_root / OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    now = utc_now()

    loaded: Dict[str, Tuple[Optional[Path], pd.DataFrame]] = {}
    for stage, paths in STAGE_SOURCES.items():
        abs_paths = [project_root / p for p in paths]
        path, df = first_existing(abs_paths)
        rel_path = path.relative_to(project_root) if path else None
        loaded[stage] = (rel_path, df)

    candidate_df = loaded["candidate_source"][1]
    live_df = loaded["live_shadow_ledger"][1]
    settle_df = loaded["settlement_tracker"][1]
    prospective_df = loaded["prospective_governed_ledger"][1]

    audit_rows: List[Dict[str, Any]] = []
    for stage, (path, df) in loaded.items():
        audit_rows.extend(stage_field_audit(stage, path, df))
    audit_df = pd.DataFrame(audit_rows)

    feed = result_feed_status()
    queue_df = build_pending_queue(live_df, prospective_df, now, feed["result_feed_available"])
    identity_df = identity_continuity(live_df, settle_df, prospective_df, candidate_df)

    if queue_df.empty:
        failure_counts = pd.DataFrame(columns=["failure_reason", "rows", "unresolved_conservative_pnl"])
    else:
        failure_counts = queue_df.groupby("failure_reason", dropna=False).agg(
            rows=("trade_id", "count"),
            unresolved_conservative_pnl=("realistic_pnl", "sum"),
        ).reset_index()

    attempts_rows = []
    if not queue_df.empty:
        for _, r in queue_df.iterrows():
            attempts_rows.append({
                "generated_utc": iso(now),
                "trade_id": r.get("trade_id"),
                "market_id": r.get("market_id"),
                "selection_id": r.get("selection_id"),
                "attempt_status": "NOT_ATTEMPTED_RESULT_FEED_MISSING" if r.get("failure_reason") == "RESULT_FEED_NOT_AVAILABLE" else "NOT_ATTEMPTED_DIAGNOSTIC_ONLY",
                "failure_reason": r.get("failure_reason"),
                "plain_english": r.get("plain_english"),
            })
    attempts_df = pd.DataFrame(attempts_rows)

    pending_rows = int(len(queue_df))
    blocked_missing_ids = 0
    blocked_missing_feed = 0
    too_early = 0
    market_pop = 0.0
    selection_pop = 0.0
    if pending_rows:
        blocked_missing_ids = int(queue_df["failure_reason"].isin(["MISSING_MARKET_ID", "MISSING_SELECTION_ID", "MISSING_START_TIME", "TRADE_ID_NOT_PERSISTED"]).sum())
        blocked_missing_feed = int((queue_df["failure_reason"] == "RESULT_FEED_NOT_AVAILABLE").sum())
        too_early = int((queue_df["failure_reason"] == "RESULT_LOOKUP_TOO_EARLY").sum())
        market_pop = round(queue_df["market_id"].apply(present_value).sum() / pending_rows * 100.0, 2)
        selection_pop = round(queue_df["selection_id"].apply(present_value).sum() / pending_rows * 100.0, 2)

    summary: Dict[str, Any] = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": iso(now),
        "mode": "RESEARCH_ONLY_SETTLEMENT_DIAGNOSTIC",
        "safe_delay_minutes": SAFE_DELAY_MINUTES,
        "sources": {stage: str(path) if path else "MISSING" for stage, (path, _) in loaded.items()},
        "source_rows": {stage: int(len(df)) for stage, (_, df) in loaded.items()},
        "result_feed_available": feed["result_feed_available"],
        "available_result_feeds": feed["available_feeds"],
        "supported_future_result_inputs": feed["supported_future_inputs"],
        "pending_queue_rows": pending_rows,
        "blocked_by_missing_identifiers": blocked_missing_ids,
        "blocked_by_missing_result_feed": blocked_missing_feed,
        "too_early_rows": too_early,
        "market_id_population_rate_percent": market_pop,
        "selection_id_population_rate_percent": selection_pop,
        "identity_rows_audited": int(len(identity_df)),
        "identity_rows_with_failures": int((identity_df["identity_failure_count"] > 0).sum()) if not identity_df.empty else 0,
        "plain_english_verdict": "Result truth is missing. Settlement identifiers are audited and unresolved rows are queued for future reconciliation without inventing winners.",
        "outputs": {
            "pending_settlement_queue": str(OUTPUT_DIR / "pending_settlement_queue_v19_2.csv"),
            "settlement_identity_audit": str(OUTPUT_DIR / "settlement_identity_audit_v19_2.csv"),
            "settlement_resolution_attempts": str(OUTPUT_DIR / "settlement_resolution_attempts_v19_2.csv"),
            "settlement_failure_reasons": str(OUTPUT_DIR / "settlement_failure_reasons_v19_2.csv"),
            "settlement_resolution_summary": str(OUTPUT_DIR / "settlement_resolution_summary_v19_2.json"),
            "settlement_plain_english_report": str(OUTPUT_DIR / "settlement_plain_english_report_v19_2.md"),
        },
        "safety": {
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_strategy_config": False,
            "modifies_db_schema": False,
            "writes_production_trade_tables": False,
            "writes_only": str(OUTPUT_DIR),
            "research_only": True,
        },
    }

    audit_df.to_csv(out_dir / "settlement_chain_field_audit_v19_2.csv", index=False)
    identity_df.to_csv(out_dir / "settlement_identity_audit_v19_2.csv", index=False)
    queue_df.to_csv(out_dir / "pending_settlement_queue_v19_2.csv", index=False)
    attempts_df.to_csv(out_dir / "settlement_resolution_attempts_v19_2.csv", index=False)
    failure_counts.to_csv(out_dir / "settlement_failure_reasons_v19_2.csv", index=False)
    (out_dir / "settlement_resolution_summary_v19_2.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out_dir / "settlement_plain_english_report_v19_2.md").write_text(write_plain_english(summary, failure_counts), encoding="utf-8")

    return summary


if __name__ == "__main__":
    print(json.dumps(run_once(), indent=2))
