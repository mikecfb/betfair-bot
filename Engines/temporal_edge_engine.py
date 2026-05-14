
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

DB_PATH = "betfair_trading_lab.db"
CONFIG_FILE = "strategy_config.json"

SUMMARY_CSV = "temporal_edge_summary.csv"
DETAIL_CSV = "temporal_edge_detail.csv"
RECOMMENDATION_JSON = "strategy_recommendation.json"

TIME_WINDOWS = [
    ("60_to_45", 45, 60),
    ("45_to_30", 30, 45),
    ("30_to_20", 20, 30),
    ("20_to_15", 15, 20),
    ("15_to_10", 10, 15),
    ("10_to_5", 5, 10),
]

ODDS_BANDS = [
    ("1.8_to_3", 1.8, 3.0),
    ("3_to_6", 3.0, 6.0),
    ("6_to_10", 6.0, 10.0),
    ("10_to_15", 10.0, 15.0),
    ("15_to_25", 15.0, 25.0),
]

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


def nearest_tick(price: float) -> float:
    return min(TICKS, key=lambda t: abs(t - price))


def tick_index(price: float) -> int:
    return TICKS.index(nearest_tick(price))


def move_ticks(price: float, ticks: int, direction: str):
    idx = tick_index(price)
    new_idx = idx - ticks if direction == "down" else idx + ticks
    if 0 <= new_idx < len(TICKS):
        return TICKS[new_idx]
    return None


def connect():
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def load_snapshots() -> pd.DataFrame:
    conn = connect()
    tables = pd.read_sql_query(
        "SELECT name FROM sqlite_master WHERE type='table'",
        conn,
    )["name"].tolist()

    if "price_snapshots" not in tables:
        raise SystemExit("price_snapshots table not found. Let the scanner collect data first.")

    df = pd.read_sql_query(
        "SELECT * FROM price_snapshots ORDER BY scan_time_utc ASC",
        conn,
    )
    conn.close()

    if df.empty:
        return df

    df["scan_time_utc"] = pd.to_datetime(df["scan_time_utc"], utc=True, errors="coerce")
    df = df.dropna(subset=["scan_time_utc"])

    for col in [
        "selection_id", "best_back", "best_lay", "spread_ticks",
        "back_size", "lay_size", "total_matched", "minutes_to_start"
    ]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    return df.sort_values(["market_id", "selection_id", "scan_time_utc"])


