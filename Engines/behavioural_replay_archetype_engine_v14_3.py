from __future__ import annotations

"""
Betfair Research Platform v14.3
UK/IE Behavioural Replay & Archetype Intelligence

Purpose:
- Research-only post-signal replay engine.
- No live exchange execution.
- No paper trading creation.
- Analyses what happened after UK/IE candidates fired.
- Classifies behavioural archetypes, time windows, and market regimes.

Outputs at project root:
- behavioural_archetype_replay_detail_v14_3.csv
- behavioural_archetype_replay_summary_v14_3.csv
- behavioural_archetype_time_window_summary_v14_3.csv
- behavioural_market_regime_summary_v14_3.csv
- behavioural_archetype_recommendations_v14_3.json
"""

import argparse
import json
import math
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DB_PATH = PROJECT_ROOT / "betfair_trading_lab.db"

DETAIL_CSV = PROJECT_ROOT / "behavioural_archetype_replay_detail_v14_3.csv"
SUMMARY_CSV = PROJECT_ROOT / "behavioural_archetype_replay_summary_v14_3.csv"
TIME_WINDOW_CSV = PROJECT_ROOT / "behavioural_archetype_time_window_summary_v14_3.csv"
REGIME_CSV = PROJECT_ROOT / "behavioural_market_regime_summary_v14_3.csv"
RECOMMENDATIONS_JSON = PROJECT_ROOT / "behavioural_archetype_recommendations_v14_3.json"

TICKS = [
    *[round(x * 0.01, 2) for x in range(101, 200)],
    *[round(x * 0.02, 2) for x in range(100, 150)],
    *[round(x * 0.05, 2) for x in range(60, 100)],
    *[round(x * 0.1, 2) for x in range(40, 60)],
    *[round(x * 0.2, 2) for x in range(30, 40)],
    *[round(x * 0.5, 2) for x in range(12, 20)],
    *[round(float(x), 2) for x in range(10, 20)],
    *[round(float(x * 2), 2) for x in range(10, 15)],
    *[round(float(x * 5), 2) for x in range(6, 11)],
    *[round(float(x * 10), 2) for x in range(5, 11)],
    *[round(float(x * 100), 2) for x in range(2, 11)],
]
TICKS = sorted(set(TICKS))


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect_db(path: Path = DB_PATH) -> sqlite3.Connection:
    con = sqlite3.connect(path, timeout=30)
    con.row_factory = sqlite3.Row
    try:
        con.execute("PRAGMA busy_timeout = 30000")
        con.execute("PRAGMA journal_mode = WAL")
    except Exception:
        pass
    return con



def ensure_replay_indexes(con: sqlite3.Connection) -> None:
    """Additive, schema-safe indexes for replay speed. No data changes."""
    try:
        con.execute("CREATE INDEX IF NOT EXISTS idx_v143_snap_market_sel_time ON price_snapshots(market_id, selection_id, scan_time_utc)")
        con.execute("CREATE INDEX IF NOT EXISTS idx_v143_candidates_region_time ON candidates(market_region, market_country, scan_time_utc)")
        con.commit()
    except Exception:
        # If the scanner has the DB briefly locked, the engine can still run, just slower.
        pass

def table_exists(con: sqlite3.Connection, table: str) -> bool:
    row = con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    return row is not None


def get_columns(con: sqlite3.Connection, table: str) -> List[str]:
    return [r[1] for r in con.execute(f"PRAGMA table_info({table})").fetchall()]


def nearest_tick_index(price: Any) -> Optional[int]:
    try:
        p = float(price)
    except Exception:
        return None
    if not math.isfinite(p) or p <= 0:
        return None
    return min(range(len(TICKS)), key=lambda i: abs(TICKS[i] - p))


def ticks_between(from_price: Any, to_price: Any) -> Optional[int]:
    """Positive value means to_price is higher odds than from_price."""
    a = nearest_tick_index(from_price)
    b = nearest_tick_index(to_price)
    if a is None or b is None:
        return None
    return b - a


def safe_float(value: Any, default: Optional[float] = None) -> Optional[float]:
    try:
        f = float(value)
        if math.isfinite(f):
            return f
    except Exception:
        pass
    return default


def safe_div(a: float, b: float) -> Optional[float]:
    try:
        if b == 0:
            return None
        return a / b
    except Exception:
        return None


