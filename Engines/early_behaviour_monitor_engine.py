
from __future__ import annotations

import json
import sqlite3
from datetime import timedelta
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

import pandas as pd

VERSION = "v12.7_early_behaviour_monitoring"
DB_NAME = "betfair_trading_lab.db"
EXPORTS_DIR_NAME = "Exports"

DETAIL_CSV = "early_behaviour_monitor_detail.csv"
SUMMARY_CSV = "early_behaviour_monitor_summary.csv"
WINDOW_SUMMARY_CSV = "early_behaviour_window_summary.csv"
RULES_CSV = "early_behaviour_rule_diagnostics.csv"
RECOMMENDATIONS_JSON = "early_behaviour_recommendations.json"

WINDOW_SECONDS = [30, 60, 90]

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


def project_root() -> Path:
    here = Path(__file__).resolve()
    # Works when script is in root or Engines\
    if here.parent.name.lower() == "engines":
        return here.parent.parent
    return here.parent


def out_path(name: str) -> Path:
    return project_root() / name


def export_path(name: str) -> Path:
    p = project_root() / EXPORTS_DIR_NAME
    p.mkdir(exist_ok=True)
    return p / name


def write_output(df: pd.DataFrame, name: str) -> None:
    root_file = out_path(name)
    export_file = export_path(name)
    df.to_csv(root_file, index=False)
    df.to_csv(export_file, index=False)


def write_json(obj: Dict[str, Any], name: str) -> None:
    text = json.dumps(obj, indent=2, default=str)
    out_path(name).write_text(text, encoding="utf-8")
    export_path(name).write_text(text, encoding="utf-8")


def nearest_tick(price: float) -> float:
    return min(TICKS, key=lambda t: abs(t - float(price)))


def tick_index(price: float) -> int:
    return TICK_LOOKUP.get(nearest_tick(float(price)), 0)


def ticks_moved(entry: float, later: float) -> int:
    """Positive means price shortened/favourable for back-to-lay entry."""
    return tick_index(entry) - tick_index(later)


def connect() -> sqlite3.Connection:
    db = project_root() / DB_NAME
    if not db.exists():
        raise SystemExit(f"Database not found: {db}")
    return sqlite3.connect(str(db), timeout=20, check_same_thread=False)


def table_exists(conn: sqlite3.Connection, table: str) -> bool:
    row = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone()
    return row is not None


def load_tables() -> Tuple[pd.DataFrame, pd.DataFrame]:
    conn = connect()
    try:
        if not table_exists(conn, "paper_trades"):
            raise SystemExit("paper_trades table not found.")
        if not table_exists(conn, "price_snapshots"):
            raise SystemExit("price_snapshots table not found.")

        trades = pd.read_sql_query("SELECT * FROM paper_trades ORDER BY opened_time_utc ASC", conn)
        snapshots = pd.read_sql_query(
            """
            SELECT scan_time_utc, market_id, selection_id, runner_name, best_back, best_lay,
                   spread_ticks, back_size, lay_size, total_matched, minutes_to_start
            FROM price_snapshots
            ORDER BY market_id, selection_id, scan_time_utc ASC
            """,
            conn,
        )
    finally:
        conn.close()

    if trades.empty:
        return trades, snapshots

    trades["opened_time_utc"] = pd.to_datetime(trades["opened_time_utc"], utc=True, errors="coerce")
    if "closed_time_utc" in trades.columns:
        trades["closed_time_utc"] = pd.to_datetime(trades["closed_time_utc"], utc=True, errors="coerce")
    trades = trades.dropna(subset=["opened_time_utc", "market_id", "selection_id", "entry_price"])
    trades["market_id"] = trades["market_id"].astype(str)
    trades["selection_id"] = pd.to_numeric(trades["selection_id"], errors="coerce").fillna(0).astype("int64")

    for col in ["entry_price", "target_exit_price", "stop_loss_price", "actual_net_profit", "edge_score"]:
        if col in trades.columns:
            trades[col] = pd.to_numeric(trades[col], errors="coerce")

    if not snapshots.empty:
        snapshots["scan_time_utc"] = pd.to_datetime(snapshots["scan_time_utc"], utc=True, errors="coerce")
        snapshots = snapshots.dropna(subset=["scan_time_utc", "market_id", "selection_id", "best_back"])
        snapshots["market_id"] = snapshots["market_id"].astype(str)
        snapshots["selection_id"] = pd.to_numeric(snapshots["selection_id"], errors="coerce").fillna(0).astype("int64")
        for col in ["best_back", "best_lay", "spread_ticks", "back_size", "lay_size", "total_matched", "minutes_to_start"]:
            if col in snapshots.columns:
                snapshots[col] = pd.to_numeric(snapshots[col], errors="coerce")
        snapshots["visible_depth"] = snapshots.get("back_size", 0).fillna(0) + snapshots.get("lay_size", 0).fillna(0)
        snapshots = snapshots.sort_values(["market_id", "selection_id", "scan_time_utc"])

    return trades, snapshots


