from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Dict, List, Tuple

import pandas as pd

DB_PATH = "betfair_trading_lab.db"
LIFECYCLE_DETAIL_CSV = "trade_lifecycle_detail.csv"
REPLAY_DETAIL_CSV = "trade_replay_detail.csv"
REPLAY_SUMMARY_CSV = "trade_replay_summary.csv"
REPLAY_EXAMPLES_CSV = "trade_replay_examples.csv"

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
    return min(TICKS, key=lambda t: abs(t - float(price)))


def tick_index(price: float) -> int:
    return TICK_LOOKUP.get(nearest_tick(float(price)), 0)


def tick_move(entry: float, later: float) -> int:
    """Positive means price shortened in our favour."""
    return tick_index(entry) - tick_index(later)


def connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH, timeout=30, check_same_thread=False)


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def load_trades() -> pd.DataFrame:
    if not Path(DB_PATH).exists():
        raise SystemExit("betfair_trading_lab.db not found.")
    with connect() as conn:
        if not table_exists(conn, "paper_trades"):
            raise SystemExit("paper_trades table not found.")
        trades = pd.read_sql_query("SELECT * FROM paper_trades ORDER BY id ASC", conn)
    if trades.empty:
        return trades
    for col in ["opened_time_utc", "closed_time_utc", "start_time_utc"]:
        if col in trades.columns:
            trades[col] = pd.to_datetime(trades[col], utc=True, errors="coerce")
    numeric_cols = [
        "id", "selection_id", "edge_score", "entry_price", "target_exit_price", "stop_loss_price",
        "stake", "hedge_lay_stake", "expected_net_profit", "exit_price", "actual_net_profit",
    ]
    for col in numeric_cols:
        if col in trades.columns:
            trades[col] = pd.to_numeric(trades[col], errors="coerce")
    return trades.dropna(subset=["opened_time_utc", "market_id", "selection_id", "entry_price"])


def load_snapshots() -> pd.DataFrame:
    with connect() as conn:
        if not table_exists(conn, "price_snapshots"):
            raise SystemExit("price_snapshots table not found.")
        snaps = pd.read_sql_query(
            """
            SELECT scan_time_utc, market_id, selection_id, runner_name, best_back, best_lay,
                   spread_ticks, back_size, lay_size, total_matched, minutes_to_start
            FROM price_snapshots
            ORDER BY market_id, selection_id, scan_time_utc ASC
            """,
            conn,
        )
    if snaps.empty:
        return snaps
    snaps["scan_time_utc"] = pd.to_datetime(snaps["scan_time_utc"], utc=True, errors="coerce")
    snaps = snaps.dropna(subset=["scan_time_utc", "market_id", "selection_id", "best_back"])
    snaps["market_id"] = snaps["market_id"].astype(str)
    snaps["selection_id"] = pd.to_numeric(snaps["selection_id"], errors="coerce").fillna(0).astype("int64")
    for col in ["best_back", "best_lay", "spread_ticks", "back_size", "lay_size", "total_matched", "minutes_to_start"]:
        if col in snaps.columns:
            snaps[col] = pd.to_numeric(snaps[col], errors="coerce")
    return snaps


def build_snapshot_index(snaps: pd.DataFrame) -> Dict[Tuple[str, int], pd.DataFrame]:
    out: Dict[Tuple[str, int], pd.DataFrame] = {}
    if snaps.empty:
        return out
    for key, group in snaps.groupby(["market_id", "selection_id"], sort=False):
        g = group.sort_values("scan_time_utc").reset_index(drop=True)
        g["previous_best_back"] = g["best_back"].shift(1)
        g["momentum_ticks_step"] = g.apply(
            lambda r: tick_move(r["previous_best_back"], r["best_back"])
            if pd.notna(r.get("previous_best_back")) and pd.notna(r.get("best_back"))
            else 0,
            axis=1,
        )
        out[(str(key[0]), int(key[1]))] = g
    return out


def classify_replay(row: pd.Series) -> str:
    target_first = bool(row.get("target_first", False))
    stop_first = bool(row.get("stop_first", False))
    mfe = float(row.get("mfe_ticks", 0) or 0)
    mae = float(row.get("mae_ticks", 0) or 0)
    duration = float(row.get("duration_minutes", 0) or 0)
    spread_change = float(row.get("spread_change", 0) or 0)
    liquidity_change_pct = float(row.get("liquidity_change_pct", 0) or 0)

    if target_first and duration <= 2 and mae >= 0:
        return "FAST_CLEAN_TARGET"
    if target_first and mae >= 0:
        return "CLEAN_TARGET"
    if target_first and mae <= -2:
        return "TARGET_AFTER_HEAVY_HEAT"
    if stop_first and mfe <= 0 and spread_change >= 1:
        return "DRIFT_TRAP_SPREAD_WIDENED"
    if stop_first and mfe <= 0 and liquidity_change_pct < -20:
        return "DRIFT_TRAP_LIQUIDITY_FADE"
    if stop_first and mfe <= 0:
        return "STOP_FIRST_NO_RELIEF"
    if stop_first and mfe > 0:
        return "FAILED_AFTER_FAVOURABLE_MOVE"
    if not target_first and not stop_first and mfe > 0 and mae >= 0:
        return "OPEN_CLEAN_FAVOURABLE"
    if not target_first and not stop_first and mae <= -1:
        return "OPEN_ADVERSE_PRESSURE"
    return "OPEN_UNRESOLVED"


