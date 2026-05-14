from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import pandas as pd

DB_PATH = "betfair_trading_lab.db"
DETAIL_CSV = "trade_lifecycle_detail.csv"
SUMMARY_CSV = "trade_lifecycle_summary.csv"
EXAMPLES_CSV = "trade_lifecycle_examples.csv"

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
    return min(TICKS, key=lambda t: abs(t - float(price)))


def tick_index(price: float) -> int:
    return TICKS.index(nearest_tick(float(price)))


def ticks_moved(entry: float, later: float) -> int:
    """Positive means price shortened from entry. Negative means adverse drift."""
    return tick_index(entry) - tick_index(later)


def connect() -> sqlite3.Connection:
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def load_table(table: str) -> pd.DataFrame:
    if not Path(DB_PATH).exists():
        raise SystemExit(f"Database not found: {DB_PATH}")
    with connect() as conn:
        if not table_exists(conn, table):
            return pd.DataFrame()
        return pd.read_sql_query(f"SELECT * FROM {table}", conn)


def clean_times(df: pd.DataFrame, columns: List[str]) -> pd.DataFrame:
    df = df.copy()
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    return df


def clean_numeric(df: pd.DataFrame, columns: List[str]) -> pd.DataFrame:
    df = df.copy()
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_inputs() -> Tuple[pd.DataFrame, pd.DataFrame]:
    trades = load_table("paper_trades")
    snapshots = load_table("price_snapshots")

    if trades.empty:
        return trades, snapshots

    trades = clean_times(trades, ["opened_time_utc", "closed_time_utc", "start_time_utc"])
    trades = clean_numeric(trades, [
        "id", "selection_id", "entry_price", "target_exit_price", "stop_loss_price", "stake",
        "hedge_lay_stake", "expected_net_profit", "actual_net_profit", "exit_price", "edge_score",
    ])
    if "actual_result" not in trades.columns:
        trades["actual_result"] = "UNKNOWN"
    trades["actual_result"] = trades["actual_result"].fillna("UNKNOWN")
    trades["market_id"] = trades["market_id"].astype(str)
    trades["selection_id"] = pd.to_numeric(trades["selection_id"], errors="coerce").fillna(0).astype("int64")

    if not snapshots.empty:
        snapshots = clean_times(snapshots, ["scan_time_utc", "start_time_utc"])
        snapshots = clean_numeric(snapshots, [
            "selection_id", "best_back", "best_lay", "spread_ticks", "back_size", "lay_size",
            "total_matched", "minutes_to_start",
        ])
        snapshots = snapshots.dropna(subset=["scan_time_utc", "market_id", "selection_id", "best_back"])
        snapshots["market_id"] = snapshots["market_id"].astype(str)
        snapshots["selection_id"] = pd.to_numeric(snapshots["selection_id"], errors="coerce").fillna(0).astype("int64")
        snapshots = snapshots.sort_values(["market_id", "selection_id", "scan_time_utc"])

    return trades, snapshots


def classify_path(row: Dict[str, Any]) -> str:
    result = str(row.get("actual_result", "UNKNOWN"))
    first_hit = str(row.get("first_hit", "NONE"))
    mfe = float(row.get("max_favourable_ticks", 0) or 0)
    mae = float(row.get("max_adverse_ticks", 0) or 0)
    adverse_abs = abs(mae)
    target_minutes = row.get("time_to_target_minutes")
    duration = float(row.get("duration_minutes", 0) or 0)
    spread_widened = float(row.get("spread_change", 0) or 0) > 0

    if result == "OPEN":
        if mfe >= 1 and adverse_abs == 0:
            return "OPEN_CLEAN_FAVOURABLE"
        if adverse_abs >= 2 and mfe < 1:
            return "OPEN_ADVERSE_PRESSURE"
        return "OPEN_UNRESOLVED"

    if first_hit == "TARGET_FIRST":
        if target_minutes is not None and pd.notna(target_minutes) and float(target_minutes) <= 2 and adverse_abs <= 0:
            return "FAST_CLEAN_TARGET"
        if adverse_abs <= 0:
            return "CLEAN_TARGET"
        if adverse_abs >= 2:
            return "TARGET_AFTER_HEAVY_HEAT"
        return "TARGET_FIRST"

    if first_hit == "STOP_FIRST":
        if mfe >= 1:
            return "DRIFT_TRAP_REVERSAL"
        if spread_widened:
            return "DRIFT_TRAP_SPREAD_WIDENED"
        return "STOP_FIRST"

    if result == "TARGET_HIT":
        return "TARGET_NO_PATH"
    if result == "STOP_HIT":
        return "STOP_NO_PATH"
    return "UNCLASSIFIED"