def time_window(minutes_to_start: Any) -> str:
    m = safe_float(minutes_to_start)
    if m is None:
        return "unknown"
    if m <= 2:
        return "0-2m"
    if m <= 5:
        return "2-5m"
    if m <= 10:
        return "5-10m"
    if m <= 20:
        return "10-20m"
    if m <= 40:
        return "20-40m"
    if m <= 60:
        return "40-60m"
    return "60m+"


def candidate_query(con: sqlite3.Connection, region: str, limit: int) -> pd.DataFrame:
    if not table_exists(con, "candidates"):
        return pd.DataFrame()
    cols = set(get_columns(con, "candidates"))
    region_filter = ""
    params: List[Any] = []
    if "market_region" in cols:
        region_filter = "WHERE COALESCE(market_region, 'UNKNOWN') IN (?, ?)"
        params.extend([region, "UK_IE_CORE" if region == "UK_IE" else region])
    elif "market_country" in cols and region == "UK_IE":
        region_filter = "WHERE COALESCE(market_country, '') IN ('GB','IE')"
    elif "market_country" in cols and region == "AUS":
        region_filter = "WHERE COALESCE(market_country, '') = 'AU'"

    q = f"""
        SELECT *
        FROM candidates
        {region_filter}
        ORDER BY datetime(scan_time_utc) DESC, id DESC
        LIMIT ?
    """
    params.append(limit)
    return pd.read_sql_query(q, con, params=params)


def load_snapshots_for_candidate(con: sqlite3.Connection, market_id: str, selection_id: int, scan_time: str, start_time: Optional[str]) -> Tuple[pd.DataFrame, pd.DataFrame]:
    if not table_exists(con, "price_snapshots"):
        return pd.DataFrame(), pd.DataFrame()
    pre_q = """
        SELECT scan_time_utc, minutes_to_start, best_back, best_lay, spread_ticks,
               back_size, lay_size, total_matched, traded_volume_at_entry
        FROM price_snapshots
        WHERE market_id=? AND selection_id=? AND datetime(scan_time_utc) <= datetime(?)
        ORDER BY datetime(scan_time_utc) DESC
        LIMIT 12
    """
    pre = pd.read_sql_query(pre_q, con, params=[market_id, selection_id, scan_time])
    if start_time:
        post_q = """
            SELECT scan_time_utc, minutes_to_start, best_back, best_lay, spread_ticks,
                   back_size, lay_size, total_matched, traded_volume_at_entry
            FROM price_snapshots
            WHERE market_id=? AND selection_id=?
              AND datetime(scan_time_utc) >= datetime(?)
              AND datetime(scan_time_utc) <= datetime(?)
            ORDER BY datetime(scan_time_utc) ASC
        """
        post = pd.read_sql_query(post_q, con, params=[market_id, selection_id, scan_time, start_time])
    else:
        post_q = """
            SELECT scan_time_utc, minutes_to_start, best_back, best_lay, spread_ticks,
                   back_size, lay_size, total_matched, traded_volume_at_entry
            FROM price_snapshots
            WHERE market_id=? AND selection_id=? AND datetime(scan_time_utc) >= datetime(?)
            ORDER BY datetime(scan_time_utc) ASC
            LIMIT 60
        """
        post = pd.read_sql_query(post_q, con, params=[market_id, selection_id, scan_time])
    return pre, post


def classify_market_regime(post: pd.DataFrame, candidate: pd.Series) -> str:
    if post.empty:
        return "NO_REPLAY_DATA"
    spread_med = safe_float(pd.to_numeric(post.get("spread_ticks"), errors="coerce").median(), 999) or 999
    lay_med = safe_float(pd.to_numeric(post.get("lay_size"), errors="coerce").median(), 0) or 0
    back_med = safe_float(pd.to_numeric(post.get("back_size"), errors="coerce").median(), 0) or 0
    matched_med = safe_float(pd.to_numeric(post.get("total_matched"), errors="coerce").median(), 0) or 0
    liquidity = max(back_med, lay_med)

    if spread_med <= 2 and liquidity >= 50 and matched_med >= 1000:
        return "HIGH_CONFIDENCE_STEAM_ENVIRONMENT"
    if spread_med <= 3 and liquidity >= 20:
        return "MOMENTUM_FRIENDLY_ENVIRONMENT"
    if spread_med >= 5 or liquidity < 10:
        return "CHAOTIC_LOW_SIGNAL_ENVIRONMENT"
    if matched_med >= 2000 and spread_med <= 4:
        return "LATE_SMART_MONEY_ENVIRONMENT"
    return "MIXED_SIGNAL_ENVIRONMENT"


