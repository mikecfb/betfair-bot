from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import pandas as pd

DB_PATH = "betfair_trading_lab.db"

DETAIL_CSV = "dynamic_trade_management_detail.csv"
SUMMARY_CSV = "dynamic_trade_management_summary.csv"
RECOVERY_CSV = "dynamic_recovery_analysis.csv"
SHOCK_CSV = "dynamic_spread_liquidity_shocks.csv"
RECOMMENDATION_JSON = "dynamic_trade_management_recommendations.json"

STARTING_BANK = 100.0
DEFAULT_COMMISSION = 0.02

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
TICK_LOOKUP = {p: i for i, p in enumerate(TICKS)}


def nearest_tick(price: float) -> float:
    return min(TICKS, key=lambda t: abs(t - float(price)))


def tick_index(price: float) -> int:
    return TICK_LOOKUP[nearest_tick(float(price))]


def move_ticks(price: float, ticks: int, direction: str) -> Optional[float]:
    idx = tick_index(float(price))
    new_idx = idx - ticks if direction == "down" else idx + ticks
    if 0 <= new_idx < len(TICKS):
        return TICKS[new_idx]
    return None


def ticks_moved(entry: float, later: float) -> int:
    # Positive = favourable shortening from entry. Negative = adverse drift.
    return tick_index(float(entry)) - tick_index(float(later))


