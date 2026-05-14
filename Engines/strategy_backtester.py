
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pandas as pd

DB_PATH = "betfair_trading_lab.db"
CONFIG_FILE = "strategy_config.json"
OUTPUT_CSV = "strategy_backtest_results.csv"
DETAIL_CSV = "strategy_backtest_detail.csv"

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


def load_config():
    cfg = json.loads(Path(CONFIG_FILE).read_text(encoding="utf-8"))
    return cfg["strategies"]


def connect():
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def load_snapshots() -> pd.DataFrame:
    conn = connect()

    # Support both table names from earlier versions.
    tables = pd.read_sql_query(
        "SELECT name FROM sqlite_master WHERE type='table'",
        conn,
    )["name"].tolist()

    if "price_snapshots" in tables:
        df = pd.read_sql_query(
            """
            SELECT *
            FROM price_snapshots
            ORDER BY scan_time_utc ASC
            """,
            conn,
        )
    elif "snapshots" in tables:
        df = pd.read_sql_query(
            """
            SELECT
                timestamp AS scan_time_utc,
                market_id,
                selection_id,
                runner_name,
                best_back,
                best_lay,
                back_size,
                lay_size,
                total_matched,
                minutes_to_start
            FROM snapshots
            ORDER BY timestamp ASC
            """,
            conn,
        )
        if "event_name" not in df.columns:
            df["event_name"] = ""
        if "market_name" not in df.columns:
            df["market_name"] = ""
    else:
        raise SystemExit("No price_snapshots or snapshots table found.")

    conn.close()

    if df.empty:
        return df

    df["scan_time_utc"] = pd.to_datetime(df["scan_time_utc"], utc=True, errors="coerce")
    df = df.dropna(subset=["scan_time_utc"])

    numeric_cols = [
        "selection_id", "best_back", "best_lay", "spread_ticks", "back_size",
        "lay_size", "total_matched", "minutes_to_start"
    ]
    for col in numeric_cols:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    if "spread_ticks" not in df.columns:
        df["spread_ticks"] = 999

    return df.sort_values(["market_id", "selection_id", "scan_time_utc"])


def add_price_momentum(df: pd.DataFrame) -> pd.DataFrame:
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

    df["price_direction"] = df.apply(direction, axis=1)

    # Tick momentum versus previous scan.
    def mom(row):
        prev = row["previous_best_back"]
        cur = row["best_back"]
        if pd.isna(prev) or pd.isna(cur):
            return 0
        try:
            return tick_index(prev) - tick_index(cur)
        except Exception:
            return 0

    df["momentum_ticks"] = df.apply(mom, axis=1)
    return df


def estimate_fill_score(row, cfg) -> float:
    score = 0.0

    spread = row.get("spread_ticks", 999)
    back_size = row.get("back_size", 0) or 0
    lay_size = row.get("lay_size", 0) or 0
    total_matched = row.get("total_matched", 0) or 0
    mins = row.get("minutes_to_start", 999) or 999
    direction = row.get("price_direction", "new")
    momentum = row.get("momentum_ticks", 0) or 0
    best_back = row.get("best_back", 0) or 0

    score += 20 if spread <= 1 else 8 if spread <= 2 else 0
    score += min(float(back_size) / 25.0, 15)
    score += min(float(lay_size) / 25.0, 15)
    score += min(float(total_matched) / 1000.0, 20)
    score += {"shortening": 20, "flat": 8, "new": 3, "drifting": -20}.get(direction, 0)
    score += min(max(float(momentum), -3), 3) * 5
    score += 15 if cfg["min_minutes_to_start"] <= float(mins) <= cfg["max_minutes_to_start"] else -12
    score += 8 if 3.0 <= float(best_back) <= 10.0 else 3 if float(best_back) <= 15.0 else 0

    return round(max(0, min(100, score)), 1)


def reject_reason(row, cfg, fill_score):
    if pd.isna(row.get("best_back")) or pd.isna(row.get("best_lay")):
        return "missing_price"

    if not (cfg["min_back_odds"] <= row["best_back"] <= cfg["max_back_odds"]):
        return "odds_outside_band"

    if row.get("total_matched", 0) < cfg["min_total_matched"]:
        return "low_market_liquidity"

    if row.get("back_size", 0) < cfg["min_back_size"] or row.get("lay_size", 0) < cfg["min_lay_size"]:
        return "low_price_liquidity"

    if row.get("spread_ticks", 999) > cfg["max_spread_ticks"]:
        return "spread_too_wide"

    if row.get("minutes_to_start", 999) < cfg["min_minutes_to_start"]:
        return "too_close_to_off"

    if row.get("minutes_to_start", 999) > cfg["max_minutes_to_start"]:
        return "too_early_for_trade"

    if row.get("price_direction") != "shortening":
        return "not_shortening"

    if row.get("momentum_ticks", 0) < cfg["momentum_required_ticks"]:
        return "weak_momentum"

    if fill_score < cfg["min_fill_score"]:
        return "fill_score_too_low"

    target = move_ticks(row["best_back"], cfg["target_exit_ticks"], "down")
    if target is None:
        return "invalid_target"

    stake = cfg["default_stake"]
    hedge_lay_stake = round((stake * row["best_back"]) / target, 2)
    gross = round(hedge_lay_stake - stake, 2)
    net = round(gross - max(gross, 0) * cfg["commission_rate"], 2)

    if net < cfg["min_net_profit"]:
        return "profit_too_small"

    return "would_trade"