def analyse_trade(trade: pd.Series, history: pd.DataFrame) -> Tuple[List[dict], dict]:
    trade_id = int(trade["id"])
    entry_time = trade["opened_time_utc"]
    entry_price = float(trade["entry_price"])
    target_price = float(trade.get("target_exit_price") or 0)
    stop_price = float(trade.get("stop_loss_price") or 0)

    future = history[history["scan_time_utc"] >= entry_time].copy()
    if future.empty:
        return [], {
            "trade_id": trade_id,
            "path_type": "NO_FUTURE_DATA",
            "points": 0,
            "target_first": False,
            "stop_first": False,
            "duration_minutes": 0,
            "mfe_ticks": 0,
            "mae_ticks": 0,
            "final_ticks": 0,
            "spread_change": 0,
            "liquidity_change_pct": 0,
        }

    replay_rows = []
    first_target_time = None
    first_stop_time = None
    max_fav = -999
    max_adv = 999

    entry_spread = None
    entry_liquidity = None
    final_spread = None
    final_liquidity = None

    for step, (_, snap) in enumerate(future.iterrows()):
        current_price = float(snap["best_back"])
        move = tick_move(entry_price, current_price)
        max_fav = max(max_fav, move)
        max_adv = min(max_adv, move)
        minutes_since_entry = round((snap["scan_time_utc"] - entry_time).total_seconds() / 60, 2)

        spread = snap.get("spread_ticks")
        liquidity = snap.get("total_matched")
        if step == 0:
            entry_spread = spread
            entry_liquidity = liquidity
        final_spread = spread
        final_liquidity = liquidity

        target_hit = target_price > 0 and current_price <= target_price
        stop_hit = stop_price > 0 and current_price >= stop_price
        if target_hit and first_target_time is None:
            first_target_time = snap["scan_time_utc"]
        if stop_hit and first_stop_time is None:
            first_stop_time = snap["scan_time_utc"]

        replay_rows.append({
            "trade_id": trade_id,
            "step": step,
            "scan_time_utc": snap["scan_time_utc"],
            "minutes_since_entry": minutes_since_entry,
            "event_name": trade.get("event_name", ""),
            "market_name": trade.get("market_name", ""),
            "runner_name": trade.get("runner_name", ""),
            "market_id": trade.get("market_id", ""),
            "selection_id": trade.get("selection_id", ""),
            "entry_price": entry_price,
            "current_best_back": current_price,
            "current_best_lay": snap.get("best_lay"),
            "target_exit_price": target_price,
            "stop_loss_price": stop_price,
            "tick_move_from_entry": move,
            "spread_ticks": spread,
            "back_size": snap.get("back_size"),
            "lay_size": snap.get("lay_size"),
            "total_matched": liquidity,
            "momentum_ticks_step": snap.get("momentum_ticks_step", 0),
            "target_hit_here": target_hit,
            "stop_hit_here": stop_hit,
        })

        # Stop replay once both are known or after closure to avoid bloated paths.
        closed_time = trade.get("closed_time_utc")
        if pd.notna(closed_time) and snap["scan_time_utc"] >= closed_time:
            break
        if minutes_since_entry > 90:
            break

    target_first = first_target_time is not None and (first_stop_time is None or first_target_time <= first_stop_time)
    stop_first = first_stop_time is not None and (first_target_time is None or first_stop_time < first_target_time)
    duration_minutes = replay_rows[-1]["minutes_since_entry"] if replay_rows else 0
    final_ticks = replay_rows[-1]["tick_move_from_entry"] if replay_rows else 0

    spread_change = 0
    if pd.notna(entry_spread) and pd.notna(final_spread):
        spread_change = float(final_spread) - float(entry_spread)

    liquidity_change_pct = 0
    if pd.notna(entry_liquidity) and float(entry_liquidity or 0) > 0 and pd.notna(final_liquidity):
        liquidity_change_pct = round(((float(final_liquidity) - float(entry_liquidity)) / float(entry_liquidity)) * 100, 1)

    summary = {
        "trade_id": trade_id,
        "opened_time_utc": trade.get("opened_time_utc"),
        "closed_time_utc": trade.get("closed_time_utc"),
        "actual_result": trade.get("actual_result", ""),
        "event_name": trade.get("event_name", ""),
        "market_name": trade.get("market_name", ""),
        "runner_name": trade.get("runner_name", ""),
        "entry_price": entry_price,
        "target_exit_price": target_price,
        "stop_loss_price": stop_price,
        "actual_net_profit": trade.get("actual_net_profit", 0),
        "expected_net_profit": trade.get("expected_net_profit", 0),
        "points": len(replay_rows),
        "target_first": target_first,
        "stop_first": stop_first,
        "time_to_target_minutes": round((first_target_time - entry_time).total_seconds() / 60, 2) if first_target_time is not None else None,
        "time_to_stop_minutes": round((first_stop_time - entry_time).total_seconds() / 60, 2) if first_stop_time is not None else None,
        "duration_minutes": duration_minutes,
        "mfe_ticks": int(max_fav if max_fav != -999 else 0),
        "mae_ticks": int(max_adv if max_adv != 999 else 0),
        "final_ticks": int(final_ticks),
        "spread_change": spread_change,
        "liquidity_change_pct": liquidity_change_pct,
    }
    summary["path_type"] = classify_replay(pd.Series(summary))
    return replay_rows, summary