def calc_green_profit(stake: float, entry_price: float, exit_price: float, commission: float = DEFAULT_COMMISSION) -> float:
    """Approximate green-up P/L for backing first and laying later."""
    if exit_price <= 0:
        return 0.0
    lay_stake = round((float(stake) * float(entry_price)) / float(exit_price), 2)
    gross = round(lay_stake - float(stake), 2)
    if gross > 0:
        return round(gross - (gross * commission), 2)
    return round(gross, 2)


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)
    conn.execute("PRAGMA busy_timeout=20000")
    return conn


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def load_trades() -> pd.DataFrame:
    if not Path(DB_PATH).exists():
        raise SystemExit(f"Database not found: {DB_PATH}")
    with connect() as conn:
        if not table_exists(conn, "paper_trades"):
            raise SystemExit("paper_trades table not found.")
        df = pd.read_sql_query("SELECT * FROM paper_trades ORDER BY opened_time_utc ASC", conn)

    if df.empty:
        return df

    for col in ["opened_time_utc", "closed_time_utc", "start_time_utc"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")

    for col in ["id", "selection_id", "entry_price", "target_exit_price", "stop_loss_price", "stake", "expected_net_profit", "actual_net_profit", "exit_price", "edge_score"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")

    df["market_id"] = df["market_id"].astype(str)
    df["selection_id"] = pd.to_numeric(df["selection_id"], errors="coerce").fillna(0).astype("int64")
    return df


def load_snapshots() -> pd.DataFrame:
    with connect() as conn:
        if not table_exists(conn, "price_snapshots"):
            raise SystemExit("price_snapshots table not found.")
        df = pd.read_sql_query(
            """
            SELECT scan_time_utc, market_id, selection_id, runner_name, best_back, best_lay,
                   spread_ticks, back_size, lay_size, total_matched, minutes_to_start
            FROM price_snapshots
            ORDER BY market_id, selection_id, scan_time_utc ASC
            """,
            conn,
        )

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


def build_history_index(snapshots: pd.DataFrame) -> Dict[Tuple[str, int], pd.DataFrame]:
    histories: Dict[Tuple[str, int], pd.DataFrame] = {}
    for key, group in snapshots.groupby(["market_id", "selection_id"], sort=False):
        histories[(str(key[0]), int(key[1]))] = group.sort_values("scan_time_utc").reset_index(drop=True)
    return histories


def normalise_result(value: object) -> str:
    text = str(value or "OPEN").upper()
    if text in {"TARGET_HIT", "WIN", "WON"}:
        return "TARGET_HIT"
    if text in {"STOP_HIT", "LOSS", "LOST"}:
        return "STOP_HIT"
    return text


def path_after_entry(trade: pd.Series, histories: Dict[Tuple[str, int], pd.DataFrame]) -> pd.DataFrame:
    key = (str(trade["market_id"]), int(trade["selection_id"]))
    hist = histories.get(key, pd.DataFrame()).copy()
    if hist.empty or pd.isna(trade.get("opened_time_utc")):
        return pd.DataFrame()

    opened = trade["opened_time_utc"]
    start_time = trade.get("start_time_utc")
    path = hist[hist["scan_time_utc"] >= opened].copy()

    if pd.notna(start_time):
        path = path[path["scan_time_utc"] <= start_time]

    if path.empty:
        return pd.DataFrame()

    entry = float(trade["entry_price"])
    path["elapsed_minutes"] = (path["scan_time_utc"] - opened).dt.total_seconds() / 60.0
    path["elapsed_minutes"] = path["elapsed_minutes"].round(3)
    path["move_ticks"] = path["best_back"].apply(lambda p: ticks_moved(entry, p))
    path["spread_ticks"] = pd.to_numeric(path.get("spread_ticks", 0), errors="coerce").fillna(0)
    path["visible_depth"] = pd.to_numeric(path.get("back_size", 0), errors="coerce").fillna(0) + pd.to_numeric(path.get("lay_size", 0), errors="coerce").fillna(0)
    path["matched_change"] = pd.to_numeric(path.get("total_matched", 0), errors="coerce").fillna(0).diff().fillna(0)
    return path.reset_index(drop=True)


def first_time(path: pd.DataFrame, condition) -> Optional[float]:
    if path.empty:
        return None
    mask = path.apply(condition, axis=1)
    hits = path[mask]
    if hits.empty:
        return None
    return round(float(hits.iloc[0]["elapsed_minutes"]), 3)


def first_price(path: pd.DataFrame, condition) -> Optional[float]:
    if path.empty:
        return None
    mask = path.apply(condition, axis=1)
    hits = path[mask]
    if hits.empty:
        return None
    return float(hits.iloc[0]["best_back"])


def classify_baseline_path(path: pd.DataFrame, trade: pd.Series) -> str:
    if path.empty:
        return "NO_REPLAY_PATH"

    actual = normalise_result(trade.get("actual_result", "OPEN"))
    mfe = int(path["move_ticks"].max())
    mae = int(path["move_ticks"].min())
    final = int(path.iloc[-1]["move_ticks"])
    max_spread = float(path["spread_ticks"].max())
    entry_spread = float(path.iloc[0]["spread_ticks"])
    duration = float(path.iloc[-1]["elapsed_minutes"])

    if actual == "TARGET_HIT":
        target_time = first_time(path, lambda r: r["move_ticks"] >= 1)
        if target_time is not None and target_time <= 2 and mae >= 0:
            return "FAST_CLEAN_TARGET"
        if mae >= 0:
            return "CLEAN_TARGET"
        if mae <= -2:
            return "TARGET_AFTER_HEAVY_HEAT"
        return "TARGET_FIRST"

    if actual == "STOP_HIT":
        if mfe <= 0:
            return "STOP_FIRST_NO_RELIEF"
        if mfe >= 1:
            return "FAILED_AFTER_FAVOURABLE_MOVE"
        return "STOP_FIRST"

    # Open unresolved behaviour.
    if final >= 1 and mae >= 0:
        return "OPEN_CLEAN_FAVOURABLE"
    if final <= -1 and max_spread >= entry_spread + 2:
        return "OPEN_ADVERSE_SPREAD_WIDENED"
    if mae <= -1:
        return "OPEN_ADVERSE_PRESSURE"
    if duration >= 20 and abs(final) == 0:
        return "OPEN_STALLED"
    return "OPEN_UNRESOLVED"


def simulate_fixed(path: pd.DataFrame, trade: pd.Series, target_ticks: int = 1, stop_ticks: int = 2) -> Tuple[str, Optional[float], float, Optional[float]]:
    if path.empty:
        return "NO_PATH", None, 0.0, None
    entry = float(trade["entry_price"])
    stake = float(trade.get("stake", 10.0) or 10.0)
    for _, r in path.iterrows():
        move = int(r["move_ticks"])
        if move >= target_ticks:
            price = float(r["best_back"])
            return f"TARGET_{target_ticks}", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
        if move <= -stop_ticks:
            price = float(r["best_back"])
            return f"STOP_{stop_ticks}", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
    final_price = float(path.iloc[-1]["best_back"])
    return "OPEN_FINAL", final_price, calc_green_profit(stake, entry, final_price), round(float(path.iloc[-1]["elapsed_minutes"]), 3)


def simulate_scratch_after_minus1(path: pd.DataFrame, trade: pd.Series, wait_minutes: float = 2.0) -> Tuple[str, Optional[float], float, Optional[float]]:
    """If trade goes -1 tick and fails to recover to entry/favourable within wait window, exit at current/final available price."""
    if path.empty:
        return "NO_PATH", None, 0.0, None
    entry = float(trade["entry_price"])
    stake = float(trade.get("stake", 10.0) or 10.0)
    adverse = path[path["move_ticks"] <= -1]
    if adverse.empty:
        return simulate_fixed(path, trade, target_ticks=1, stop_ticks=2)

    adverse_time = float(adverse.iloc[0]["elapsed_minutes"])
    deadline = adverse_time + wait_minutes
    after = path[(path["elapsed_minutes"] >= adverse_time) & (path["elapsed_minutes"] <= deadline)].copy()
    recovered = after[after["move_ticks"] >= 0]
    if not recovered.empty:
        return simulate_fixed(path, trade, target_ticks=1, stop_ticks=2)

    exit_rows = path[path["elapsed_minutes"] >= deadline]
    exit_row = exit_rows.iloc[0] if not exit_rows.empty else path.iloc[-1]
    price = float(exit_row["best_back"])
    return "SCRATCH_AFTER_ADVERSE", price, calc_green_profit(stake, entry, price), round(float(exit_row["elapsed_minutes"]), 3)


def simulate_trailing_after_plus1(path: pd.DataFrame, trade: pd.Series) -> Tuple[str, Optional[float], float, Optional[float]]:
    """Research scenario: after +1 tick appears, allow run toward +2 but exit if it falls back to entry."""
    if path.empty:
        return "NO_PATH", None, 0.0, None
    entry = float(trade["entry_price"])
    stake = float(trade.get("stake", 10.0) or 10.0)
    armed = False
    for _, r in path.iterrows():
        move = int(r["move_ticks"])
        price = float(r["best_back"])
        if not armed:
            if move >= 1:
                armed = True
            elif move <= -2:
                return "STOP_2_BEFORE_ARMED", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
        else:
            if move >= 2:
                return "TRAIL_TARGET_2", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
            if move <= 0:
                return "TRAIL_EXIT_BACK_TO_ENTRY", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
    final_price = float(path.iloc[-1]["best_back"])
    return "TRAIL_OPEN_FINAL", final_price, calc_green_profit(stake, entry, final_price), round(float(path.iloc[-1]["elapsed_minutes"]), 3)


def simulate_spread_widen_exit(path: pd.DataFrame, trade: pd.Series, widen_by: int = 2) -> Tuple[str, Optional[float], float, Optional[float]]:
    if path.empty:
        return "NO_PATH", None, 0.0, None
    entry = float(trade["entry_price"])
    stake = float(trade.get("stake", 10.0) or 10.0)
    entry_spread = float(path.iloc[0]["spread_ticks"])
    for _, r in path.iterrows():
        move = int(r["move_ticks"])
        price = float(r["best_back"])
        if move >= 1:
            return "TARGET_1_BEFORE_SPREAD_EXIT", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
        if move <= -2:
            return "STOP_2_BEFORE_SPREAD_EXIT", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
        if float(r["spread_ticks"]) >= entry_spread + widen_by and move <= 0:
            return "SPREAD_WIDEN_EXIT", price, calc_green_profit(stake, entry, price), round(float(r["elapsed_minutes"]), 3)
    final_price = float(path.iloc[-1]["best_back"])
    return "SPREAD_RULE_OPEN_FINAL", final_price, calc_green_profit(stake, entry, final_price), round(float(path.iloc[-1]["elapsed_minutes"]), 3)


def recovery_stats(path: pd.DataFrame) -> Dict[str, object]:
    out = {
        "went_minus_1": False,
        "minus_1_time": None,
        "recovered_to_entry_after_minus_1": False,
        "recovered_to_target_after_minus_1": False,
        "minutes_to_recover_to_entry": None,
        "minutes_to_recover_to_target": None,
    }
    if path.empty:
        return out
    adverse = path[path["move_ticks"] <= -1]
    if adverse.empty:
        return out
    out["went_minus_1"] = True
    adverse_time = float(adverse.iloc[0]["elapsed_minutes"])
    out["minus_1_time"] = round(adverse_time, 3)
    after = path[path["elapsed_minutes"] >= adverse_time]
    entry_recovery = after[after["move_ticks"] >= 0]
    target_recovery = after[after["move_ticks"] >= 1]
    if not entry_recovery.empty:
        out["recovered_to_entry_after_minus_1"] = True
        out["minutes_to_recover_to_entry"] = round(float(entry_recovery.iloc[0]["elapsed_minutes"]) - adverse_time, 3)
    if not target_recovery.empty:
        out["recovered_to_target_after_minus_1"] = True
        out["minutes_to_recover_to_target"] = round(float(target_recovery.iloc[0]["elapsed_minutes"]) - adverse_time, 3)
    return out


def shock_stats(path: pd.DataFrame) -> Dict[str, object]:
    if path.empty:
        return {
            "entry_spread": None,
            "max_spread": None,
            "spread_widened_by": None,
            "spread_shock": False,
            "entry_depth": None,
            "min_depth": None,
            "depth_fade_percent": None,
            "liquidity_fade": False,
        }
    entry_spread = float(path.iloc[0]["spread_ticks"])
    max_spread = float(path["spread_ticks"].max())
    entry_depth = float(path.iloc[0]["visible_depth"])
    min_depth = float(path["visible_depth"].min())
    fade_pct = 0.0 if entry_depth <= 0 else round((entry_depth - min_depth) / entry_depth * 100, 1)
    return {
        "entry_spread": entry_spread,
        "max_spread": max_spread,
        "spread_widened_by": round(max_spread - entry_spread, 1),
        "spread_shock": bool(max_spread >= entry_spread + 2),
        "entry_depth": round(entry_depth, 2),
        "min_depth": round(min_depth, 2),
        "depth_fade_percent": fade_pct,
        "liquidity_fade": bool(fade_pct >= 50.0),
    }


def analyse_trade(trade: pd.Series, histories: Dict[Tuple[str, int], pd.DataFrame]) -> Dict[str, object]:
    path = path_after_entry(trade, histories)
    trade_id = int(trade.get("id", 0))
    entry = float(trade.get("entry_price", 0) or 0)

    if path.empty:
        base = {
            "trade_id": trade_id,
            "market_id": trade.get("market_id"),
            "selection_id": trade.get("selection_id"),
            "runner_name": trade.get("runner_name"),
            "event_name": trade.get("event_name"),
            "opened_time_utc": trade.get("opened_time_utc"),
            "actual_result": trade.get("actual_result"),
            "entry_price": entry,
            "path_type": "NO_REPLAY_PATH",
            "replay_points": 0,
            "duration_minutes": 0,
            "mfe_ticks": 0,
            "mae_ticks": 0,
            "final_ticks": 0,
        }
        return base

    mfe = int(path["move_ticks"].max())
    mae = int(path["move_ticks"].min())
    final_ticks = int(path.iloc[-1]["move_ticks"])
    duration = round(float(path.iloc[-1]["elapsed_minutes"]), 3)
    first_target_time = first_time(path, lambda r: r["move_ticks"] >= 1)
    first_stop_time = first_time(path, lambda r: r["move_ticks"] <= -2)

    fixed_result, fixed_exit, fixed_pnl, fixed_time = simulate_fixed(path, trade, 1, 2)
    scratch_result, scratch_exit, scratch_pnl, scratch_time = simulate_scratch_after_minus1(path, trade)
    trail_result, trail_exit, trail_pnl, trail_time = simulate_trailing_after_plus1(path, trade)
    spread_result, spread_exit, spread_pnl, spread_time = simulate_spread_widen_exit(path, trade)

    rec = recovery_stats(path)
    shocks = shock_stats(path)

    return {
        "trade_id": trade_id,
        "market_id": trade.get("market_id"),
        "selection_id": int(trade.get("selection_id", 0)),
        "event_name": trade.get("event_name", ""),
        "market_name": trade.get("market_name", ""),
        "runner_name": trade.get("runner_name", ""),
        "opened_time_utc": trade.get("opened_time_utc"),
        "closed_time_utc": trade.get("closed_time_utc"),
        "actual_result": trade.get("actual_result"),
        "entry_price": entry,
        "target_exit_price": trade.get("target_exit_price"),
        "stop_loss_price": trade.get("stop_loss_price"),
        "stake": trade.get("stake", 10.0),
        "actual_net_profit": trade.get("actual_net_profit", 0.0),
        "path_type": classify_baseline_path(path, trade),
        "replay_points": len(path),
        "duration_minutes": duration,
        "mfe_ticks": mfe,
        "mae_ticks": mae,
        "final_ticks": final_ticks,
        "first_target_time_minutes": first_target_time,
        "first_stop_time_minutes": first_stop_time,
        "fixed_result": fixed_result,
        "fixed_exit_price": fixed_exit,
        "fixed_pnl": fixed_pnl,
        "fixed_exit_time_minutes": fixed_time,
        "scratch_result": scratch_result,
        "scratch_exit_price": scratch_exit,
        "scratch_pnl": scratch_pnl,
        "scratch_exit_time_minutes": scratch_time,
        "trailing_result": trail_result,
        "trailing_exit_price": trail_exit,
        "trailing_pnl": trail_pnl,
        "trailing_exit_time_minutes": trail_time,
        "spread_exit_result": spread_result,
        "spread_exit_price": spread_exit,
        "spread_exit_pnl": spread_pnl,
        "spread_exit_time_minutes": spread_time,
        **rec,
        **shocks,
    }


def build_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    scenarios = [
        ("fixed_1_target_2_stop", "fixed_pnl", "fixed_result"),
        ("scratch_after_minus_1", "scratch_pnl", "scratch_result"),
        ("trail_to_plus_2_after_plus_1", "trailing_pnl", "trailing_result"),
        ("spread_widen_exit", "spread_exit_pnl", "spread_exit_result"),
    ]
    rows = []
    for scenario, pnl_col, result_col in scenarios:
        if pnl_col not in detail.columns:
            continue
        total = round(float(detail[pnl_col].fillna(0).sum()), 2)
        avg = round(float(detail[pnl_col].fillna(0).mean()), 3) if len(detail) else 0
        wins = int((detail[pnl_col].fillna(0) > 0).sum())
        losses = int((detail[pnl_col].fillna(0) < 0).sum())
        scratch = int((detail[pnl_col].fillna(0) == 0).sum())
        strike = round(wins / max(wins + losses, 1) * 100, 1)
        roi = round(total / STARTING_BANK * 100, 2)
        rows.append({
            "scenario": scenario,
            "trades": len(detail),
            "wins": wins,
            "losses": losses,
            "scratch_or_flat": scratch,
            "strike_rate": strike,
            "total_pnl": total,
            "avg_pnl": avg,
            "bank_if_used": round(STARTING_BANK + total, 2),
            "roi_percent": roi,
            "top_result_types": "; ".join(detail[result_col].astype(str).value_counts().head(5).index.tolist()) if result_col in detail.columns else "",
        })
    return pd.DataFrame(rows).sort_values(["total_pnl", "strike_rate"], ascending=[False, False])


def build_recovery_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty or "went_minus_1" not in detail.columns:
        return pd.DataFrame()
    adverse = detail[detail["went_minus_1"] == True].copy()
    if adverse.empty:
        return pd.DataFrame([{"group": "went_minus_1", "trades": 0}])
    rows = [{
        "group": "went_minus_1",
        "trades": len(adverse),
        "recovered_to_entry_rate": round(adverse["recovered_to_entry_after_minus_1"].mean() * 100, 1),
        "recovered_to_target_rate": round(adverse["recovered_to_target_after_minus_1"].mean() * 100, 1),
        "avg_minutes_to_entry_recovery": round(pd.to_numeric(adverse["minutes_to_recover_to_entry"], errors="coerce").mean(), 2),
        "avg_minutes_to_target_recovery": round(pd.to_numeric(adverse["minutes_to_recover_to_target"], errors="coerce").mean(), 2),
        "avg_fixed_pnl": round(adverse["fixed_pnl"].mean(), 3),
        "avg_scratch_pnl": round(adverse["scratch_pnl"].mean(), 3),
    }]
    return pd.DataFrame(rows)


def build_shock_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    rows = []
    for col, label in [("spread_shock", "spread_shock"), ("liquidity_fade", "liquidity_fade")]:
        if col not in detail.columns:
            continue
        group = detail[detail[col] == True]
        rest = detail[detail[col] != True]
        rows.append({
            "shock_type": label,
            "shock_trades": len(group),
            "non_shock_trades": len(rest),
            "shock_avg_fixed_pnl": round(group["fixed_pnl"].mean(), 3) if not group.empty else 0,
            "non_shock_avg_fixed_pnl": round(rest["fixed_pnl"].mean(), 3) if not rest.empty else 0,
            "shock_stop_rate": round(group["fixed_result"].astype(str).str.contains("STOP").mean() * 100, 1) if not group.empty else 0,
            "non_shock_stop_rate": round(rest["fixed_result"].astype(str).str.contains("STOP").mean() * 100, 1) if not rest.empty else 0,
        })
    return pd.DataFrame(rows)


def build_recommendations(detail: pd.DataFrame, summary: pd.DataFrame, recovery: pd.DataFrame, shocks: pd.DataFrame) -> dict:
    rec = {
        "generated_from": "dynamic_trade_management_engine_v11_8",
        "note": "Research only. Do not activate dynamic exits without more paper validation.",
        "sample_size": int(len(detail)),
        "best_scenario": None,
        "scenario_summary": [],
        "observations": [],
        "do_not_auto_apply": True,
    }
    if not summary.empty:
        best = summary.iloc[0].to_dict()
        rec["best_scenario"] = best.get("scenario")
        rec["scenario_summary"] = summary.to_dict(orient="records")
        if best.get("scenario") != "fixed_1_target_2_stop":
            rec["observations"].append(f"Alternative scenario currently beats fixed baseline: {best.get('scenario')}.")
        else:
            rec["observations"].append("Fixed baseline currently remains top among tested scenarios.")
    if not recovery.empty:
        r = recovery.iloc[0].to_dict()
        rec["observations"].append(
            f"After -1 tick adverse move, target recovery rate is {r.get('recovered_to_target_rate', 0)}%."
        )
    if not shocks.empty:
        for _, row in shocks.iterrows():
            rec["observations"].append(
                f"{row['shock_type']}: avg fixed P/L {row['shock_avg_fixed_pnl']} vs non-shock {row['non_shock_avg_fixed_pnl']}."
            )
    return rec


def main() -> None:
    trades = load_trades()
    snapshots = load_snapshots()

    if trades.empty:
        raise SystemExit("No paper trades found. Let betfair_edge_bot.py create paper trades first.")
    if snapshots.empty:
        raise SystemExit("No snapshots found. Let the scanner collect data first.")

    histories = build_history_index(snapshots)

    rows: List[Dict[str, object]] = []
    for _, trade in trades.iterrows():
        rows.append(analyse_trade(trade, histories))

    detail = pd.DataFrame(rows)
    summary = build_summary(detail)
    recovery = build_recovery_summary(detail)
    shocks = build_shock_summary(detail)
    recommendation = build_recommendations(detail, summary, recovery, shocks)

    detail.to_csv(DETAIL_CSV, index=False)
    summary.to_csv(SUMMARY_CSV, index=False)
    recovery.to_csv(RECOVERY_CSV, index=False)
    shocks.to_csv(SHOCK_CSV, index=False)
    Path(RECOMMENDATION_JSON).write_text(json.dumps(recommendation, indent=2, default=str), encoding="utf-8")

    print("\n" + "=" * 80)
    print("DYNAMIC TRADE MANAGEMENT RESEARCH v11.8")
    print("=" * 80)
    print(f"Trades analysed: {len(detail)}")
    print("\nScenario comparison:")
    print(summary.to_string(index=False) if not summary.empty else "No scenario summary produced.")
    print("\nRecovery analysis:")
    print(recovery.to_string(index=False) if not recovery.empty else "No recovery summary produced.")
    print("\nShock analysis:")
    print(shocks.to_string(index=False) if not shocks.empty else "No shock summary produced.")
    print(f"\nSaved detail to {DETAIL_CSV}")
    print(f"Saved summary to {SUMMARY_CSV}")
    print(f"Saved recovery analysis to {RECOVERY_CSV}")
    print(f"Saved shock analysis to {SHOCK_CSV}")
    print(f"Saved recommendation to {RECOMMENDATION_JSON}")


if __name__ == "__main__":
    main()