def simulate_outcome(df: pd.DataFrame, row, cfg):
    """
    Replay future prices for same runner after signal.

    TARGET_HIT if later best_back <= target.
    STOP_HIT if later best_back >= stop.
    OPEN if neither was touched in stored data.
    """
    target = move_ticks(row["best_back"], cfg["target_exit_ticks"], "down")
    stop = move_ticks(row["best_back"], cfg["stop_loss_ticks"], "up")
    if target is None or stop is None:
        return "INVALID", None, 0.0

    future = df[
        (df["market_id"] == row["market_id"]) &
        (df["selection_id"] == row["selection_id"]) &
        (df["scan_time_utc"] > row["scan_time_utc"])
    ].copy()

    stake = cfg["default_stake"]
    hedge_lay_stake = round((stake * row["best_back"]) / target, 2)
    gross = round(hedge_lay_stake - stake, 2)
    win_net = round(gross - max(gross, 0) * cfg["commission_rate"], 2)

    lay_stake_stop = round((stake * row["best_back"]) / stop, 2)
    loss_net = round(lay_stake_stop - stake, 2)

    for _, f in future.iterrows():
        price = f["best_back"]
        if price <= target:
            return "TARGET_HIT", price, win_net
        if price >= stop:
            return "STOP_HIT", price, loss_net

    return "OPEN", None, 0.0


def main():
    if not Path(DB_PATH).exists():
        raise SystemExit("Database not found.")

    if not Path(CONFIG_FILE).exists():
        raise SystemExit("strategy_config.json not found.")

    df = load_snapshots()

    if df.empty:
        raise SystemExit("No snapshot history available yet. Let the scanner run first.")

    df = add_price_momentum(df)

    strategies = load_config()

    detail_rows = []
    summary_rows = []

    for strategy_name, cfg in strategies.items():
        would_trade_rows = []
        rejection_counts = {}

        for _, row in df.iterrows():
            fill_score = estimate_fill_score(row, cfg)
            reason = reject_reason(row, cfg, fill_score)
            rejection_counts[reason] = rejection_counts.get(reason, 0) + 1

            if reason != "would_trade":
                continue

            result, exit_price, pnl = simulate_outcome(df, row, cfg)

            detail = {
                "strategy": strategy_name,
                "scan_time_utc": row["scan_time_utc"],
                "event_name": row.get("event_name", ""),
                "market_name": row.get("market_name", ""),
                "runner_name": row.get("runner_name", ""),
                "minutes_to_start": row.get("minutes_to_start"),
                "entry_price": row.get("best_back"),
                "exit_price": exit_price,
                "result": result,
                "pnl": pnl,
                "fill_score": fill_score,
                "price_direction": row.get("price_direction"),
                "momentum_ticks": row.get("momentum_ticks"),
                "total_matched": row.get("total_matched"),
            }
            detail_rows.append(detail)
            would_trade_rows.append(detail)

        trades = len(would_trade_rows)
        closed = [r for r in would_trade_rows if r["result"] in ["TARGET_HIT", "STOP_HIT"]]
        wins = [r for r in closed if r["result"] == "TARGET_HIT"]
        losses = [r for r in closed if r["result"] == "STOP_HIT"]
        opens = [r for r in would_trade_rows if r["result"] == "OPEN"]

        pnl_total = round(sum(r["pnl"] for r in closed), 2)
        strike_rate = round((len(wins) / len(closed) * 100), 1) if closed else 0.0

        top_rejections = sorted(
            [(k, v) for k, v in rejection_counts.items() if k != "would_trade"],
            key=lambda x: x[1],
            reverse=True,
        )[:3]

        summary_rows.append({
            "strategy": strategy_name,
            "signals": trades,
            "closed": len(closed),
            "wins": len(wins),
            "losses": len(losses),
            "open_unresolved": len(opens),
            "strike_rate": strike_rate,
            "pnl_total": pnl_total,
            "top_rejections": "; ".join([f"{k}:{v}" for k, v in top_rejections]),
        })

    summary = pd.DataFrame(summary_rows)
    detail = pd.DataFrame(detail_rows)

    if not summary.empty:
        summary = summary.sort_values(["pnl_total", "strike_rate", "signals"], ascending=[False, False, False])

    summary.to_csv(OUTPUT_CSV, index=False)
    detail.to_csv(DETAIL_CSV, index=False)

    print("\n" + "=" * 80)
    print("SNAPSHOT REPLAY BACKTEST RESULTS")
    print("=" * 80)
    print(summary.to_string(index=False))
    print(f"\nSaved summary to {OUTPUT_CSV}")
    print(f"Saved detail to {DETAIL_CSV}")


if __name__ == "__main__":
    main()