def history_index(snapshots: pd.DataFrame) -> Dict[Tuple[str, int], pd.DataFrame]:
    histories = {}
    if snapshots.empty:
        return histories
    for key, group in snapshots.groupby(["market_id", "selection_id"], sort=False):
        histories[key] = group.sort_values("scan_time_utc").reset_index(drop=True)
    return histories


def entry_snapshot(history: pd.DataFrame, opened: pd.Timestamp) -> Optional[pd.Series]:
    before = history[history["scan_time_utc"] <= opened]
    if not before.empty:
        return before.iloc[-1]
    after = history[history["scan_time_utc"] > opened]
    if not after.empty:
        return after.iloc[0]
    return None


def safe_float(value: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(value):
            return default
        return float(value)
    except Exception:
        return default


def classify_window(row: Dict[str, Any], seconds: int) -> str:
    points = int(row[f"points_{seconds}s"])
    if points <= 0:
        return f"NO_DATA_{seconds}s"

    max_fav = row[f"max_favourable_ticks_{seconds}s"]
    max_adv = row[f"max_adverse_ticks_{seconds}s"]
    final = row[f"final_ticks_{seconds}s"]
    spread_widened = row[f"spread_widened_by_{seconds}s"]
    depth_fade = row[f"depth_fade_percent_{seconds}s"]
    first_tick = row[f"first_tick_move_{seconds}s"]

    if max_fav >= 1 and max_adv >= 0:
        return "EARLY_CLEAN_FAVOURABLE"
    if first_tick >= 1 and max_adv >= -1:
        return "EARLY_POSITIVE_RESPONSE"
    if max_adv <= -2 and max_fav <= 0:
        return "EARLY_NO_RELIEF_HEAVY_PRESSURE"
    if max_adv <= -1 and max_fav <= 0:
        return "EARLY_NO_RELIEF_PRESSURE"
    if spread_widened >= 2 and max_fav <= 0:
        return "EARLY_SPREAD_SHOCK_NO_RELIEF"
    if depth_fade >= 35 and max_fav <= 0:
        return "EARLY_DEPTH_FADE_NO_RELIEF"
    if final > 0:
        return "EARLY_DRIFT_BACK_TO_FAVOURABLE"
    if final < 0:
        return "EARLY_ADVERSE_BIAS"
    return "EARLY_NEUTRAL"


def risk_score(row: Dict[str, Any]) -> Tuple[int, List[str]]:
    score = 0
    reasons = []

    # 30s is strongest if data exists. Otherwise 60/90 fill in.
    for sec, weight in [(30, 1.3), (60, 1.0), (90, 0.8)]:
        if int(row.get(f"points_{sec}s", 0)) <= 0:
            continue
        max_fav = row.get(f"max_favourable_ticks_{sec}s", 0)
        max_adv = row.get(f"max_adverse_ticks_{sec}s", 0)
        spread = row.get(f"spread_widened_by_{sec}s", 0)
        fade = row.get(f"depth_fade_percent_{sec}s", 0)
        first_tick = row.get(f"first_tick_move_{sec}s", 0)
        if max_adv <= -2 and max_fav <= 0:
            score += int(35 * weight); reasons.append(f"{sec}s heavy adverse/no relief")
        elif max_adv <= -1 and max_fav <= 0:
            score += int(22 * weight); reasons.append(f"{sec}s adverse/no relief")
        if spread >= 2 and max_fav <= 0:
            score += int(18 * weight); reasons.append(f"{sec}s spread shock without relief")
        if fade >= 35 and max_fav <= 0:
            score += int(12 * weight); reasons.append(f"{sec}s depth fade without relief")
        if first_tick < 0 and max_fav <= 0:
            score += int(10 * weight); reasons.append(f"{sec}s first move adverse")

    # Strength offsets, deliberately capped.
    strength = 0
    for sec, weight in [(30, 1.2), (60, 1.0), (90, 0.7)]:
        if int(row.get(f"points_{sec}s", 0)) <= 0:
            continue
        max_fav = row.get(f"max_favourable_ticks_{sec}s", 0)
        max_adv = row.get(f"max_adverse_ticks_{sec}s", 0)
        first_tick = row.get(f"first_tick_move_{sec}s", 0)
        if max_fav >= 1 and max_adv >= 0:
            strength += int(25 * weight)
        elif first_tick >= 1 and max_adv >= -1:
            strength += int(12 * weight)

    score = max(0, min(100, score - min(strength, 35)))
    return score, reasons[:8]


def risk_band(score: int) -> str:
    if score >= 70:
        return "VERY_HIGH"
    if score >= 45:
        return "HIGH"
    if score >= 25:
        return "MEDIUM"
    return "LOW"


def analyse_trade(trade: pd.Series, history: pd.DataFrame) -> Dict[str, Any]:
    trade_id = trade.get("id")
    opened = trade["opened_time_utc"]
    entry_price = safe_float(trade.get("entry_price"))

    base = {
        "trade_id": trade_id,
        "opened_time_utc": opened,
        "closed_time_utc": trade.get("closed_time_utc"),
        "actual_result": trade.get("actual_result", ""),
        "actual_net_profit": safe_float(trade.get("actual_net_profit"), 0.0),
        "market_id": str(trade.get("market_id", "")),
        "selection_id": int(trade.get("selection_id", 0)),
        "event_name": trade.get("event_name", ""),
        "market_name": trade.get("market_name", ""),
        "runner_name": trade.get("runner_name", ""),
        "entry_price": entry_price,
        "target_exit_price": safe_float(trade.get("target_exit_price"), 0.0),
        "stop_loss_price": safe_float(trade.get("stop_loss_price"), 0.0),
        "edge_score": safe_float(trade.get("edge_score"), 0.0),
    }

    if history is None or history.empty:
        for sec in WINDOW_SECONDS:
            base.update(empty_window(sec))
        base["early_monitor_profile"] = "NO_HISTORY"
        base["early_behaviour_risk_score"] = 0
        base["early_behaviour_risk_band"] = "UNKNOWN"
        base["risk_reasons"] = ""
        return base

    entry = entry_snapshot(history, opened)
    entry_spread = safe_float(entry.get("spread_ticks"), 0.0) if entry is not None else 0.0
    entry_depth = safe_float(entry.get("visible_depth"), 0.0) if entry is not None else 0.0
    entry_total_matched = safe_float(entry.get("total_matched"), 0.0) if entry is not None else 0.0
    base["entry_spread_ticks"] = entry_spread
    base["entry_visible_depth"] = entry_depth
    base["entry_total_matched"] = entry_total_matched

    for sec in WINDOW_SECONDS:
        end = opened + pd.Timedelta(seconds=sec)
        early = history[(history["scan_time_utc"] > opened) & (history["scan_time_utc"] <= end)].copy()

        # If scan cadence is sparse, use the first future point as a proxy for the 30s window too.
        # It is marked so dashboards do not mistake it for true high-frequency data.
        sparse_proxy = False
        if early.empty:
            future = history[history["scan_time_utc"] > opened].copy()
            if not future.empty:
                first = future.iloc[[0]].copy()
                if (first.iloc[0]["scan_time_utc"] - opened).total_seconds() <= max(sec, 95):
                    early = first
                    sparse_proxy = True

        if early.empty:
            base.update(empty_window(sec))
            base[f"sparse_proxy_{sec}s"] = False
            continue

        prices = early["best_back"].astype(float).tolist()
        moves = [ticks_moved(entry_price, p) for p in prices]
        first_move = moves[0]
        max_fav = int(max(moves))
        max_adv = int(min(moves))
        final_move = int(moves[-1])
        spread_now = safe_float(early["spread_ticks"].max(), entry_spread)
        spread_widened = round(spread_now - entry_spread, 2)
        min_depth = safe_float(early["visible_depth"].min(), entry_depth)
        depth_fade = 0.0
        if entry_depth > 0:
            depth_fade = round(max(0.0, (entry_depth - min_depth) / entry_depth * 100.0), 1)
        max_total = safe_float(early["total_matched"].max(), entry_total_matched)
        matched_growth = round(max_total - entry_total_matched, 2)
        time_to_first_point = round((early.iloc[0]["scan_time_utc"] - opened).total_seconds(), 1)

        base.update({
            f"points_{sec}s": len(early),
            f"sparse_proxy_{sec}s": sparse_proxy,
            f"first_tick_move_{sec}s": first_move,
            f"max_favourable_ticks_{sec}s": max_fav,
            f"max_adverse_ticks_{sec}s": max_adv,
            f"final_ticks_{sec}s": final_move,
            f"spread_widened_by_{sec}s": spread_widened,
            f"depth_fade_percent_{sec}s": depth_fade,
            f"matched_growth_{sec}s": matched_growth,
            f"seconds_to_first_point_{sec}s": time_to_first_point,
        })

    for sec in WINDOW_SECONDS:
        base[f"class_{sec}s"] = classify_window(base, sec)

    score, reasons = risk_score(base)
    base["early_behaviour_risk_score"] = score
    base["early_behaviour_risk_band"] = risk_band(score)
    base["risk_reasons"] = "; ".join(reasons)

    c90 = base.get("class_90s", "")
    c60 = base.get("class_60s", "")
    c30 = base.get("class_30s", "")
    if "CLEAN_FAVOURABLE" in (c30, c60, c90):
        profile = "FAST_EARLY_CLEAN_RESPONSE"
    elif "NO_RELIEF_HEAVY_PRESSURE" in c30 or "NO_RELIEF_HEAVY_PRESSURE" in c60 or "NO_RELIEF_HEAVY_PRESSURE" in c90:
        profile = "EARLY_HEAVY_NO_RELIEF_DANGER"
    elif "NO_RELIEF_PRESSURE" in c30 or "NO_RELIEF_PRESSURE" in c60 or "NO_RELIEF_PRESSURE" in c90:
        profile = "EARLY_NO_RELIEF_DANGER"
    elif "SPREAD_SHOCK" in c30 or "SPREAD_SHOCK" in c60 or "SPREAD_SHOCK" in c90:
        profile = "EARLY_SPREAD_SHOCK_DANGER"
    elif "POSITIVE_RESPONSE" in c30 or "POSITIVE_RESPONSE" in c60 or "POSITIVE_RESPONSE" in c90:
        profile = "EARLY_POSITIVE_RESPONSE"
    elif c90 == "EARLY_ADVERSE_BIAS":
        profile = "EARLY_ADVERSE_BIAS"
    elif c90.startswith("NO_DATA"):
        profile = "NO_EARLY_DATA"
    else:
        profile = "EARLY_NEUTRAL_OR_MIXED"
    base["early_monitor_profile"] = profile
    return base


def empty_window(sec: int) -> Dict[str, Any]:
    return {
        f"points_{sec}s": 0,
        f"sparse_proxy_{sec}s": False,
        f"first_tick_move_{sec}s": 0,
        f"max_favourable_ticks_{sec}s": 0,
        f"max_adverse_ticks_{sec}s": 0,
        f"final_ticks_{sec}s": 0,
        f"spread_widened_by_{sec}s": 0,
        f"depth_fade_percent_{sec}s": 0,
        f"matched_growth_{sec}s": 0,
        f"seconds_to_first_point_{sec}s": None,
    }


def bool_series(df: pd.DataFrame, condition: pd.Series) -> pd.Series:
    return condition.fillna(False).astype(bool)


def make_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    rows = []
    for profile, group in detail.groupby("early_monitor_profile"):
        rows.append(summary_row(profile, group))
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["avg_actual_pnl", "target_rate", "trades"], ascending=[False, False, False])
    return out