def analyse_trade(trade: pd.Series, snapshots: pd.DataFrame) -> Dict[str, Any]:
    trade_id = int(trade.get("id")) if pd.notna(trade.get("id")) else None
    market_id = str(trade.get("market_id", ""))
    selection_id = int(trade.get("selection_id", 0))
    opened = trade.get("opened_time_utc")
    closed = trade.get("closed_time_utc")
    entry = trade.get("entry_price")
    target = trade.get("target_exit_price")
    stop = trade.get("stop_loss_price")
    result = trade.get("actual_result", "UNKNOWN")

    base = {
        "trade_id": trade_id,
        "opened_time_utc": opened,
        "closed_time_utc": closed,
        "strategy_name": trade.get("strategy_name", ""),
        "actual_result": result,
        "event_name": trade.get("event_name", ""),
        "market_name": trade.get("market_name", ""),
        "runner_name": trade.get("runner_name", ""),
        "market_id": market_id,
        "selection_id": selection_id,
        "entry_price": entry,
        "target_exit_price": target,
        "stop_loss_price": stop,
        "exit_price": trade.get("exit_price"),
        "expected_net_profit": trade.get("expected_net_profit"),
        "actual_net_profit": trade.get("actual_net_profit"),
        "edge_score": trade.get("edge_score"),
    }

    if snapshots.empty or pd.isna(opened) or pd.isna(entry):
        base.update({
            "path_status": "NO_SNAPSHOT_DATA",
            "future_points": 0,
            "duration_minutes": None,
            "max_favourable_ticks": 0,
            "max_adverse_ticks": 0,
            "final_ticks": 0,
            "first_hit": "NONE",
            "time_to_target_minutes": None,
            "time_to_stop_minutes": None,
            "entry_spread_ticks_seen": None,
            "latest_spread_ticks_seen": None,
            "spread_change": None,
            "entry_total_matched_seen": None,
            "latest_total_matched_seen": None,
            "liquidity_change": None,
        })
        base["path_type"] = classify_path(base)
        return base

    hist = snapshots[(snapshots["market_id"] == market_id) & (snapshots["selection_id"] == selection_id)].copy()
    if hist.empty:
        base.update({
            "path_status": "NO_RUNNER_HISTORY",
            "future_points": 0,
            "duration_minutes": None,
            "max_favourable_ticks": 0,
            "max_adverse_ticks": 0,
            "final_ticks": 0,
            "first_hit": "NONE",
            "time_to_target_minutes": None,
            "time_to_stop_minutes": None,
            "entry_spread_ticks_seen": None,
            "latest_spread_ticks_seen": None,
            "spread_change": None,
            "entry_total_matched_seen": None,
            "latest_total_matched_seen": None,
            "liquidity_change": None,
        })
        base["path_type"] = classify_path(base)
        return base

    end_time = closed if pd.notna(closed) else pd.Timestamp.now(tz="UTC")
    path = hist[(hist["scan_time_utc"] >= opened) & (hist["scan_time_utc"] <= end_time)].copy()
    future = hist[hist["scan_time_utc"] > opened].copy()
    if path.empty:
        path = future.head(1).copy()

    if path.empty:
        base.update({
            "path_status": "NO_FUTURE_DATA",
            "future_points": 0,
            "duration_minutes": None,
            "max_favourable_ticks": 0,
            "max_adverse_ticks": 0,
            "final_ticks": 0,
            "first_hit": "NONE",
            "time_to_target_minutes": None,
            "time_to_stop_minutes": None,
            "entry_spread_ticks_seen": None,
            "latest_spread_ticks_seen": None,
            "spread_change": None,
            "entry_total_matched_seen": None,
            "latest_total_matched_seen": None,
            "liquidity_change": None,
        })
        base["path_type"] = classify_path(base)
        return base

    path = path.sort_values("scan_time_utc")
    moves = [ticks_moved(float(entry), p) for p in path["best_back"].astype(float).tolist()]
    max_fav = int(max(moves)) if moves else 0
    max_adv = int(min(moves)) if moves else 0
    final_ticks = int(moves[-1]) if moves else 0

    first_hit = "NONE"
    time_to_target = None
    time_to_stop = None
    for idx, move in enumerate(moves):
        t = path.iloc[idx]["scan_time_utc"]
        mins = round((t - opened).total_seconds() / 60, 2)
        if move >= 1:
            first_hit = "TARGET_FIRST"
            time_to_target = mins
            break
        if move <= -1:
            first_hit = "STOP_FIRST"
            time_to_stop = mins
            break

    if time_to_target is None:
        for idx, move in enumerate(moves):
            if move >= 1:
                time_to_target = round((path.iloc[idx]["scan_time_utc"] - opened).total_seconds() / 60, 2)
                break
    if time_to_stop is None:
        for idx, move in enumerate(moves):
            if move <= -1:
                time_to_stop = round((path.iloc[idx]["scan_time_utc"] - opened).total_seconds() / 60, 2)
                break

    first = path.iloc[0]
    last = path.iloc[-1]
    duration = round((last["scan_time_utc"] - opened).total_seconds() / 60, 2)

    entry_spread = first.get("spread_ticks") if "spread_ticks" in path.columns else None
    latest_spread = last.get("spread_ticks") if "spread_ticks" in path.columns else None
    spread_change = None
    if pd.notna(entry_spread) and pd.notna(latest_spread):
        spread_change = float(latest_spread) - float(entry_spread)

    entry_liq = first.get("total_matched") if "total_matched" in path.columns else None
    latest_liq = last.get("total_matched") if "total_matched" in path.columns else None
    liq_change = None
    if pd.notna(entry_liq) and pd.notna(latest_liq):
        liq_change = float(latest_liq) - float(entry_liq)

    base.update({
        "path_status": "ANALYSED",
        "future_points": len(path),
        "duration_minutes": duration,
        "max_favourable_ticks": max_fav,
        "max_adverse_ticks": max_adv,
        "final_ticks": final_ticks,
        "first_hit": first_hit,
        "time_to_target_minutes": time_to_target,
        "time_to_stop_minutes": time_to_stop,
        "entry_spread_ticks_seen": entry_spread,
        "latest_spread_ticks_seen": latest_spread,
        "spread_change": spread_change,
        "entry_total_matched_seen": entry_liq,
        "latest_total_matched_seen": latest_liq,
        "liquidity_change": liq_change,
    })
    base["path_type"] = classify_path(base)
    return base