def classify_archetype(candidate: pd.Series, pre: pd.DataFrame, post: pd.DataFrame, metrics: Dict[str, Any]) -> str:
    spread = safe_float(candidate.get("spread_ticks"), 999) or 999
    momentum = safe_float(candidate.get("momentum_ticks"), 0) or 0
    total_matched = safe_float(candidate.get("total_matched"), 0) or 0
    price_direction = str(candidate.get("price_direction", "")).upper()
    mfe = safe_float(metrics.get("mfe_ticks"), 0) or 0
    mae = safe_float(metrics.get("mae_ticks"), 0) or 0
    persistence = safe_float(metrics.get("persistence_score"), 0) or 0
    reached_target = bool(metrics.get("reached_target"))
    hit_stop = bool(metrics.get("hit_stop"))

    if post.empty:
        return "no_replay_data"
    if hit_stop and not reached_target:
        return "reversal_after_support"
    if "SHORT" in price_direction and mfe < 1:
        return "false_shortening"
    if reached_target and persistence >= 0.60 and spread <= 2 and total_matched >= 1000:
        return "clean_steam"
    if reached_target and persistence >= 0.40 and spread <= 4:
        return "noisy_steam"
    if mfe >= 2 and mae <= 2 and persistence >= 0.35:
        return "ladder_grind"
    if mfe >= 2 and mae >= 4:
        return "spoof_then_move"
    if mfe >= 1 and persistence < 0.25:
        return "weak_liquidity_drift"
    if mfe >= 3 and metrics.get("time_to_best_minutes") is not None and metrics.get("time_to_best_minutes") <= 3:
        return "late_market_confidence"
    return "unclassified_mixed_behaviour"


def replay_candidate(con: sqlite3.Connection, c: pd.Series) -> Dict[str, Any]:
    market_id = str(c.get("market_id"))
    selection_id = int(c.get("selection_id"))
    scan_time = str(c.get("scan_time_utc"))
    start_time = c.get("start_time_utc")
    start_time = str(start_time) if pd.notna(start_time) else None

    pre, post = load_snapshots_for_candidate(con, market_id, selection_id, scan_time, start_time)
    entry = safe_float(c.get("best_back"))
    target = safe_float(c.get("projected_exit_price"))
    stop = safe_float(c.get("stop_loss_price"))

    metrics: Dict[str, Any] = {
        "post_snapshot_count": int(len(post)),
        "pre_snapshot_count": int(len(pre)),
        "entry_price": entry,
        "target_exit_price": target,
        "stop_loss_price": stop,
        "mfe_ticks": None,
        "mae_ticks": None,
        "reached_target": False,
        "hit_stop": False,
        "time_to_target_minutes": None,
        "time_to_stop_minutes": None,
        "time_to_best_minutes": None,
        "closing_best_back": None,
        "closing_vs_entry_ticks": None,
        "persistence_score": None,
        "post_min_back": None,
        "post_max_back": None,
        "market_regime": "NO_REPLAY_DATA",
    }

    if entry is not None and not post.empty:
        post = post.copy()
        for col in ["best_back", "best_lay", "spread_ticks", "back_size", "lay_size", "total_matched"]:
            if col in post.columns:
                post[col] = pd.to_numeric(post[col], errors="coerce")
        post = post.dropna(subset=["best_back"])

    if entry is not None and not post.empty:
        min_back = safe_float(post["best_back"].min())
        max_back = safe_float(post["best_back"].max())
        close_back = safe_float(post.iloc[-1].get("best_back"))
        metrics["post_min_back"] = min_back
        metrics["post_max_back"] = max_back
        metrics["closing_best_back"] = close_back
        metrics["mfe_ticks"] = max(0, -(ticks_between(entry, min_back) or 0)) if min_back is not None else None
        metrics["mae_ticks"] = max(0, ticks_between(entry, max_back) or 0) if max_back is not None else None
        metrics["closing_vs_entry_ticks"] = ticks_between(entry, close_back) if close_back is not None else None

        if target is not None:
            target_rows = post[post["best_back"] <= target]
            metrics["reached_target"] = not target_rows.empty
            if not target_rows.empty:
                metrics["time_to_target_minutes"] = minutes_between(scan_time, str(target_rows.iloc[0]["scan_time_utc"]))
        if stop is not None:
            stop_rows = post[post["best_back"] >= stop]
            metrics["hit_stop"] = not stop_rows.empty
            if not stop_rows.empty:
                metrics["time_to_stop_minutes"] = minutes_between(scan_time, str(stop_rows.iloc[0]["scan_time_utc"]))
        best_rows = post[post["best_back"] == min_back]
        if not best_rows.empty:
            metrics["time_to_best_minutes"] = minutes_between(scan_time, str(best_rows.iloc[0]["scan_time_utc"]))

        one_tick_down = TICKS[max(0, (nearest_tick_index(entry) or 0) - 1)]
        metrics["persistence_score"] = round(float((post["best_back"] <= one_tick_down).mean()), 4)
        metrics["market_regime"] = classify_market_regime(post, c)

    archetype = classify_archetype(c, pre, post, metrics)
    row = {k: c.get(k) for k in c.index}
    row.update(metrics)
    row["behavioural_archetype"] = archetype
    row["time_window"] = time_window(c.get("minutes_to_start"))
    row["analysis_generated_utc"] = utc_now_iso()
    row["research_mode"] = "UK_IE_replay_only"
    row["execution_enabled"] = False
    return row