def summary_row(name: str, group: pd.DataFrame) -> Dict[str, Any]:
    trades = len(group)
    target = (group["actual_result"].astype(str) == "TARGET_HIT").mean() * 100 if trades else 0
    stop = (group["actual_result"].astype(str) == "STOP_HIT").mean() * 100 if trades else 0
    return {
        "early_monitor_profile": name,
        "trades": trades,
        "target_rate": round(target, 1),
        "stop_rate": round(stop, 1),
        "avg_actual_pnl": round(group.get("actual_net_profit", pd.Series([0])).fillna(0).mean(), 3),
        "total_actual_pnl": round(group.get("actual_net_profit", pd.Series([0])).fillna(0).sum(), 2),
        "avg_risk_score": round(group["early_behaviour_risk_score"].mean(), 1),
        "avg_mfe_90s": round(group["max_favourable_ticks_90s"].mean(), 2),
        "avg_mae_90s": round(group["max_adverse_ticks_90s"].mean(), 2),
        "avg_spread_widened_90s": round(group["spread_widened_by_90s"].mean(), 2),
        "avg_depth_fade_90s": round(group["depth_fade_percent_90s"].mean(), 1),
        "sparse_proxy_rate_90s": round(group["sparse_proxy_90s"].mean() * 100, 1),
    }


