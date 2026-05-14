from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any, Dict

import pandas as pd

try:
    from utils.ticks import tick_index, move_ticks
except ImportError:
    # Fallback for accidental old-folder running. Humanity survives, barely.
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


DB_PATH = "betfair_trading_lab.db"
RECOMMENDATION_FILE = "strategy_recommendation.json"
LIVE_WEIGHTS_FILE = "live_component_weights.json"

QUALITY_CANDIDATES_CSV = "quality_candidates.csv"
QUALITY_SUMMARY_CSV = "quality_score_summary.csv"

DEFAULT_COMPONENT_WEIGHTS = {
    "adaptive_time_score": 1.00,
    "adaptive_odds_score": 1.00,
    "spread_score": 1.00,
    "liquidity_score": 1.00,
    "depth_score": 1.00,
    "momentum_score": 1.00,
    "acceleration_score": 1.00,
    "profit_score": 1.00,
}


def parse_time_window(name: str):
    try:
        high, _, low = str(name).split("_")
        return float(low), float(high)
    except Exception:
        return None


def parse_odds_band(name: str):
    try:
        low, _, high = str(name).split("_")
        return float(low), float(high)
    except Exception:
        return None


def connect():
    return sqlite3.connect(DB_PATH, timeout=20, check_same_thread=False)


def load_recommendation():
    if not Path(RECOMMENDATION_FILE).exists():
        return {}
    try:
        return json.loads(Path(RECOMMENDATION_FILE).read_text(encoding="utf-8"))
    except Exception:
        return {}


def load_component_weights() -> Dict[str, float]:
    weights = DEFAULT_COMPONENT_WEIGHTS.copy()
    p = Path(LIVE_WEIGHTS_FILE)
    if not p.exists():
        return weights
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        incoming = data.get("component_weights", {}) if isinstance(data, dict) else {}
        for key in weights:
            if key in incoming:
                weights[key] = max(0.75, min(1.25, float(incoming[key])))
    except Exception:
        return weights
    return weights


def w(component: str, weights: Dict[str, float]) -> float:
    return float(weights.get(component, 1.0))


def load_snapshots() -> pd.DataFrame:
    if not Path(DB_PATH).exists():
        raise SystemExit("Database not found.")

    conn = connect()
    tables = pd.read_sql_query(
        "SELECT name FROM sqlite_master WHERE type='table'",
        conn,
    )["name"].tolist()

    if "price_snapshots" not in tables:
        raise SystemExit("price_snapshots table not found.")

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
    df["two_scans_ago_back"] = df.groupby(["market_id", "selection_id"])["best_back"].shift(2)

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
            return tick_index(float(prev)) - tick_index(float(cur))
        except Exception:
            return 0

    def acceleration(row):
        two = row["two_scans_ago_back"]
        prev = row["previous_best_back"]
        cur = row["best_back"]
        if pd.isna(two) or pd.isna(prev) or pd.isna(cur):
            return 0
        try:
            first_move = tick_index(float(two)) - tick_index(float(prev))
            second_move = tick_index(float(prev)) - tick_index(float(cur))
            return second_move - first_move
        except Exception:
            return 0

    df["price_direction"] = df.apply(direction, axis=1)
    df["momentum_ticks"] = df.apply(momentum, axis=1)
    df["acceleration_ticks"] = df.apply(acceleration, axis=1)
    df["spread_percent"] = ((df["best_lay"] - df["best_back"]) / df["best_back"] * 100).round(2)

    return df


def weighted_score(value: float, component: str, weights: Dict[str, float]) -> float:
    return float(value) * w(component, weights)