def minutes_between(a: str, b: str) -> Optional[float]:
    try:
        da = pd.to_datetime(a, utc=True)
        db = pd.to_datetime(b, utc=True)
        return round((db - da).total_seconds() / 60.0, 3)
    except Exception:
        return None


def summarise(detail: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, Dict[str, Any]]:
    if detail.empty:
        empty = pd.DataFrame()
        return empty, empty, empty, {"generated_utc": utc_now_iso(), "status": "no_detail_rows"}

    d = detail.copy()
    for col in ["mfe_ticks", "mae_ticks", "persistence_score", "post_snapshot_count", "minutes_to_start", "total_matched", "spread_ticks"]:
        if col in d.columns:
            d[col] = pd.to_numeric(d[col], errors="coerce")
    d["reached_target_int"] = d.get("reached_target", False).astype(bool).astype(int)
    d["hit_stop_int"] = d.get("hit_stop", False).astype(bool).astype(int)
    d["tradable_move_int"] = (d["mfe_ticks"].fillna(0) >= 2).astype(int)
    d["danger_move_int"] = (d["mae_ticks"].fillna(0) >= 3).astype(int)

    summary = d.groupby("behavioural_archetype", dropna=False).agg(
        rows=("behavioural_archetype", "size"),
        reached_target_rate=("reached_target_int", "mean"),
        hit_stop_rate=("hit_stop_int", "mean"),
        tradable_move_rate=("tradable_move_int", "mean"),
        danger_move_rate=("danger_move_int", "mean"),
        avg_mfe_ticks=("mfe_ticks", "mean"),
        avg_mae_ticks=("mae_ticks", "mean"),
        avg_persistence=("persistence_score", "mean"),
        avg_post_snapshots=("post_snapshot_count", "mean"),
    ).reset_index().sort_values(["tradable_move_rate", "avg_mfe_ticks", "rows"], ascending=[False, False, False])

    tw = d.groupby(["time_window", "behavioural_archetype"], dropna=False).agg(
        rows=("behavioural_archetype", "size"),
        reached_target_rate=("reached_target_int", "mean"),
        tradable_move_rate=("tradable_move_int", "mean"),
        avg_mfe_ticks=("mfe_ticks", "mean"),
        avg_mae_ticks=("mae_ticks", "mean"),
        avg_persistence=("persistence_score", "mean"),
    ).reset_index().sort_values(["time_window", "tradable_move_rate", "rows"], ascending=[True, False, False])

    regime = d.groupby(["market_regime", "behavioural_archetype"], dropna=False).agg(
        rows=("behavioural_archetype", "size"),
        reached_target_rate=("reached_target_int", "mean"),
        tradable_move_rate=("tradable_move_int", "mean"),
        avg_mfe_ticks=("mfe_ticks", "mean"),
        avg_mae_ticks=("mae_ticks", "mean"),
        avg_spread_ticks=("spread_ticks", "mean"),
        avg_total_matched=("total_matched", "mean"),
    ).reset_index().sort_values(["tradable_move_rate", "rows"], ascending=[False, False])

    recommendations = build_recommendations(summary, tw, regime, len(d))
    return summary, tw, regime, recommendations