def build_examples(summary: pd.DataFrame) -> pd.DataFrame:
    if summary.empty:
        return pd.DataFrame()
    examples = []
    selectors = [
        ("fastest_target_hits", summary[summary["target_first"]].sort_values(["time_to_target_minutes", "mae_ticks"], ascending=[True, False]).head(10)),
        ("longest_surviving_trades", summary.sort_values("duration_minutes", ascending=False).head(10)),
        ("biggest_adverse_excursions", summary.sort_values("mae_ticks", ascending=True).head(10)),
        ("cleanest_momentum_paths", summary.sort_values(["mfe_ticks", "mae_ticks", "duration_minutes"], ascending=[False, False, True]).head(10)),
        ("drift_trap_examples", summary[summary["path_type"].astype(str).str.contains("DRIFT|STOP|FAILED", case=False, na=False)].sort_values(["mae_ticks", "spread_change"], ascending=[True, False]).head(10)),
    ]
    for bucket, frame in selectors:
        for _, row in frame.iterrows():
            item = row.to_dict()
            item["example_bucket"] = bucket
            examples.append(item)
    return pd.DataFrame(examples)


def main() -> None:
    trades = load_trades()
    if trades.empty:
        pd.DataFrame().to_csv(REPLAY_DETAIL_CSV, index=False)
        pd.DataFrame().to_csv(REPLAY_SUMMARY_CSV, index=False)
        pd.DataFrame().to_csv(REPLAY_EXAMPLES_CSV, index=False)
        print("No paper trades found. Replay files written empty.")
        return

    snaps = load_snapshots()
    if snaps.empty:
        raise SystemExit("No snapshots found.")
    histories = build_snapshot_index(snaps)

    all_replay_rows: List[dict] = []
    summary_rows: List[dict] = []
    for _, trade in trades.iterrows():
        key = (str(trade["market_id"]), int(trade["selection_id"]))
        history = histories.get(key)
        if history is None or history.empty:
            summary_rows.append({
                "trade_id": int(trade["id"]),
                "path_type": "NO_HISTORY",
                "points": 0,
                "target_first": False,
                "stop_first": False,
                "duration_minutes": 0,
                "mfe_ticks": 0,
                "mae_ticks": 0,
                "final_ticks": 0,
                "spread_change": 0,
                "liquidity_change_pct": 0,
            })
            continue
        replay_rows, summary = analyse_trade(trade, history)
        all_replay_rows.extend(replay_rows)
        summary_rows.append(summary)

    replay = pd.DataFrame(all_replay_rows)
    summary = pd.DataFrame(summary_rows)
    examples = build_examples(summary)

    replay.to_csv(REPLAY_DETAIL_CSV, index=False)
    summary.to_csv(REPLAY_SUMMARY_CSV, index=False)
    examples.to_csv(REPLAY_EXAMPLES_CSV, index=False)

    print("\n" + "=" * 80)
    print("TRADE REPLAY INTELLIGENCE v11.7")
    print("=" * 80)
    print(f"Trades analysed: {len(summary)}")
    print(f"Replay points: {len(replay)}")
    if not summary.empty:
        print("\nPath type counts:")
        print(summary["path_type"].value_counts().to_string())
    print(f"\nSaved detail to {REPLAY_DETAIL_CSV}")
    print(f"Saved summary to {REPLAY_SUMMARY_CSV}")
    print(f"Saved examples to {REPLAY_EXAMPLES_CSV}")


if __name__ == "__main__":
    main()