def add_momentum(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["previous_best_back"] = df.groupby(["market_id", "selection_id"])["best_back"].shift(1)

    def direction(row):
        prev = row["previous_best_back"]
        cur = row["best_back"]
        if pd.isna(prev):
            return "new"
        if cur < prev:
            return "shortening"
        if cur > prev:
            return "drifting"
        return "flat"

    def momentum(row):
        prev = row["previous_best_back"]
        cur = row["best_back"]
        if pd.isna(prev) or pd.isna(cur):
            return 0
        try:
            return tick_index(prev) - tick_index(cur)
        except Exception:
            return 0

    df["price_direction"] = df.apply(direction, axis=1)
    df["momentum_ticks"] = df.apply(momentum, axis=1)
    df["spread_percent"] = ((df["best_lay"] - df["best_back"]) / df["best_back"] * 100).round(2)
    return df


def simulate_signal(df: pd.DataFrame, row, target_ticks=1, stop_ticks=2, stake=10.0, commission=0.02):
    target = move_ticks(row["best_back"], target_ticks, "down")
    stop = move_ticks(row["best_back"], stop_ticks, "up")

    if target is None or stop is None:
        return "INVALID", None, 0.0

    future = df[
        (df["market_id"] == row["market_id"]) &
        (df["selection_id"] == row["selection_id"]) &
        (df["scan_time_utc"] > row["scan_time_utc"])
    ].copy()

    hedge_lay_stake = round((stake * row["best_back"]) / target, 2)
    gross = round(hedge_lay_stake - stake, 2)
    win_net = round(gross - max(gross, 0) * commission, 2)

    lay_stake_stop = round((stake * row["best_back"]) / stop, 2)
    loss_net = round(lay_stake_stop - stake, 2)

    for _, f in future.iterrows():
        price = f["best_back"]
        if price <= target:
            return "TARGET_HIT", price, win_net
        if price >= stop:
            return "STOP_HIT", price, loss_net

    return "OPEN", None, 0.0


def analyse_window(df: pd.DataFrame, window_name, min_mins, max_mins, odds_name, min_odds, max_odds):
    signals = df[
        (df["minutes_to_start"] >= min_mins) &
        (df["minutes_to_start"] <= max_mins) &
        (df["best_back"] >= min_odds) &
        (df["best_back"] <= max_odds) &
        (df["price_direction"] == "shortening") &
        (df["momentum_ticks"] >= 1) &
        (df["spread_ticks"] <= 2) &
        (df["total_matched"] >= 1000) &
        (df["back_size"] >= 5) &
        (df["lay_size"] >= 5)
    ].copy()

    detail_rows = []
    for _, row in signals.iterrows():
        result, exit_price, pnl = simulate_signal(df, row)

        detail_rows.append({
            "time_window": window_name,
            "odds_band": odds_name,
            "scan_time_utc": row["scan_time_utc"],
            "event_name": row.get("event_name", ""),
            "market_name": row.get("market_name", ""),
            "runner_name": row.get("runner_name", ""),
            "minutes_to_start": row.get("minutes_to_start"),
            "entry_price": row.get("best_back"),
            "exit_price": exit_price,
            "result": result,
            "pnl": pnl,
            "momentum_ticks": row.get("momentum_ticks"),
            "spread_ticks": row.get("spread_ticks"),
            "spread_percent": row.get("spread_percent"),
            "total_matched": row.get("total_matched"),
            "back_size": row.get("back_size"),
            "lay_size": row.get("lay_size"),
        })

    return detail_rows


def main():
    if not Path(DB_PATH).exists():
        raise SystemExit("Database not found.")
    if not Path(CONFIG_FILE).exists():
        raise SystemExit("strategy_config.json not found.")

    df = load_snapshots()
    if df.empty:
        raise SystemExit("No snapshot history available yet.")

    df = add_momentum(df)
    detail_rows = []

    for window_name, min_mins, max_mins in TIME_WINDOWS:
        for odds_name, min_odds, max_odds in ODDS_BANDS:
            detail_rows.extend(
                analyse_window(df, window_name, min_mins, max_mins, odds_name, min_odds, max_odds)
            )

    detail = pd.DataFrame(detail_rows)

    if detail.empty:
        summary = pd.DataFrame(columns=[
            "time_window", "odds_band", "signals", "closed", "wins", "losses",
            "open_unresolved", "strike_rate", "pnl_total", "avg_pnl"
        ])
    else:
        grouped = []
        for (window, odds), group in detail.groupby(["time_window", "odds_band"]):
            closed_group = group[group["result"].isin(["TARGET_HIT", "STOP_HIT"])]
            wins = closed_group[closed_group["result"] == "TARGET_HIT"]
            losses = closed_group[closed_group["result"] == "STOP_HIT"]
            pnl_total = round(closed_group["pnl"].sum(), 2)
            closed_count = len(closed_group)
            strike = round(len(wins) / closed_count * 100, 1) if closed_count else 0
            avg_pnl = round(pnl_total / closed_count, 3) if closed_count else 0

            grouped.append({
                "time_window": window,
                "odds_band": odds,
                "signals": len(group),
                "closed": closed_count,
                "wins": len(wins),
                "losses": len(losses),
                "open_unresolved": len(group[group["result"] == "OPEN"]),
                "strike_rate": strike,
                "pnl_total": pnl_total,
                "avg_pnl": avg_pnl,
            })

        summary = pd.DataFrame(grouped).sort_values(
            ["pnl_total", "avg_pnl", "strike_rate", "closed"],
            ascending=[False, False, False, False],
        )

    if not summary.empty:
        qualified = summary[summary["closed"] >= 10].copy()
        if qualified.empty:
            qualified = summary.copy()
        best = qualified.sort_values(
            ["pnl_total", "avg_pnl", "strike_rate", "closed"],
            ascending=[False, False, False, False],
        ).iloc[0].to_dict()

        recommendation = {
            "generated_from": "temporal_edge_engine_v5",
            "note": "Recommendation is based on snapshot replay. Test in paper mode before any live risk.",
            "best_window": best.get("time_window"),
            "best_odds_band": best.get("odds_band"),
            "best_summary": best,
        }
    else:
        recommendation = {
            "generated_from": "temporal_edge_engine_v5",
            "note": "No qualifying signals found.",
        }

    summary.to_csv(SUMMARY_CSV, index=False)
    detail.to_csv(DETAIL_CSV, index=False)
    Path(RECOMMENDATION_JSON).write_text(json.dumps(recommendation, indent=2, default=str), encoding="utf-8")

    print("\n" + "=" * 80)
    print("TEMPORAL EDGE ANALYSIS")
    print("=" * 80)
    if summary.empty:
        print("No qualifying temporal signals found.")
    else:
        print(summary.head(20).to_string(index=False))

    print(f"\nSaved summary to {SUMMARY_CSV}")
    print(f"Saved detail to {DETAIL_CSV}")
    print(f"Saved recommendation to {RECOMMENDATION_JSON}")


if __name__ == "__main__":
    main()