def build_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    rows = []
    group_cols = ["path_type"]
    for path_type, group in detail.groupby(group_cols, dropna=False):
        closed = group[group["actual_result"].astype(str) != "OPEN"].copy()
        wins = closed[closed["actual_result"].astype(str).eq("TARGET_HIT")]
        rows.append({
            "path_type": path_type if isinstance(path_type, str) else path_type[0],
            "trades": len(group),
            "closed": len(closed),
            "wins": len(wins),
            "strike_rate": round(len(wins) / len(closed) * 100, 1) if len(closed) else 0,
            "avg_duration_minutes": round(group["duration_minutes"].dropna().mean(), 2) if "duration_minutes" in group else 0,
            "avg_mfe_ticks": round(group["max_favourable_ticks"].mean(), 2),
            "avg_mae_ticks": round(group["max_adverse_ticks"].mean(), 2),
            "avg_final_ticks": round(group["final_ticks"].mean(), 2),
            "total_pnl": round(closed["actual_net_profit"].fillna(0).sum(), 2) if "actual_net_profit" in closed else 0,
        })
    return pd.DataFrame(rows).sort_values(["trades", "strike_rate"], ascending=[False, False])


def build_examples(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    buckets = []
    def take(label: str, df: pd.DataFrame, sort_cols: List[str], ascending: List[bool], n: int = 20):
        if df.empty:
            return
        temp = df.sort_values(sort_cols, ascending=ascending).head(n).copy()
        temp.insert(0, "example_bucket", label)
        buckets.append(temp)

    take("longest_surviving_trades", detail, ["duration_minutes"], [False])
    take("fastest_target_hits", detail[detail["first_hit"].eq("TARGET_FIRST") & detail["time_to_target_minutes"].notna()], ["time_to_target_minutes"], [True])
    take("biggest_adverse_excursions", detail, ["max_adverse_ticks"], [True])
    take("cleanest_momentum_paths", detail[detail["path_type"].isin(["FAST_CLEAN_TARGET", "CLEAN_TARGET", "OPEN_CLEAN_FAVOURABLE"])], ["max_favourable_ticks", "max_adverse_ticks"], [False, False])
    take("drift_trap_examples", detail[detail["path_type"].astype(str).str.contains("DRIFT_TRAP|STOP_FIRST|ADVERSE", regex=True, na=False)], ["max_adverse_ticks", "max_favourable_ticks"], [True, False])
    if not buckets:
        return pd.DataFrame()
    return pd.concat(buckets, ignore_index=True)


def main():
    trades, snapshots = load_inputs()
    if trades.empty:
        pd.DataFrame().to_csv(DETAIL_CSV, index=False)
        pd.DataFrame().to_csv(SUMMARY_CSV, index=False)
        pd.DataFrame().to_csv(EXAMPLES_CSV, index=False)
        print("No paper trades found. Lifecycle files created empty.")
        return

    rows = [analyse_trade(trade, snapshots) for _, trade in trades.iterrows()]
    detail = pd.DataFrame(rows)
    summary = build_summary(detail)
    examples = build_examples(detail)

    detail.to_csv(DETAIL_CSV, index=False)
    summary.to_csv(SUMMARY_CSV, index=False)
    examples.to_csv(EXAMPLES_CSV, index=False)

    print("\n" + "=" * 80)
    print("TRADE LIFECYCLE ANALYSIS v11.6")
    print("=" * 80)
    print(f"Trades analysed: {len(detail)}")
    if not summary.empty:
        print(summary.to_string(index=False))
    print(f"\nSaved detail to {DETAIL_CSV}")
    print(f"Saved summary to {SUMMARY_CSV}")
    print(f"Saved examples to {EXAMPLES_CSV}")


if __name__ == "__main__":
    main()