def score_row(row, recommendation: Dict[str, Any], weights: Dict[str, float]):
    best_window = recommendation.get("best_window")
    best_odds_band = recommendation.get("best_odds_band")

    reasons = []
    penalties = []
    weight_notes = []

    adaptive_time_base = 0
    if best_window:
        parsed = parse_time_window(best_window)
        if parsed:
            low, high = parsed
            mins = row.get("minutes_to_start", 999)
            if low <= mins <= high:
                adaptive_time_base = 25
                reasons.append(f"best time window {best_window}")
            elif (low - 5) <= mins <= (high + 5):
                adaptive_time_base = 12
                reasons.append(f"near best time window {best_window}")
    adaptive_time_score = weighted_score(adaptive_time_base, "adaptive_time_score", weights)

    adaptive_odds_base = 0
    if best_odds_band:
        parsed = parse_odds_band(best_odds_band)
        if parsed:
            low, high = parsed
            odds = row.get("best_back", 0)
            if low <= odds <= high:
                adaptive_odds_base = 25
                reasons.append(f"best odds band {best_odds_band}")
            elif (low * 0.85) <= odds <= (high * 1.15):
                adaptive_odds_base = 10
                reasons.append(f"near best odds band {best_odds_band}")
    adaptive_odds_score = weighted_score(adaptive_odds_base, "adaptive_odds_score", weights)

    spread_ticks = row.get("spread_ticks", 999)
    spread_percent = row.get("spread_percent", 999)
    if spread_ticks <= 1:
        spread_base = 15
        reasons.append("one-tick spread")
    elif spread_ticks <= 2:
        spread_base = 7
        reasons.append("two-tick spread")
    else:
        spread_base = 0
        penalties.append("wide spread")

    if spread_percent > 5:
        spread_base -= 8
        penalties.append("high spread percent")
    spread_score = weighted_score(spread_base, "spread_score", weights)

    total_matched = row.get("total_matched", 0) or 0
    if total_matched >= 20000:
        liquidity_base = 15
        reasons.append("very strong liquidity")
    elif total_matched >= 10000:
        liquidity_base = 12
        reasons.append("strong liquidity")
    elif total_matched >= 5000:
        liquidity_base = 8
        reasons.append("decent liquidity")
    elif total_matched >= 1000:
        liquidity_base = 4
        reasons.append("some liquidity")
    else:
        liquidity_base = 0
        penalties.append("weak liquidity")
    liquidity_score = weighted_score(liquidity_base, "liquidity_score", weights)

    back_size = row.get("back_size", 0) or 0
    lay_size = row.get("lay_size", 0) or 0
    depth_base = min((back_size + lay_size) / 10, 10)
    if depth_base >= 7:
        reasons.append("good visible depth")
    elif depth_base < 3:
        penalties.append("weak visible depth")
    depth_score = weighted_score(depth_base, "depth_score", weights)

    momentum = row.get("momentum_ticks", 0) or 0
    acceleration = row.get("acceleration_ticks", 0) or 0
    direction = row.get("price_direction", "new")

    if direction == "shortening" and momentum >= 2:
        momentum_base = 18
        reasons.append("strong shortening")
    elif direction == "shortening" and momentum >= 1:
        momentum_base = 10
        reasons.append("positive shortening")
    elif direction == "flat":
        momentum_base = 2
        penalties.append("flat price")
    else:
        momentum_base = -15
        penalties.append("drifting or new")
    momentum_score = weighted_score(momentum_base, "momentum_score", weights)

    if acceleration > 0:
        acceleration_base = 8
        reasons.append("accelerating shortening")
    elif acceleration == 0:
        acceleration_base = 0
    else:
        acceleration_base = -6
        penalties.append("momentum slowing")
    acceleration_score = weighted_score(acceleration_base, "acceleration_score", weights)

    target = move_ticks(float(row["best_back"]), 1, "down")
    projected_profit = 0.0
    profit_base = 0
    if target:
        stake = 10.0
        hedge_lay_stake = round((stake * row["best_back"]) / target, 2)
        gross = round(hedge_lay_stake - stake, 2)
        projected_profit = round(gross - max(gross, 0) * 0.02, 2)

        if projected_profit >= 0.75:
            profit_base = 10
            reasons.append("good one-tick profit")
        elif projected_profit >= 0.25:
            profit_base = 6
            reasons.append("acceptable one-tick profit")
        elif projected_profit > 0:
            profit_base = 2
        else:
            penalties.append("tiny projected profit")
    profit_score = weighted_score(profit_base, "profit_score", weights)

    for component in DEFAULT_COMPONENT_WEIGHTS:
        if abs(w(component, weights) - 1.0) >= 0.001:
            weight_notes.append(f"{component} x{w(component, weights):.2f}")

    quality_score = (
        adaptive_time_score +
        adaptive_odds_score +
        spread_score +
        liquidity_score +
        depth_score +
        momentum_score +
        acceleration_score +
        profit_score
    )

    quality_score = round(max(0, min(100, quality_score)), 1)

    if quality_score >= 75:
        grade = "A"
    elif quality_score >= 65:
        grade = "B"
    elif quality_score >= 55:
        grade = "C"
    elif quality_score >= 45:
        grade = "D"
    else:
        grade = "REJECT"

    return {
        "quality_score": quality_score,
        "quality_grade": grade,
        "adaptive_time_score": round(adaptive_time_score, 1),
        "adaptive_odds_score": round(adaptive_odds_score, 1),
        "spread_score": round(spread_score, 1),
        "liquidity_score": round(liquidity_score, 1),
        "depth_score": round(depth_score, 1),
        "momentum_score": round(momentum_score, 1),
        "acceleration_score": round(acceleration_score, 1),
        "profit_score": round(profit_score, 1),
        "projected_one_tick_profit": projected_profit,
        "positive_reasons": "; ".join(reasons),
        "negative_reasons": "; ".join(penalties),
        "weight_notes": "; ".join(weight_notes),
    }


