from __future__ import annotations

import sqlite3
from pathlib import Path

import pandas as pd

DB_PATH = "betfair_trading_lab.db"
QUALITY_CANDIDATES_CSV = "quality_candidates.csv"

VALIDATION_DETAIL_CSV = "quality_outcome_validation_detail.csv"
VALIDATION_SUMMARY_CSV = "quality_outcome_validation_summary.csv"
COMPONENT_SUMMARY_CSV = "quality_component_validation_summary.csv"

MAX_QUALITY_ROWS = 5000

TICKS = [
    *[round(x * 0.01, 2) for x in range(101, 200)],
    *[round(x * 0.02, 2) for x in range(100, 150)],
    *[round(x * 0.05, 2) for x in range(60, 100)],
    *[round(x * 0.1, 2) for x in range(40, 60)],
    *[round(x * 0.2, 2) for x in range(30, 40)],
    *[round(x * 0.5, 2) for x in range(12, 20)],
    *[round(float(x), 2) for x in range(10, 20)],
    *[round(float(x), 2) for x in range(20, 30, 2)],
    *[round(float(x), 2) for x in range(30, 50, 5)],
    *[round(float(x), 2) for x in range(50, 100, 10)],
    100.0,
    1000.0,
]
TICKS = sorted(set([x for x in TICKS if 1.01 <= x <= 1000.0]))
TICK_LOOKUP = {price: idx for idx, price in enumerate(TICKS)}


def nearest_tick(price: float) -> float:
    return min(TICKS, key=lambda t: abs(t - price))


def tick_index(price: float) -> int:
    return TICK_LOOKUP.get(nearest_tick(float(price)), 0)


def ticks_moved(entry: float, later: float) -> int:
    return tick_index(entry) - tick_index(later)


