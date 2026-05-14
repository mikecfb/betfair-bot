from __future__ import annotations

"""
Betfair Research Platform v14.2
Regional Collection Mode

Purpose:
- Mine scanner snapshots for AUS near-miss research candidates.
- Store regional rejection analytics without enabling AUS paper trading.
- Export dashboard-friendly CSV summaries.

This file is research-only. It does not place bets, create paper trades, or alter the main
UK/IE candidate gate.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent if Path(__file__).resolve().parent.name.lower() == "engines" else Path.cwd()
DB_DEFAULT = ROOT / "betfair_trading_lab.db"
EXPORTS_DIR = ROOT / "Exports"
EXPORTS_DIR.mkdir(exist_ok=True)

RESEARCH_CANDIDATES_CSV = "regional_research_candidates.csv"
REJECTION_SUMMARY_CSV = "regional_rejection_summary.csv"
MARKET_QUALITY_SUMMARY_CSV = "regional_market_quality_summary.csv"
STATUS_JSON = "regional_collection_status_v14_2.json"

# Strict-ish baseline from the existing research_discovery profile. This is used only
# for comparison in the exported diagnostics, not to open trades.
STRICT_BASELINE = {
    "min_back_odds": 1.5,
    "max_back_odds": 30.0,
    "min_total_matched": 500.0,
    "min_back_size": 2.0,
    "min_lay_size": 2.0,
    "max_spread_ticks": 6,
    "min_minutes_to_start": 3.0,
    "max_minutes_to_start": 180.0,
    "momentum_required_ticks": 1.0,
}

# Relaxed AUS collection thresholds. These are intentionally broader and are for
# expectancy discovery only. The scanner's PAPER_TRADE_ENABLED_REGIONS remains UK_IE.
RELAXED_BY_REGION: Dict[str, Dict[str, float]] = {
    "AUS": {
        "min_back_odds": 1.3,
        "max_back_odds": 50.0,
        "min_total_matched": 50.0,
        "min_back_size": 0.5,
        "min_lay_size": 0.5,
        "max_spread_ticks": 14.0,
        "min_minutes_to_start": 2.0,
        "max_minutes_to_start": 900.0,
        "momentum_required_ticks": 0.0,
    },
    "UK_IE": {
        "min_back_odds": 1.5,
        "max_back_odds": 30.0,
        "min_total_matched": 500.0,
        "min_back_size": 2.0,
        "min_lay_size": 2.0,
        "max_spread_ticks": 6.0,
        "min_minutes_to_start": 3.0,
        "max_minutes_to_start": 180.0,
        "momentum_required_ticks": 1.0,
    },
    "UNKNOWN": {
        "min_back_odds": 1.3,
        "max_back_odds": 60.0,
        "min_total_matched": 25.0,
        "min_back_size": 0.5,
        "min_lay_size": 0.5,
        "max_spread_ticks": 18.0,
        "min_minutes_to_start": 2.0,
        "max_minutes_to_start": 900.0,
        "momentum_required_ticks": 0.0,
    },
}


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect(db_path: Path | str = DB_DEFAULT) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path), timeout=30, check_same_thread=False)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def ensure_schema(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS regional_research_candidates (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_utc TEXT NOT NULL,
            scan_time_utc TEXT NOT NULL,
            market_id TEXT NOT NULL,
            market_country TEXT,
            market_region TEXT,
            event_name TEXT,
            market_name TEXT,
            start_time_utc TEXT,
            minutes_to_start REAL,
            selection_id INTEGER NOT NULL,
            runner_name TEXT,
            best_back REAL,
            best_lay REAL,
            spread_ticks INTEGER,
            spread_percent REAL,
            back_size REAL,
            lay_size REAL,
            total_matched REAL,
            previous_best_back REAL,
            price_direction TEXT,
            momentum_ticks REAL,
            relaxed_pass INTEGER NOT NULL DEFAULT 0,
            strict_pass INTEGER NOT NULL DEFAULT 0,
            near_miss_score REAL,
            quality_band TEXT,
            primary_rejection TEXT,
            rejection_reasons_json TEXT,
            notes TEXT
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS regional_rejection_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_utc TEXT NOT NULL,
            scan_time_utc TEXT NOT NULL,
            market_region TEXT,
            market_country TEXT,
            market_id TEXT NOT NULL,
            selection_id INTEGER NOT NULL,
            reason TEXT NOT NULL,
            severity TEXT,
            value REAL,
            threshold REAL
        )
        """
    )
    conn.execute(
        """
        CREATE UNIQUE INDEX IF NOT EXISTS ux_regional_research_candidates_snapshot
        ON regional_research_candidates(scan_time_utc, market_id, selection_id)
        """
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_rrc_region_scan ON regional_research_candidates(market_region, scan_time_utc)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_rre_region_reason ON regional_rejection_events(market_region, reason)")
    conn.execute("""
        CREATE UNIQUE INDEX IF NOT EXISTS ux_regional_rejection_event
        ON regional_rejection_events(scan_time_utc, market_id, selection_id, reason)
        """)


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None or pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def get_previous_price(conn: sqlite3.Connection, scan_time: str, market_id: str, selection_id: int) -> Optional[float]:
    row = conn.execute(
        """
        SELECT best_back
        FROM price_snapshots
        WHERE market_id = ? AND selection_id = ? AND best_back IS NOT NULL AND scan_time_utc < ?
        ORDER BY scan_time_utc DESC
        LIMIT 1
        """,
        (market_id, selection_id, scan_time),
    ).fetchone()
    return safe_float(row[0]) if row and row[0] is not None else None


def get_momentum(conn: sqlite3.Connection, scan_time: str, market_id: str, selection_id: int, current: float) -> float:
    rows = conn.execute(
        """
        SELECT best_back
        FROM price_snapshots
        WHERE market_id = ? AND selection_id = ? AND best_back IS NOT NULL AND scan_time_utc <= ?
        ORDER BY scan_time_utc DESC
        LIMIT 3
        """,
        (market_id, selection_id, scan_time),
    ).fetchall()
    vals = [safe_float(r[0]) for r in rows if r[0] is not None]
    if len(vals) < 2:
        return 0.0
    # Simple directional proxy. Positive means shortening. Tick-perfect calculation stays in scanner.
    oldest = vals[-1]
    if oldest <= 0 or current <= 0:
        return 0.0
    if current < oldest:
        return 1.0
    if current > oldest:
        return -1.0
    return 0.0


def direction(previous: Optional[float], current: float) -> str:
    if previous is None:
        return "new"
    if current < previous:
        return "shortening"
    if current > previous:
        return "drifting"
    return "flat"


def evaluate(row: Dict[str, Any], thresholds: Dict[str, float]) -> Tuple[bool, List[Dict[str, Any]]]:
    reasons: List[Dict[str, Any]] = []

    best_back = safe_float(row.get("best_back"))
    best_lay = safe_float(row.get("best_lay"))
    total_matched = safe_float(row.get("total_matched"))
    back_size = safe_float(row.get("back_size"))
    lay_size = safe_float(row.get("lay_size"))
    spread_ticks = safe_float(row.get("spread_ticks"), 999.0)
    minutes = safe_float(row.get("minutes_to_start"))
    mom = safe_float(row.get("momentum_ticks"))
    price_dir = str(row.get("price_direction") or "unknown")

    def add(reason: str, value: float, threshold: float, severity: str = "medium") -> None:
        reasons.append({"reason": reason, "value": value, "threshold": threshold, "severity": severity})

    if not (thresholds["min_back_odds"] <= best_back <= thresholds["max_back_odds"]):
        add("odds_outside_band", best_back, thresholds["max_back_odds"], "medium")
    if total_matched < thresholds["min_total_matched"]:
        add("low_market_liquidity", total_matched, thresholds["min_total_matched"], "high")
    if back_size < thresholds["min_back_size"]:
        add("low_back_liquidity", back_size, thresholds["min_back_size"], "medium")
    if lay_size < thresholds["min_lay_size"]:
        add("low_lay_liquidity", lay_size, thresholds["min_lay_size"], "medium")
    if spread_ticks > thresholds["max_spread_ticks"]:
        add("spread_too_wide", spread_ticks, thresholds["max_spread_ticks"], "high")
    if minutes < thresholds["min_minutes_to_start"]:
        add("too_close_to_off", minutes, thresholds["min_minutes_to_start"], "medium")
    if minutes > thresholds["max_minutes_to_start"]:
        add("too_early_for_trade", minutes, thresholds["max_minutes_to_start"], "low")
    if thresholds.get("momentum_required_ticks", 0.0) > 0 and price_dir != "shortening":
        add("not_shortening", 0.0, 1.0, "medium")
    if mom < thresholds.get("momentum_required_ticks", 0.0):
        add("weak_momentum", mom, thresholds.get("momentum_required_ticks", 0.0), "low")

    return len(reasons) == 0, reasons


def quality_score(row: Dict[str, Any], strict_reasons: List[Dict[str, Any]], relaxed_pass: bool) -> Tuple[float, str]:
    score = 0.0
    total = safe_float(row.get("total_matched"))
    spread = safe_float(row.get("spread_ticks"), 999)
    back_size = safe_float(row.get("back_size"))
    lay_size = safe_float(row.get("lay_size"))
    mom = safe_float(row.get("momentum_ticks"))
    d = str(row.get("price_direction") or "unknown")

    score += min(total / 1000.0, 25.0)
    score += max(0.0, 25.0 - min(spread, 25.0))
    score += min(back_size / 4.0, 15.0)
    score += min(lay_size / 4.0, 15.0)
    score += 12.0 if d == "shortening" else 6.0 if d in {"flat", "new"} else 0.0
    score += 8.0 if mom > 0 else 0.0
    score -= min(len(strict_reasons) * 5.0, 25.0)
    if relaxed_pass:
        score += 10.0
    score = round(max(0.0, min(100.0, score)), 1)

    if score >= 70:
        band = "AUS_RESEARCH_STRONG"
    elif score >= 45:
        band = "AUS_RESEARCH_WATCH"
    elif relaxed_pass:
        band = "AUS_RESEARCH_WEAK"
    else:
        band = "REJECTED_COLLECTION_BASELINE"
    return score, band


def snapshot_rows(conn: sqlite3.Connection, scan_time_utc: Optional[str]) -> pd.DataFrame:
    if not table_exists(conn, "price_snapshots"):
        return pd.DataFrame()
    if not scan_time_utc:
        row = conn.execute("SELECT MAX(scan_time_utc) FROM price_snapshots").fetchone()
        scan_time_utc = row[0] if row and row[0] else None
    if not scan_time_utc:
        return pd.DataFrame()
    return pd.read_sql_query(
        "SELECT * FROM price_snapshots WHERE scan_time_utc = ? ORDER BY id ASC",
        conn,
        params=(scan_time_utc,),
    )


def write_exports(conn: sqlite3.Connection) -> Dict[str, Any]:
    candidates = pd.read_sql_query(
        """
        SELECT * FROM regional_research_candidates
        ORDER BY scan_time_utc DESC, near_miss_score DESC
        LIMIT 20000
        """,
        conn,
    )
    rejections = pd.read_sql_query(
        """
        SELECT market_region, market_country, reason, severity, COUNT(*) AS rejection_count,
               ROUND(AVG(value), 2) AS avg_value, ROUND(AVG(threshold), 2) AS avg_threshold
        FROM regional_rejection_events
        GROUP BY market_region, market_country, reason, severity
        ORDER BY market_region, rejection_count DESC
        """,
        conn,
    )

    quality = pd.DataFrame()
    if not candidates.empty:
        quality = (
            candidates.assign(
                relaxed_pass_num=pd.to_numeric(candidates["relaxed_pass"], errors="coerce").fillna(0),
                strict_pass_num=pd.to_numeric(candidates["strict_pass"], errors="coerce").fillna(0),
                near_miss_score_num=pd.to_numeric(candidates["near_miss_score"], errors="coerce").fillna(0),
                total_matched_num=pd.to_numeric(candidates["total_matched"], errors="coerce").fillna(0),
                spread_ticks_num=pd.to_numeric(candidates["spread_ticks"], errors="coerce").fillna(0),
            )
            .groupby(["market_region", "market_country", "quality_band"], dropna=False)
            .agg(
                rows=("id", "count"),
                relaxed_survivors=("relaxed_pass_num", "sum"),
                strict_survivors=("strict_pass_num", "sum"),
                avg_near_miss_score=("near_miss_score_num", "mean"),
                avg_total_matched=("total_matched_num", "mean"),
                avg_spread_ticks=("spread_ticks_num", "mean"),
            )
            .reset_index()
        )
        quality["relaxed_survival_rate"] = (quality["relaxed_survivors"] / quality["rows"] * 100).round(1)
        quality["strict_survival_rate"] = (quality["strict_survivors"] / quality["rows"] * 100).round(1)
        for col in ["avg_near_miss_score", "avg_total_matched", "avg_spread_ticks"]:
            quality[col] = pd.to_numeric(quality[col], errors="coerce").round(2)

    for name, df in [
        (RESEARCH_CANDIDATES_CSV, candidates),
        (REJECTION_SUMMARY_CSV, rejections),
        (MARKET_QUALITY_SUMMARY_CSV, quality),
    ]:
        df.to_csv(ROOT / name, index=False)
        df.to_csv(EXPORTS_DIR / name, index=False)

    status = {
        "generated_utc": now_utc(),
        "research_candidates_rows": int(len(candidates)),
        "rejection_summary_rows": int(len(rejections)),
        "market_quality_rows": int(len(quality)),
        "aus_paper_trading_enabled": False,
        "mode": "regional_collection_only",
        "outputs": [RESEARCH_CANDIDATES_CSV, REJECTION_SUMMARY_CSV, MARKET_QUALITY_SUMMARY_CSV],
    }
    (ROOT / STATUS_JSON).write_text(json.dumps(status, indent=2), encoding="utf-8")
    (EXPORTS_DIR / STATUS_JSON).write_text(json.dumps(status, indent=2), encoding="utf-8")
    return status


def build_regional_collection_outputs(db_path: Path | str = DB_DEFAULT, scan_time_utc: Optional[str] = None) -> Dict[str, Any]:
    conn = connect(db_path)
    try:
        ensure_schema(conn)
        df = snapshot_rows(conn, scan_time_utc)
        inserted = 0
        rejection_events = 0
        created = now_utc()

        for raw in df.to_dict(orient="records"):
            region = str(raw.get("market_region") or "UNKNOWN")
            thresholds = RELAXED_BY_REGION.get(region, RELAXED_BY_REGION["UNKNOWN"])
            best_back = safe_float(raw.get("best_back"))
            best_lay = safe_float(raw.get("best_lay"))
            spread_percent = round(((best_lay - best_back) / best_back) * 100, 2) if best_back else 999.0
            previous = get_previous_price(conn, str(raw.get("scan_time_utc")), str(raw.get("market_id")), int(raw.get("selection_id")))
            price_dir = direction(previous, best_back)
            mom = get_momentum(conn, str(raw.get("scan_time_utc")), str(raw.get("market_id")), int(raw.get("selection_id")), best_back)

            enriched = dict(raw)
            enriched.update({
                "spread_percent": spread_percent,
                "previous_best_back": previous,
                "price_direction": price_dir,
                "momentum_ticks": mom,
            })
            relaxed_pass, relaxed_reasons = evaluate(enriched, thresholds)
            strict_pass, strict_reasons = evaluate(enriched, STRICT_BASELINE)
            score, band = quality_score(enriched, strict_reasons, relaxed_pass)
            all_reasons = strict_reasons if strict_reasons else relaxed_reasons
            primary = all_reasons[0]["reason"] if all_reasons else "survived_strict_baseline"

            conn.execute(
                """
                INSERT OR IGNORE INTO regional_research_candidates (
                    created_utc, scan_time_utc, market_id, market_country, market_region,
                    event_name, market_name, start_time_utc, minutes_to_start, selection_id,
                    runner_name, best_back, best_lay, spread_ticks, spread_percent,
                    back_size, lay_size, total_matched, previous_best_back, price_direction,
                    momentum_ticks, relaxed_pass, strict_pass, near_miss_score, quality_band,
                    primary_rejection, rejection_reasons_json, notes
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created,
                    enriched.get("scan_time_utc"), enriched.get("market_id"), enriched.get("market_country"), region,
                    enriched.get("event_name"), enriched.get("market_name"), enriched.get("start_time_utc"), enriched.get("minutes_to_start"), enriched.get("selection_id"),
                    enriched.get("runner_name"), enriched.get("best_back"), enriched.get("best_lay"), enriched.get("spread_ticks"), spread_percent,
                    enriched.get("back_size"), enriched.get("lay_size"), enriched.get("total_matched"), previous, price_dir,
                    mom, 1 if relaxed_pass else 0, 1 if strict_pass else 0, score, band,
                    primary, json.dumps(all_reasons), "v14.2 regional collection mode; paper trading disabled for AUS",
                ),
            )
            if conn.total_changes:
                inserted += 1

            for reason in all_reasons:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO regional_rejection_events (
                        created_utc, scan_time_utc, market_region, market_country, market_id,
                        selection_id, reason, severity, value, threshold
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        created, enriched.get("scan_time_utc"), region, enriched.get("market_country"), enriched.get("market_id"),
                        enriched.get("selection_id"), reason.get("reason"), reason.get("severity"), reason.get("value"), reason.get("threshold"),
                    ),
                )
                rejection_events += 1

        conn.commit()
        status = write_exports(conn)
        status.update({"processed_snapshots": int(len(df)), "new_candidate_rows_attempted": int(inserted), "new_rejection_events": int(rejection_events)})
        return status
    finally:
        conn.close()


def main() -> None:
    status = build_regional_collection_outputs()
    print(json.dumps(status, indent=2))


if __name__ == "__main__":
    main()