def main():
    recommendation = load_recommendation()
    weights = load_component_weights()
    df = load_snapshots()

    if df.empty:
        raise SystemExit("No snapshot data found.")

    df = add_momentum(df)

    rows = []
    for _, row in df.iterrows():
        if pd.isna(row.get("best_back")) or pd.isna(row.get("best_lay")):
            continue

        # Basic sanity filter only. This engine is meant to find near-misses too.
        if row["best_back"] < 1.5 or row["best_back"] > 30:
            continue
        if row.get("minutes_to_start", 999) < 3 or row.get("minutes_to_start", 999) > 90:
            continue

        scores = score_row(row, recommendation, weights)

        out = {
            "scan_time_utc": row.get("scan_time_utc"),
            "event_name": row.get("event_name", ""),
            "market_name": row.get("market_name", ""),
            "runner_name": row.get("runner_name", ""),
            "minutes_to_start": row.get("minutes_to_start"),
            "best_back": row.get("best_back"),
            "best_lay": row.get("best_lay"),
            "spread_ticks": row.get("spread_ticks"),
            "spread_percent": row.get("spread_percent"),
            "back_size": row.get("back_size"),
            "lay_size": row.get("lay_size"),
            "total_matched": row.get("total_matched"),
            "price_direction": row.get("price_direction"),
            "momentum_ticks": row.get("momentum_ticks"),
            "acceleration_ticks": row.get("acceleration_ticks"),
            "market_id": row.get("market_id"),
            "selection_id": row.get("selection_id"),
        }
        out.update(scores)
        rows.append(out)

    result = pd.DataFrame(rows)

    if not result.empty:
        result = result.sort_values(["quality_score", "total_matched"], ascending=[False, False])

    result.to_csv(QUALITY_CANDIDATES_CSV, index=False)

    if result.empty:
        summary = pd.DataFrame()
    else:
        summary = (
            result.groupby("quality_grade")
            .agg(
                count=("quality_grade", "count"),
                avg_quality=("quality_score", "mean"),
                avg_profit=("projected_one_tick_profit", "mean"),
                avg_liquidity=("total_matched", "mean"),
            )
            .reset_index()
            .sort_values("avg_quality", ascending=False)
        )
        summary["avg_quality"] = summary["avg_quality"].round(1)
        summary["avg_profit"] = summary["avg_profit"].round(3)
        summary["avg_liquidity"] = summary["avg_liquidity"].round(1)

    summary.to_csv(QUALITY_SUMMARY_CSV, index=False)

    print("\n" + "=" * 80)
    print("CANDIDATE QUALITY SCORING v11 - DYNAMIC PAPER WEIGHTS")
    print("=" * 80)
    print("Active component weights:")
    for component, value in weights.items():
        print(f"  {component}: {value}")

    if result.empty:
        print("No quality candidates generated.")
    else:
        print("\nTop 20 quality candidates:")
        print(result.head(20)[[
            "quality_grade", "quality_score", "event_name", "market_name",
            "runner_name", "minutes_to_start", "best_back", "spread_ticks",
            "momentum_ticks", "acceleration_ticks", "projected_one_tick_profit",
            "positive_reasons", "negative_reasons", "weight_notes"
        ]].to_string(index=False))

    print(f"\nSaved candidates to {QUALITY_CANDIDATES_CSV}")
    print(f"Saved summary to {QUALITY_SUMMARY_CSV}")


if __name__ == "__main__":
    main()