def make_window_summary(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    rows = []
    for sec in WINDOW_SECONDS:
        col = f"class_{sec}s"
        for klass, group in detail.groupby(col):
            name = f"{sec}s::{klass}"
            r = summary_row(name, group)
            r["window_seconds"] = sec
            r["window_class"] = klass
            rows.append(r)
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["window_seconds", "avg_actual_pnl", "target_rate"], ascending=[True, False, False])
    return out


def make_rule_diagnostics(detail: pd.DataFrame) -> pd.DataFrame:
    if detail.empty:
        return pd.DataFrame()
    rules = {
        "30s_no_relief_pressure": bool_series(detail, (detail["max_adverse_ticks_30s"] <= -1) & (detail["max_favourable_ticks_30s"] <= 0)),
        "60s_no_relief_pressure": bool_series(detail, (detail["max_adverse_ticks_60s"] <= -1) & (detail["max_favourable_ticks_60s"] <= 0)),
        "90s_no_relief_pressure": bool_series(detail, (detail["max_adverse_ticks_90s"] <= -1) & (detail["max_favourable_ticks_90s"] <= 0)),
        "90s_heavy_no_relief": bool_series(detail, (detail["max_adverse_ticks_90s"] <= -2) & (detail["max_favourable_ticks_90s"] <= 0)),
        "90s_clean_favourable": bool_series(detail, (detail["max_favourable_ticks_90s"] >= 1) & (detail["max_adverse_ticks_90s"] >= 0)),
        "90s_spread_widened_2_plus": bool_series(detail, detail["spread_widened_by_90s"] >= 2),
        "90s_depth_fade_35_plus": bool_series(detail, detail["depth_fade_percent_90s"] >= 35),
        "90s_low_risk": bool_series(detail, detail["early_behaviour_risk_band"] == "LOW"),
        "90s_high_or_very_high_risk": bool_series(detail, detail["early_behaviour_risk_band"].isin(["HIGH", "VERY_HIGH"])),
    }
    overall_target = (detail["actual_result"].astype(str) == "TARGET_HIT").mean() * 100
    overall_stop = (detail["actual_result"].astype(str) == "STOP_HIT").mean() * 100
    rows = []
    for name, mask in rules.items():
        group = detail[mask].copy()
        rest = detail[~mask].copy()
        if group.empty:
            continue
        target = (group["actual_result"].astype(str) == "TARGET_HIT").mean() * 100
        stop = (group["actual_result"].astype(str) == "STOP_HIT").mean() * 100
        rows.append({
            "rule": name,
            "trades": len(group),
            "kept_pct": round(len(group) / len(detail) * 100, 1),
            "target_rate": round(target, 1),
            "target_rate_lift": round(target - overall_target, 1),
            "stop_rate": round(stop, 1),
            "stop_rate_change": round(stop - overall_stop, 1),
            "avg_actual_pnl": round(group["actual_net_profit"].fillna(0).mean(), 3),
            "total_actual_pnl": round(group["actual_net_profit"].fillna(0).sum(), 2),
            "avg_risk_score": round(group["early_behaviour_risk_score"].mean(), 1),
            "outside_target_rate": round((rest["actual_result"].astype(str) == "TARGET_HIT").mean() * 100, 1) if not rest.empty else 0,
            "outside_avg_pnl": round(rest["actual_net_profit"].fillna(0).mean(), 3) if not rest.empty else 0,
        })
    out = pd.DataFrame(rows)
    if not out.empty:
        out = out.sort_values(["avg_actual_pnl", "target_rate_lift"], ascending=[False, False])
    return out


