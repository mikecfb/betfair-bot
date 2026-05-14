from __future__ import annotations

"""
v16.5 Race Radar + Adaptive Region Intelligence
Research-only dashboard intelligence.

This module does NOT call Betfair.
It reads the local SQLite snapshot/candidate database and existing hotlist outputs
to make the scanner visible: upcoming races, runner counts, watched runners,
near-misses, candidates and region scan tier.
"""

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
EXPORTS = ROOT / "Exports"
EXPORTS.mkdir(parents=True, exist_ok=True)
DB_PATH = ROOT / "betfair_trading_lab.db"

RADAR_CSV = EXPORTS / "race_radar_v16_5.csv"
RADAR_JSON = EXPORTS / "race_radar_status_v16_5.json"

REGION_TIERS = {
    "UK_IE": {"tier": "TIER_1", "mode": "ACTIVE", "paper": "ENABLED", "cadence": "adaptive"},
    "AUS": {"tier": "TIER_1", "mode": "COLLECTION", "paper": "OFF", "cadence": "adaptive"},
    "FR": {"tier": "TIER_2", "mode": "RESEARCH", "paper": "OFF", "cadence": "low_frequency_unless_hot"},
    "UNKNOWN": {"tier": "UNKNOWN", "mode": "OBSERVE", "paper": "OFF", "cadence": "normal"},
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _connect() -> sqlite3.Connection | None:
    if not DB_PATH.exists():
        return None
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


def _table_exists(conn: sqlite3.Connection, table: str) -> bool:
    return conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def _read_table(conn: sqlite3.Connection, table: str) -> pd.DataFrame:
    if not _table_exists(conn, table):
        return pd.DataFrame()
    try:
        return pd.read_sql_query(f"SELECT * FROM {table}", conn)
    except Exception:
        return pd.DataFrame()


def _safe_dt(series: pd.Series) -> pd.Series:
    return pd.to_datetime(series, errors="coerce", utc=True)


def _safe_num(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _region_meta(region: Any) -> Dict[str, str]:
    key = str(region or "UNKNOWN").upper()
    return REGION_TIERS.get(key, REGION_TIERS["UNKNOWN"])


def _hotlist_by_market() -> pd.DataFrame:
    """Best-effort integration with the v16.3 hotlist module."""
    try:
        from Engines.hotlist_scanner_intelligence_v16_3 import build_hotlist_summary
        data = build_hotlist_summary()
        hot = data.get("hotlist", pd.DataFrame())
        memory = data.get("memory", pd.DataFrame())
        frames = []
        for label, df in [("hotlist", hot), ("memory", memory)]:
            if isinstance(df, pd.DataFrame) and not df.empty and "market_id" in df.columns:
                temp = df.copy()
                temp["radar_source"] = label
                frames.append(temp)
        if not frames:
            return pd.DataFrame()
        all_rows = pd.concat(frames, ignore_index=True)
        if "watch_tier" not in all_rows.columns:
            all_rows["watch_tier"] = ""
        if "watch_score" not in all_rows.columns:
            all_rows["watch_score"] = 0
        all_rows["watch_score"] = pd.to_numeric(all_rows["watch_score"], errors="coerce").fillna(0)
        grouped = all_rows.groupby("market_id", dropna=False).agg(
            watched_runners=("selection_id", "nunique"),
            hotlist_rows=("market_id", "count"),
            max_watch_score=("watch_score", "max"),
            candidate_ready=("watch_tier", lambda s: int((s.astype(str).str.upper().str.contains("CANDIDATE|READY")).sum())),
        ).reset_index()
        return grouped
    except Exception:
        return pd.DataFrame()


def build_race_radar(limit: int = 18) -> Dict[str, Any]:
    conn = _connect()
    if conn is None:
        payload = {
            "generated_utc": utc_now(),
            "finding": "Database not found. Scanner must run before Race Radar can populate.",
            "rows": [],
            "summary": {"races": 0, "watched_runners": 0, "candidate_ready": 0},
        }
        RADAR_JSON.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        pd.DataFrame().to_csv(RADAR_CSV, index=False)
        return payload

    try:
        snaps = _read_table(conn, "price_snapshots")
        candidates = _read_table(conn, "candidates")
    finally:
        conn.close()

    if snaps.empty:
        payload = {
            "generated_utc": utc_now(),
            "finding": "No snapshots found yet. Scanner is alive only after price_snapshots are saved.",
            "rows": [],
            "summary": {"races": 0, "watched_runners": 0, "candidate_ready": 0},
        }
        RADAR_JSON.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
        pd.DataFrame().to_csv(RADAR_CSV, index=False)
        return payload

    snaps = snaps.copy()
    for col in ["scan_time_utc", "start_time_utc"]:
        if col in snaps.columns:
            snaps[col] = _safe_dt(snaps[col])
    for col in ["minutes_to_start", "selection_id", "total_matched", "spread_ticks", "best_back", "best_lay"]:
        if col in snaps.columns:
            snaps[col] = _safe_num(snaps[col])

    latest_scan = snaps["scan_time_utc"].max() if "scan_time_utc" in snaps.columns else pd.NaT
    if pd.notna(latest_scan):
        recent = snaps[snaps["scan_time_utc"] >= latest_scan - pd.Timedelta(minutes=20)].copy()
    else:
        recent = snaps.copy()

    if recent.empty:
        recent = snaps.tail(1000).copy()

    hot_by_market = _hotlist_by_market()

    if not candidates.empty:
        candidates = candidates.copy()
        if "scan_time_utc" in candidates.columns:
            candidates["scan_time_utc"] = _safe_dt(candidates["scan_time_utc"])
            if pd.notna(latest_scan):
                candidates = candidates[candidates["scan_time_utc"] >= latest_scan - pd.Timedelta(minutes=60)]
        cand_by_market = candidates.groupby("market_id", dropna=False).agg(
            candidates=("selection_id", "nunique"),
            avg_edge_score=("edge_score", "mean"),
        ).reset_index()
    else:
        cand_by_market = pd.DataFrame(columns=["market_id", "candidates", "avg_edge_score"])

    group_cols = ["market_id"]
    grouped_rows: List[Dict[str, Any]] = []
    now = pd.Timestamp.now(tz="UTC")

    for market_id, g in recent.groupby(group_cols, dropna=False):
        g = g.copy()
        start_time = g["start_time_utc"].dropna().min() if "start_time_utc" in g.columns else pd.NaT
        mins_to_start = None
        if pd.notna(start_time):
            mins_to_start = round((start_time - now).total_seconds() / 60, 1)
        elif "minutes_to_start" in g.columns:
            mins_to_start = round(float(g["minutes_to_start"].dropna().median()), 1) if not g["minutes_to_start"].dropna().empty else None

        event_name = str(g["event_name"].dropna().iloc[-1]) if "event_name" in g.columns and not g["event_name"].dropna().empty else ""
        market_name = str(g["market_name"].dropna().iloc[-1]) if "market_name" in g.columns and not g["market_name"].dropna().empty else ""
        region = str(g["market_region"].dropna().iloc[-1]) if "market_region" in g.columns and not g["market_region"].dropna().empty else "UNKNOWN"
        country = str(g["market_country"].dropna().iloc[-1]) if "market_country" in g.columns and not g["market_country"].dropna().empty else ""

        runners = int(g["selection_id"].nunique()) if "selection_id" in g.columns else int(len(g))
        avg_liq = round(float(pd.to_numeric(g.get("total_matched", pd.Series(dtype=float)), errors="coerce").mean()), 1) if "total_matched" in g.columns else 0.0
        avg_spread = round(float(pd.to_numeric(g.get("spread_ticks", pd.Series(dtype=float)), errors="coerce").mean()), 2) if "spread_ticks" in g.columns else 0.0

        meta = _region_meta(region)
        grouped_rows.append({
            "market_id": market_id,
            "start_time_utc": start_time.isoformat() if pd.notna(start_time) else "",
            "minutes_to_start": mins_to_start,
            "event_name": event_name,
            "market_name": market_name,
            "market_country": country,
            "market_region": region,
            "region_tier": meta["tier"],
            "region_mode": meta["mode"],
            "paper_mode": meta["paper"],
            "scan_cadence": meta["cadence"],
            "runners": runners,
            "avg_total_matched": avg_liq,
            "avg_spread_ticks": avg_spread,
        })

    radar = pd.DataFrame(grouped_rows)

    if not radar.empty and not hot_by_market.empty and "market_id" in hot_by_market.columns:
        radar = radar.merge(hot_by_market, on="market_id", how="left")
    else:
        radar["watched_runners"] = 0
        radar["hotlist_rows"] = 0
        radar["max_watch_score"] = 0
        radar["candidate_ready"] = 0

    if not radar.empty and not cand_by_market.empty:
        radar = radar.merge(cand_by_market, on="market_id", how="left")
    else:
        radar["candidates"] = 0
        radar["avg_edge_score"] = 0

    for col in ["watched_runners", "hotlist_rows", "candidate_ready", "candidates"]:
        radar[col] = pd.to_numeric(radar.get(col, 0), errors="coerce").fillna(0).astype(int)
    for col in ["max_watch_score", "avg_edge_score"]:
        radar[col] = pd.to_numeric(radar.get(col, 0), errors="coerce").fillna(0).round(1)

    if "minutes_to_start" in radar.columns:
        radar["_sort_mins"] = pd.to_numeric(radar["minutes_to_start"], errors="coerce").fillna(999999)
        # active upcoming races first, then overdue/recent, then unknowns
        radar["_sort_group"] = radar["_sort_mins"].apply(lambda x: 0 if x >= -10 else 1)
        radar = radar.sort_values(["_sort_group", "_sort_mins"], ascending=[True, True]).drop(columns=["_sort_group"])
    radar = radar.head(limit).copy()

    def _why(row):
        if int(row.get("candidates", 0)) > 0:
            return "candidate survived scanner filters"
        if int(row.get("candidate_ready", 0)) > 0:
            return "hotlist candidate-ready runner exists"
        if int(row.get("watched_runners", 0)) > 0:
            return "near-miss/watchlist behaviour detected"
        if float(row.get("avg_total_matched", 0) or 0) < 500:
            return "low liquidity likely blocking candidates"
        if float(row.get("avg_spread_ticks", 0) or 0) > 6:
            return "wide spread likely blocking candidates"
        return "no qualifying momentum yet"

    if not radar.empty:
        radar["candidate_funnel_note"] = radar.apply(_why, axis=1)
        radar.to_csv(RADAR_CSV, index=False)

    rows = radar.drop(columns=["_sort_mins"], errors="ignore").to_dict(orient="records") if not radar.empty else []
    summary = {
        "races": int(len(rows)),
        "watched_runners": int(radar["watched_runners"].sum()) if not radar.empty else 0,
        "candidate_ready": int(radar["candidate_ready"].sum()) if not radar.empty else 0,
        "scanner_candidates": int(radar["candidates"].sum()) if not radar.empty else 0,
        "fr_races_visible": int((radar.get("market_region", pd.Series(dtype=str)).astype(str).str.upper() == "FR").sum()) if not radar.empty else 0,
        "latest_snapshot_utc": latest_scan.isoformat() if pd.notna(latest_scan) else "",
    }
    payload = {
        "generated_utc": utc_now(),
        "finding": "Race Radar built from local snapshots/hotlist data. No Betfair API calls are made by this module.",
        "summary": summary,
        "rows": rows,
    }
    RADAR_JSON.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    return payload


if __name__ == "__main__":
    print(json.dumps(build_race_radar(), indent=2, default=str))