def connect():
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def load_snapshots() -> pd.DataFrame:
    if not Path(DB_PATH).exists():
        raise SystemExit("Database not found.")

    conn = connect()
    tables = pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table'", conn)["name"].tolist()
    if "price_snapshots" not in tables:
        raise SystemExit("price_snapshots table not found.")

    df = pd.read_sql_query(
        """
        SELECT scan_time_utc, market_id, selection_id, runner_name,
               best_back, best_lay, spread_ticks, back_size, lay_size,
               total_matched, minutes_to_start
        FROM price_snapshots
        ORDER BY market_id, selection_id, scan_time_utc ASC
        """,
        conn,
    )
    conn.close()

    if df.empty:
        return df

    df["scan_time_utc"] = pd.to_datetime(df["scan_time_utc"], utc=True, errors="coerce")
    df = df.dropna(subset=["scan_time_utc", "market_id", "selection_id", "best_back"])
    df["market_id"] = df["market_id"].astype(str)
    df["selection_id"] = pd.to_numeric(df["selection_id"], errors="coerce").fillna(0).astype("int64")

    for col in ["best_back", "best_lay", "spread_ticks", "back_size", "lay_size", "total_matched", "minutes_to_start"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df.sort_values(["market_id", "selection_id", "scan_time_utc"])


def load_quality_candidates() -> pd.DataFrame:
    if not Path(QUALITY_CANDIDATES_CSV).exists():
        raise SystemExit("quality_candidates.csv not found. Run candidate_quality_engine.py first.")

    df = pd.read_csv(QUALITY_CANDIDATES_CSV)
    if df.empty:
        return df

    df["scan_time_utc"] = pd.to_datetime(df["scan_time_utc"], utc=True, errors="coerce")
    df = df.dropna(subset=["scan_time_utc", "market_id", "selection_id", "best_back"])
    df["market_id"] = df["market_id"].astype(str)
    df["selection_id"] = pd.to_numeric(df["selection_id"], errors="coerce").fillna(0).astype("int64")

    for col in [
        "best_back", "best_lay", "spread_ticks", "back_size", "lay_size", "total_matched",
        "minutes_to_start", "quality_score", "momentum_ticks", "acceleration_ticks",
        "projected_one_tick_profit"
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    if "quality_score" in df.columns:
        df = df.sort_values(["quality_score", "scan_time_utc"], ascending=[False, True])

    return df.head(MAX_QUALITY_ROWS).copy()


def build_history_index(snapshots: pd.DataFrame) -> dict:
    histories = {}
    for key, group in snapshots.groupby(["market_id", "selection_id"], sort=False):
        histories[key] = group.sort_values("scan_time_utc").reset_index(drop=True)
    return histories


def empty_validation(status):
    return {
        "outcome_status": status,
        "future_points": 0,
        "max_favourable_ticks": 0,
        "max_adverse_ticks": 0,
        "final_ticks": 0,
        "hit_1_tick_target": False,
        "hit_2_tick_target": False,
        "hit_1_tick_stop": False,
        "hit_2_tick_stop": False,
        "time_to_1_tick_target_minutes": None,
        "first_hit": "NONE",
    }


def validate_candidate(candidate, histories: dict):
    market_id = str(candidate["market_id"])
    selection_id = int(candidate["selection_id"])
    entry_time = candidate["scan_time_utc"]
    entry_price = float(candidate["best_back"])

    history = histories.get((market_id, selection_id))
    if history is None or history.empty:
        return empty_validation("NO_HISTORY")

    future = history[history["scan_time_utc"] > entry_time]
    if future.empty:
        return empty_validation("NO_FUTURE_DATA")

    future_prices = future["best_back"].astype(float).tolist()
    tick_moves = [ticks_moved(entry_price, p) for p in future_prices]

    max_favourable = int(max(tick_moves))
    max_adverse = int(min(tick_moves))
    final_ticks = int(tick_moves[-1])

    hit_1_target = any(t >= 1 for t in tick_moves)
    hit_2_target = any(t >= 2 for t in tick_moves)
    hit_1_stop = any(t <= -1 for t in tick_moves)
    hit_2_stop = any(t <= -2 for t in tick_moves)

    first_hit = "NONE"
    time_to_target = None
    for idx, tick_move in enumerate(tick_moves):
        if tick_move >= 1:
            first_hit = "TARGET_1"
            time_to_target = round((future.iloc[idx]["scan_time_utc"] - entry_time).total_seconds() / 60, 2)
            break
        if tick_move <= -1:
            first_hit = "STOP_1"
            break

    if hit_1_target and not hit_1_stop:
        status = "CLEAN_TARGET"
    elif hit_1_target and hit_1_stop:
        status = "MIXED_TARGET_AND_STOP"
    elif hit_1_stop and not hit_1_target:
        status = "STOP_ONLY"
    elif final_ticks > 0:
        status = "IMPROVED_NOT_TARGET"
    elif final_ticks < 0:
        status = "DRIFTED_NOT_STOP"
    else:
        status = "FLAT"

    return {
        "outcome_status": status,
        "future_points": len(future),
        "max_favourable_ticks": max_favourable,
        "max_adverse_ticks": max_adverse,
        "final_ticks": final_ticks,
        "hit_1_tick_target": hit_1_target,
        "hit_2_tick_target": hit_2_target,
        "hit_1_tick_stop": hit_1_stop,
        "hit_2_tick_stop": hit_2_stop,
        "time_to_1_tick_target_minutes": time_to_target,
        "first_hit": first_hit,
    }


def build_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()

    rows = []
    for grade, group in detail.groupby("quality_grade"):
        valid = group[~group["outcome_status"].isin(["NO_FUTURE_DATA", "NO_HISTORY"])].copy()
        if valid.empty:
            rows.append({
                "quality_grade": grade, "signals": len(group), "validated": 0,
                "target_1_rate": 0, "target_2_rate": 0, "stop_1_rate": 0,
                "clean_target_rate": 0, "avg_max_favourable_ticks": 0,
                "avg_max_adverse_ticks": 0, "avg_final_ticks": 0,
            })
            continue

        rows.append({
            "quality_grade": grade,
            "signals": len(group),
            "validated": len(valid),
            "target_1_rate": round(valid["hit_1_tick_target"].mean() * 100, 1),
            "target_2_rate": round(valid["hit_2_tick_target"].mean() * 100, 1),
            "stop_1_rate": round(valid["hit_1_tick_stop"].mean() * 100, 1),
            "clean_target_rate": round((valid["outcome_status"] == "CLEAN_TARGET").mean() * 100, 1),
            "avg_max_favourable_ticks": round(valid["max_favourable_ticks"].mean(), 2),
            "avg_max_adverse_ticks": round(valid["max_adverse_ticks"].mean(), 2),
            "avg_final_ticks": round(valid["final_ticks"].mean(), 2),
        })

    order = {"A": 1, "B": 2, "C": 3, "D": 4, "REJECT": 5}
    summary = pd.DataFrame(rows)
    summary["sort"] = summary["quality_grade"].map(order).fillna(99)
    return summary.sort_values("sort").drop(columns=["sort"])


def build_component_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()

    component_cols = [
        "adaptive_time_score", "adaptive_odds_score", "spread_score", "liquidity_score",
        "depth_score", "momentum_score", "acceleration_score", "profit_score",
    ]
    valid = detail[~detail["outcome_status"].isin(["NO_FUTURE_DATA", "NO_HISTORY"])].copy()
    if valid.empty:
        return pd.DataFrame()

    rows = []
    for col in component_cols:
        if col not in valid.columns:
            continue
        median = valid[col].median()
        high = valid[valid[col] > median]
        low = valid[valid[col] <= median]
        if high.empty or low.empty:
            continue
        rows.append({
            "component": col,
            "high_count": len(high),
            "high_target_1_rate": round(high["hit_1_tick_target"].mean() * 100, 1),
            "high_avg_final_ticks": round(high["final_ticks"].mean(), 2),
            "low_count": len(low),
            "low_target_1_rate": round(low["hit_1_tick_target"].mean() * 100, 1),
            "low_avg_final_ticks": round(low["final_ticks"].mean(), 2),
            "target_rate_difference": round(high["hit_1_tick_target"].mean() * 100 - low["hit_1_tick_target"].mean() * 100, 1),
        })
    if not rows:
        return pd.DataFrame()
    return pd.DataFrame(rows).sort_values("target_rate_difference", ascending=False)


def main():
    print("Loading snapshots...")
    snapshots = load_snapshots()
    print(f"Snapshots loaded: {len(snapshots)}")

    print("Loading quality candidates...")
    quality = load_quality_candidates()
    print(f"Quality candidates loaded for validation: {len(quality)}")

    if snapshots.empty:
        raise SystemExit("No snapshot data found.")
    if quality.empty:
        raise SystemExit("No quality candidate data found.")

    print("Building market/runner history index...")
    histories = build_history_index(snapshots)
    print(f"Histories indexed: {len(histories)}")

    rows = []
    total = len(quality)
    for idx, (_, candidate) in enumerate(quality.iterrows(), start=1):
        if idx % 500 == 0:
            print(f"Validated {idx}/{total}...")
        validation = validate_candidate(candidate, histories)
        row = candidate.to_dict()
        row.update(validation)
        rows.append(row)

    detail = pd.DataFrame(rows)
    summary = build_summary(detail)
    component_summary = build_component_summary(detail)

    detail.to_csv(VALIDATION_DETAIL_CSV, index=False)
    summary.to_csv(VALIDATION_SUMMARY_CSV, index=False)
    component_summary.to_csv(COMPONENT_SUMMARY_CSV, index=False)

    print("\n" + "=" * 80)
    print("QUALITY OUTCOME VALIDATION - FAST v8.1")
    print("=" * 80)
    if summary.empty:
        print("No validation summary produced.")
    else:
        print(summary.to_string(index=False))

    print(f"\nSaved detail to {VALIDATION_DETAIL_CSV}")
    print(f"Saved summary to {VALIDATION_SUMMARY_CSV}")
    print(f"Saved component summary to {COMPONENT_SUMMARY_CSV}")


if __name__ == "__main__":
    main()