def make_recommendations(detail: pd.DataFrame, summary: pd.DataFrame, rules: pd.DataFrame) -> Dict[str, Any]:
    rec: Dict[str, Any] = {
        "generated_from": VERSION,
        "note": "Research-only early behaviour monitoring. Do not apply to scanner/paper exits without repeated validation.",
        "trades_analysed": int(len(detail)),
        "guardrails": [
            "Use early behaviour findings as research evidence only until repeated across several days.",
            "Do not activate early scratch/exit logic from a small sample.",
            "Sparse scan cadence can blur 30-second conclusions. Prefer 60/90-second evidence unless scan frequency improves.",
            "Inspect replay examples before turning any monitor rule into real management logic.",
        ],
    }
    if not summary.empty:
        rec["best_profiles"] = summary.sort_values(["avg_actual_pnl", "target_rate"], ascending=[False, False]).head(5).to_dict(orient="records")
        rec["risk_profiles"] = summary.sort_values(["avg_actual_pnl", "target_rate"], ascending=[True, True]).head(5).to_dict(orient="records")
    if not rules.empty:
        rec["best_rules"] = rules.sort_values(["avg_actual_pnl", "target_rate_lift"], ascending=[False, False]).head(5).to_dict(orient="records")
        rec["danger_rules"] = rules.sort_values(["avg_actual_pnl", "target_rate_lift"], ascending=[True, True]).head(5).to_dict(orient="records")
    return rec


