
from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Dict, List, Any, Optional

import numpy as np
import pandas as pd


TOOL = "UK/IRE Performance Lab v16.9"
MODE = "RESEARCH_ONLY_NO_LIVE_BETTING"
DELAYS_SECONDS = [0, 15, 30, 45, 60, 90]
TARGET_TICKS = 1.0
STOP_TICKS = -2.0


def _safe_float(v, default=np.nan):
    try:
        if v is None or v == "":
            return default
        return float(v)
    except Exception:
        return default


def _json_clean(obj):
    """Replace NaN/inf with None so JSON output is standards-compliant."""
    if isinstance(obj, dict):
        return {k: _json_clean(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_json_clean(v) for v in obj]
    if isinstance(obj, float):
        if math.isnan(obj) or math.isinf(obj):
            return None
        return round(obj, 4)
    if isinstance(obj, (np.floating,)):
        v = float(obj)
        if math.isnan(v) or math.isinf(v):
            return None
        return round(v, 4)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    return obj


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        return pd.DataFrame()
    return pd.read_csv(path)


def _bucket_odds(price: float) -> str:
    p = _safe_float(price)
    if pd.isna(p): return "unknown"
    if p < 1.8: return "<1.8"
    if p < 3: return "1.8-3"
    if p < 6: return "3-6"
    if p < 10: return "6-10"
    if p < 20: return "10-20"
    return "20+"


def _bucket_time(minutes: float) -> str:
    m = _safe_float(minutes)
    if pd.isna(m): return "unknown"
    if m < 2: return "0-2m"
    if m < 5: return "2-5m"
    if m < 10: return "5-10m"
    if m < 20: return "10-20m"
    if m < 30: return "20-30m"
    if m < 45: return "30-45m"
    if m < 60: return "45-60m"
    if m < 90: return "60-90m"
    return "90m+"


def _bucket_spread(spread: float) -> str:
    s = _safe_float(spread)
    if pd.isna(s): return "unknown"
    if s <= 1: return "0-1"
    if s <= 2: return "2"
    if s <= 4: return "3-4"
    if s <= 6: return "5-6"
    return "7+"


def _load_confirmation(exports_dir: Path) -> pd.DataFrame:
    p = exports_dir / "uk_ire_confirmation_candidates_v16_8.csv"
    return _read_csv(p)


def simulate_delayed_entries(exports_dir: Path) -> pd.DataFrame:
    detail = _read_csv(exports_dir / "trade_replay_detail.csv")
    summary = _read_csv(exports_dir / "trade_replay_summary.csv")
    lifecycle = _read_csv(exports_dir / "trade_lifecycle_detail.csv")
    conf = _load_confirmation(exports_dir)

    if detail.empty:
        return pd.DataFrame()

    required = {"trade_id", "minutes_since_entry", "current_best_back", "spread_ticks",
                "total_matched", "momentum_ticks_step", "tick_move_from_entry"}
    missing = sorted(required - set(detail.columns))
    if missing:
        raise ValueError(f"trade_replay_detail.csv is missing required columns: {missing}")

    detail = detail.copy()
    for col in ["trade_id", "minutes_since_entry", "current_best_back", "spread_ticks",
                "total_matched", "momentum_ticks_step", "tick_move_from_entry"]:
        detail[col] = pd.to_numeric(detail[col], errors="coerce")

    rows: List[Dict[str, Any]] = []
    summary_ix = summary.set_index("trade_id").to_dict("index") if not summary.empty and "trade_id" in summary else {}
    life_ix = lifecycle.set_index("trade_id").to_dict("index") if not lifecycle.empty and "trade_id" in lifecycle else {}
    conf_ix = conf.set_index("trade_id").to_dict("index") if not conf.empty and "trade_id" in conf else {}

    for trade_id, g in detail.sort_values(["trade_id", "minutes_since_entry"]).groupby("trade_id"):
        g = g.dropna(subset=["minutes_since_entry", "tick_move_from_entry"])
        if g.empty:
            continue

        meta = {}
        meta.update(summary_ix.get(trade_id, {}))
        meta.update(life_ix.get(trade_id, {}))
        meta.update(conf_ix.get(trade_id, {}))

        actual_profit = _safe_float(meta.get("actual_net_profit", meta.get("actual_profit", np.nan)))
        actual_result = meta.get("actual_result", "")
        original_first_hit = meta.get("first_hit", "")
        event_name = meta.get("event_name", g.iloc[0].get("event_name", ""))
        market_name = meta.get("market_name", g.iloc[0].get("market_name", ""))
        runner_name = meta.get("runner_name", g.iloc[0].get("runner_name", ""))
        base_entry_price = _safe_float(meta.get("entry_price", g.iloc[0].get("entry_price", np.nan)))
        base_odds_band = _bucket_odds(base_entry_price)

        for delay_s in DELAYS_SECONDS:
            delay_m = delay_s / 60.0
            entry_candidates = g[g["minutes_since_entry"] >= delay_m]
            if entry_candidates.empty:
                continue
            entry_row = entry_candidates.iloc[0]
            future = g[g["minutes_since_entry"] >= entry_row["minutes_since_entry"]].copy()
            if future.empty:
                continue

            base_tick = _safe_float(entry_row.get("tick_move_from_entry", 0.0), 0.0)
            future["ticks_after_delayed_entry"] = future["tick_move_from_entry"] - base_tick

            max_fav = float(future["ticks_after_delayed_entry"].max())
            max_adv = float(future["ticks_after_delayed_entry"].min())
            final_ticks = float(future["ticks_after_delayed_entry"].iloc[-1])

            hit_target = bool((future["ticks_after_delayed_entry"] >= TARGET_TICKS).any())
            hit_stop = bool((future["ticks_after_delayed_entry"] <= STOP_TICKS).any())

            target_time = np.nan
            stop_time = np.nan
            first_hit = "NO_HIT"
            if hit_target:
                target_time = float(future.loc[future["ticks_after_delayed_entry"] >= TARGET_TICKS, "minutes_since_entry"].iloc[0] - entry_row["minutes_since_entry"])
            if hit_stop:
                stop_time = float(future.loc[future["ticks_after_delayed_entry"] <= STOP_TICKS, "minutes_since_entry"].iloc[0] - entry_row["minutes_since_entry"])
            if hit_target and hit_stop:
                first_hit = "TARGET_FIRST" if target_time <= stop_time else "STOP_FIRST"
            elif hit_target:
                first_hit = "TARGET_ONLY"
            elif hit_stop:
                first_hit = "STOP_ONLY"

            next_rows = future.iloc[:3]
            persistence_scans = int((next_rows["momentum_ticks_step"].fillna(0) > 0).sum())
            spread_entry = _safe_float(entry_row.get("spread_ticks"))
            spread_min_next = _safe_float(next_rows["spread_ticks"].min())
            spread_improving = bool(pd.notna(spread_entry) and pd.notna(spread_min_next) and spread_min_next <= spread_entry)
            liq_entry = _safe_float(entry_row.get("total_matched"))
            liq_later = _safe_float(next_rows["total_matched"].max())
            liquidity_expanding = bool(pd.notna(liq_entry) and pd.notna(liq_later) and liq_later >= liq_entry)

            # Conservative estimated outcome for one-tick target and two-tick stop.
            estimated_ticks = TARGET_TICKS if first_hit in ("TARGET_FIRST", "TARGET_ONLY") else (STOP_TICKS if first_hit in ("STOP_FIRST", "STOP_ONLY") else final_ticks)

            entry_score = 0
            entry_score += 35 if spread_entry <= 1 else 20 if spread_entry <= 2 else 5 if spread_entry <= 4 else -15
            entry_score += 20 if persistence_scans >= 2 else 10 if persistence_scans == 1 else -10
            entry_score += 15 if spread_improving else -5
            entry_score += 15 if liquidity_expanding else -5
            entry_score += 15 if max_adv > -2 else -10
            entry_score = max(0, min(100, entry_score))

            if spread_entry > 4:
                recommendation = "BLOCK_WIDE_SPREAD"
            elif entry_score >= 70 and first_hit in ("TARGET_FIRST", "TARGET_ONLY"):
                recommendation = "DELAYED_ENTRY_CANDIDATE"
            elif entry_score >= 55:
                recommendation = "WATCH_CONFIRMATION"
            else:
                recommendation = "REJECT_WEAK_CONFIRMATION"

            rows.append({
                "trade_id": int(trade_id),
                "delay_seconds": int(delay_s),
                "event_name": event_name,
                "market_name": market_name,
                "runner_name": runner_name,
                "base_entry_price": base_entry_price,
                "odds_band_v16_9": base_odds_band,
                "time_bucket_at_original_entry": _bucket_time(_safe_float(meta.get("minutes_to_start", np.nan))),
                "entry_minutes_after_original": round(float(entry_row["minutes_since_entry"]), 3),
                "delayed_entry_price": _safe_float(entry_row.get("current_best_back")),
                "entry_spread_ticks": spread_entry,
                "spread_band_v16_9": _bucket_spread(spread_entry),
                "entry_total_matched": liq_entry,
                "persistence_scans_next3": persistence_scans,
                "spread_improving_next3": spread_improving,
                "liquidity_expanding_next3": liquidity_expanding,
                "delayed_target_hit": hit_target,
                "delayed_stop_hit": hit_stop,
                "delayed_first_hit": first_hit,
                "time_to_target_after_delay": target_time,
                "time_to_stop_after_delay": stop_time,
                "max_favourable_ticks_after_delay": max_fav,
                "max_adverse_ticks_after_delay": max_adv,
                "final_ticks_after_delay": final_ticks,
                "estimated_ticks_after_delay": estimated_ticks,
                "entry_quality_score_v16_9": round(entry_score, 3),
                "entry_recommendation_v16_9": recommendation,
                "actual_result": actual_result,
                "actual_profit": actual_profit,
                "original_first_hit": original_first_hit,
            })

    return pd.DataFrame(rows)


def build_gate_summary(sim: pd.DataFrame) -> pd.DataFrame:
    if sim.empty:
        return pd.DataFrame()
    group_cols = ["delay_seconds", "entry_recommendation_v16_9", "odds_band_v16_9", "spread_band_v16_9"]
    agg = sim.groupby(group_cols, dropna=False).agg(
        rows=("trade_id", "count"),
        trades=("trade_id", "nunique"),
        avg_entry_quality_score=("entry_quality_score_v16_9", "mean"),
        target_rate=("delayed_target_hit", lambda s: 100 * s.mean()),
        stop_rate=("delayed_stop_hit", lambda s: 100 * s.mean()),
        target_first_rate=("delayed_first_hit", lambda s: 100 * s.isin(["TARGET_FIRST","TARGET_ONLY"]).mean()),
        avg_estimated_ticks=("estimated_ticks_after_delay", "mean"),
        avg_final_ticks=("final_ticks_after_delay", "mean"),
        avg_mfe_ticks=("max_favourable_ticks_after_delay", "mean"),
        avg_mae_ticks=("max_adverse_ticks_after_delay", "mean"),
        avg_spread=("entry_spread_ticks", "mean"),
        liquidity_expansion_rate=("liquidity_expanding_next3", lambda s: 100 * s.mean()),
        spread_improvement_rate=("spread_improving_next3", lambda s: 100 * s.mean()),
    ).reset_index()
    agg["segment_score_v16_9"] = (
        agg["target_first_rate"] * 0.35
        - agg["stop_rate"] * 0.20
        + agg["avg_estimated_ticks"] * 8
        + agg["avg_entry_quality_score"] * 0.25
        + agg["liquidity_expansion_rate"] * 0.08
        + agg["spread_improvement_rate"] * 0.08
    )
    num_cols = agg.select_dtypes(include=[np.number]).columns
    agg[num_cols] = agg[num_cols].round(3)
    return agg.sort_values(["segment_score_v16_9", "rows"], ascending=[False, False])


def build_dashboard_summary(exports_dir: Path, sim: pd.DataFrame, gate: pd.DataFrame) -> Dict[str, Any]:
    closed = _read_csv(exports_dir / "paper_trades_closed_v16.csv")
    summary = _read_csv(exports_dir / "paper_trades_summary_v16.csv")
    payload: Dict[str, Any] = {
        "tool": TOOL,
        "mode": MODE,
        "status": "NO_DATA" if sim.empty else "READY",
        "source_rows": int(len(sim)),
        "paper_trade_summary": {},
        "delayed_entry_overview": {},
        "top_delayed_entry_segments": [],
        "suppression_findings": {},
        "dashboard_recommendations": [
            "Add paper-trade summary cards: closed P/L, hit rate, open risk, confirmed-vs-blocked pool.",
            "Add a delayed-entry tab showing best delay/time/odds/spread segments.",
            "Add a market-structure warning card for wide-spread and stop-first regimes.",
            "Keep all v16.9 outputs research-only until walk-forward testing proves net profitability after commission.",
        ],
    }
    if not summary.empty:
        payload["paper_trade_summary"] = summary.to_dict("records")
    if not closed.empty and "profit" in closed:
        payload["closed_trade_metrics"] = {
            "rows": int(len(closed)),
            "profit": float(pd.to_numeric(closed["profit"], errors="coerce").sum()),
            "avg_profit": float(pd.to_numeric(closed["profit"], errors="coerce").mean()),
            "wins": int((pd.to_numeric(closed["profit"], errors="coerce") > 0).sum()),
            "losses": int((pd.to_numeric(closed["profit"], errors="coerce") <= 0).sum()),
        }
    if not sim.empty:
        payload["delayed_entry_overview"] = {
            "simulated_entry_rows": int(len(sim)),
            "trades": int(sim["trade_id"].nunique()),
            "best_delay_by_avg_estimated_ticks": {},
            "recommendation_counts": sim["entry_recommendation_v16_9"].value_counts().to_dict(),
        }
        by_delay = sim.groupby("delay_seconds").agg(
            rows=("trade_id", "count"),
            trades=("trade_id","nunique"),
            target_first_rate=("delayed_first_hit", lambda s: 100 * s.isin(["TARGET_FIRST","TARGET_ONLY"]).mean()),
            stop_first_rate=("delayed_first_hit", lambda s: 100 * s.isin(["STOP_FIRST","STOP_ONLY"]).mean()),
            avg_estimated_ticks=("estimated_ticks_after_delay","mean"),
            avg_entry_quality=("entry_quality_score_v16_9","mean"),
        ).reset_index().sort_values("avg_estimated_ticks", ascending=False)
        payload["delayed_entry_overview"]["by_delay"] = by_delay.round(3).to_dict("records")
        if not by_delay.empty:
            payload["delayed_entry_overview"]["best_delay_by_avg_estimated_ticks"] = by_delay.iloc[0].round(3).to_dict()
        blocked = sim[sim["entry_recommendation_v16_9"].eq("BLOCK_WIDE_SPREAD")]
        payload["suppression_findings"] = {
            "blocked_rows": int(len(blocked)),
            "blocked_avg_estimated_ticks": None if blocked.empty else float(blocked["estimated_ticks_after_delay"].mean()),
            "wide_spread_rows": int((sim["entry_spread_ticks"] > 4).sum()),
        }
    if not gate.empty:
        payload["top_delayed_entry_segments"] = gate.head(12).to_dict("records")
    return _json_clean(payload)


def run(exports_dir: str | Path = "Exports") -> Dict[str, Path]:
    exports = Path(exports_dir)
    exports.mkdir(parents=True, exist_ok=True)

    sim = simulate_delayed_entries(exports)
    gate = build_gate_summary(sim)
    dashboard = build_dashboard_summary(exports, sim, gate)

    candidates_path = exports / "uk_ire_delayed_entry_candidates_v16_9.csv"
    gate_path = exports / "uk_ire_delayed_entry_gate_summary_v16_9.csv"
    dashboard_path = exports / "uk_ire_paper_trade_dashboard_summary_v16_9.json"
    dashboard_csv_path = exports / "uk_ire_paper_trade_dashboard_segments_v16_9.csv"

    sim.to_csv(candidates_path, index=False)
    gate.to_csv(gate_path, index=False)
    if not gate.empty:
        gate.head(30).to_csv(dashboard_csv_path, index=False)
    else:
        pd.DataFrame().to_csv(dashboard_csv_path, index=False)

    with dashboard_path.open("w", encoding="utf-8") as f:
        json.dump(dashboard, f, indent=2, allow_nan=False)

    return {
        "delayed_entry_candidates": candidates_path,
        "delayed_entry_gate_summary": gate_path,
        "dashboard_summary": dashboard_path,
        "dashboard_segments": dashboard_csv_path,
    }


if __name__ == "__main__":
    outputs = run("Exports")
    print(f"{TOOL} complete. Outputs:")
    for k, v in outputs.items():
        print(f"  {k}: {v}")