def build_recommendations(summary: pd.DataFrame, tw: pd.DataFrame, regime: pd.DataFrame, n: int) -> Dict[str, Any]:
    top_archetypes = []
    avoid_archetypes = []
    if not summary.empty:
        viable = summary[(summary["rows"] >= 5) & (summary["tradable_move_rate"] >= 0.45)].head(8)
        weak = summary[(summary["rows"] >= 5) & (summary["danger_move_rate"] >= 0.45)].head(8)
        top_archetypes = viable.to_dict(orient="records")
        avoid_archetypes = weak.to_dict(orient="records")

    top_windows = []
    if not tw.empty:
        top_windows = tw[(tw["rows"] >= 5) & (tw["tradable_move_rate"] >= 0.45)].head(10).to_dict(orient="records")

    good_regimes = []
    if not regime.empty:
        good_regimes = regime[(regime["rows"] >= 5) & (regime["tradable_move_rate"] >= 0.45)].head(10).to_dict(orient="records")

    return {
        "generated_utc": utc_now_iso(),
        "version": "v14.3",
        "mode": "UK_IE_behavioural_replay_research_only",
        "execution_enabled": False,
        "rows_analysed": int(n),
        "interpretation": "Use these as research leads only. They do not prove profitability and they do not enable live betting.",
        "top_candidate_archetypes_for_further_research": top_archetypes,
        "avoid_or_downweight_archetypes_for_further_research": avoid_archetypes,
        "promising_time_window_archetype_pairs": top_windows,
        "promising_market_regime_archetype_pairs": good_regimes,
        "next_research_step": "Compare these replay patterns with realistic paper-trade fills and commission-adjusted outcomes before any execution research.",
    }


def run(region: str = "UK_IE", limit: int = 2000) -> Dict[str, Any]:
    if not DB_PATH.exists():
        raise FileNotFoundError(f"Database not found: {DB_PATH}")
    with connect_db(DB_PATH) as con:
        if not table_exists(con, "candidates") or not table_exists(con, "price_snapshots"):
            raise RuntimeError("Required tables missing: candidates and/or price_snapshots")
        ensure_replay_indexes(con)
        candidates = candidate_query(con, region, limit)
        rows: List[Dict[str, Any]] = []
        for _, c in candidates.iterrows():
            try:
                rows.append(replay_candidate(con, c))
            except Exception as exc:
                err = {k: c.get(k) for k in c.index}
                err.update({
                    "behavioural_archetype": "replay_error",
                    "replay_error": repr(exc),
                    "analysis_generated_utc": utc_now_iso(),
                    "research_mode": f"{region}_replay_only",
                    "execution_enabled": False,
                })
                rows.append(err)

    detail = pd.DataFrame(rows)
    summary, tw, regime, recs = summarise(detail)
    detail.to_csv(DETAIL_CSV, index=False)
    summary.to_csv(SUMMARY_CSV, index=False)
    tw.to_csv(TIME_WINDOW_CSV, index=False)
    regime.to_csv(REGIME_CSV, index=False)
    RECOMMENDATIONS_JSON.write_text(json.dumps(recs, indent=2, default=str), encoding="utf-8")
    return {
        "detail_rows": int(len(detail)),
        "summary_rows": int(len(summary)),
        "time_window_rows": int(len(tw)),
        "regime_rows": int(len(regime)),
        "outputs": [str(DETAIL_CSV), str(SUMMARY_CSV), str(TIME_WINDOW_CSV), str(REGIME_CSV), str(RECOMMENDATIONS_JSON)],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="v14.3 UK/IE behavioural replay archetype engine")
    parser.add_argument("--region", default="UK_IE", choices=["UK_IE", "AUS"], help="Region to analyse. Default: UK_IE")
    parser.add_argument("--limit", type=int, default=2000, help="Latest candidate rows to replay")
    args = parser.parse_args()
    result = run(region=args.region, limit=args.limit)
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