def main() -> None:
    trades, snapshots = load_tables()
    histories = history_index(snapshots)

    rows: List[Dict[str, Any]] = []
    if not trades.empty:
        for _, trade in trades.iterrows():
            key = (str(trade["market_id"]), int(trade["selection_id"]))
            rows.append(analyse_trade(trade, histories.get(key, pd.DataFrame())))

    detail = pd.DataFrame(rows)
    summary = make_summary(detail)
    window_summary = make_window_summary(detail)
    rules = make_rule_diagnostics(detail)
    recommendations = make_recommendations(detail, summary, rules)

    write_output(detail, DETAIL_CSV)
    write_output(summary, SUMMARY_CSV)
    write_output(window_summary, WINDOW_SUMMARY_CSV)
    write_output(rules, RULES_CSV)
    write_json(recommendations, RECOMMENDATIONS_JSON)

    print("\n" + "=" * 80)
    print("EARLY BEHAVIOUR MONITORING v12.7")
    print("=" * 80)
    print(f"Trades analysed: {len(detail)}")
    print(f"Profile rows: {len(summary)}")
    print(f"Window class rows: {len(window_summary)}")
    print(f"Rule diagnostic rows: {len(rules)}")

    if not summary.empty:
        print("\nBest early profiles:")
        print(summary.head(8).to_string(index=False))
    if not rules.empty:
        print("\nEarly behaviour rules:")
        print(rules.head(12).to_string(index=False))

    print("\nSaved:")
    for f in [DETAIL_CSV, SUMMARY_CSV, WINDOW_SUMMARY_CSV, RULES_CSV, RECOMMENDATIONS_JSON]:
        print(f"- {f}")


if __name__ == "__main__":
    main()
