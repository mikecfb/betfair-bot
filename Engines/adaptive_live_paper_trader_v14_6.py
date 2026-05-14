from __future__ import annotations

"""
v14.6 Adaptive Live Paper Trading Engine
Research-only / paper-only.

Purpose
-------
Turns v14.4 behavioural confidence rows into an adaptive paper-trade journal
and profitability monitor. This is the bridge between research intelligence
and simulated execution.

Safety
------
- Does NOT place live Betfair exchange orders.
- Does NOT enable auto-betting.
- Does NOT enable AUS paper trading.
- UK/IE only by default.
- Uses existing replay outcomes where available to close simulated trades.
"""

import json
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Tuple

import pandas as pd

VERSION = "v14.6"
DETAIL_IN = "behavioural_confidence_detail_v14_4.csv"

TRADE_JOURNAL_OUT = "adaptive_live_paper_trades_v14_6.csv"
SUMMARY_OUT = "adaptive_live_paper_strategy_summary_v14_6.csv"
EXPECTANCY_OUT = "adaptive_live_paper_expectancy_by_archetype_v14_6.csv"
REGIME_OUT = "adaptive_live_paper_expectancy_by_regime_v14_6.csv"
EXIT_DIAGNOSTICS_OUT = "adaptive_live_paper_exit_diagnostics_v14_6.csv"
RECOMMENDATIONS_OUT = "adaptive_live_paper_recommendations_v14_6.json"
CONFIG_OUT = "adaptive_live_paper_config_v14_6.json"

RESEARCH_MODE = "adaptive_live_paper_trading_research_only"
LIVE_EXECUTION_ENABLED = False
AUS_PAPER_TRADING_ENABLED = False
DEFAULT_COMMISSION = 0.02
DEFAULT_STAKE = 10.0

BETFAIR_TICKS = [
    (1.01, 2.00, 0.01),
    (2.00, 3.00, 0.02),
    (3.00, 4.00, 0.05),
    (4.00, 6.00, 0.10),
    (6.00, 10.00, 0.20),
    (10.00, 20.00, 0.50),
    (20.00, 30.00, 1.00),
    (30.00, 50.00, 2.00),
    (50.00, 100.00, 5.00),
    (100.00, 1000.00, 10.00),
]


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(v):
            return default
        x = float(v)
        if not math.isfinite(x):
            return default
        return x
    except Exception:
        return default


def safe_bool(v: Any) -> bool:
    if isinstance(v, bool):
        return v
    s = str(v).strip().lower()
    return s in {"true", "1", "yes", "y"}


def safe_str(v: Any, default: str = "") -> str:
    try:
        if pd.isna(v):
            return default
        return str(v)
    except Exception:
        return default


def read_csv_flexible(root: Path, filename: str) -> pd.DataFrame:
    candidates = [
        root / filename,
        root / "Exports" / filename,
        root / "outputs" / filename,
        root / "data" / filename,
        root / "research_runs" / filename,
    ]
    for p in candidates:
        if p.exists():
            return pd.read_csv(p)
    raise FileNotFoundError("Cannot find " + filename + ". Looked in: " + ", ".join(str(p) for p in candidates))


def write_csv_atomic(df: pd.DataFrame, path: Path) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    df.to_csv(tmp, index=False)
    os.replace(tmp, path)


def write_json_atomic(data: Dict[str, Any], path: Path) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    os.replace(tmp, path)


def tick_size(price: float) -> float:
    if price < 1.01:
        return 0.01
    for low, high, inc in BETFAIR_TICKS:
        if low <= price < high:
            return inc
    return 10.0


def move_ticks(price: float, ticks: int) -> float:
    p = float(price)
    if not math.isfinite(p) or p <= 0:
        return p
    direction = 1 if ticks > 0 else -1
    for _ in range(abs(int(ticks))):
        inc = tick_size(p if direction > 0 else max(1.01, p - 1e-9))
        p = round(max(1.01, min(1000.0, p + direction * inc)), 2)
    return p


def green_back_then_lay(back_price: float, lay_exit_price: float, stake: float = DEFAULT_STAKE, commission: float = DEFAULT_COMMISSION) -> float:
    if back_price <= 1.0 or lay_exit_price <= 1.0:
        return 0.0
    pnl = stake * ((back_price / lay_exit_price) - 1.0)
    if pnl > 0:
        pnl *= (1.0 - commission)
    return round(pnl, 4)


@dataclass
class AdaptiveRule:
    name: str
    min_confidence: float
    min_persistence: float
    max_reversal_risk: float
    max_spread_ticks: float
    min_total_matched: float
    allowed_bands: Tuple[str, ...]
    allowed_regions: Tuple[str, ...]
    allowed_archetypes: Tuple[str, ...]
    blocked_archetypes: Tuple[str, ...]
    stake: float = DEFAULT_STAKE


ACTIVE_RULE = AdaptiveRule(
    name="V14_6_ADAPTIVE_CONFIDENCE_PAPER",
    min_confidence=70.0,
    min_persistence=0.40,
    max_reversal_risk=42.0,
    max_spread_ticks=4.0,
    min_total_matched=1200.0,
    allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING"),
    allowed_regions=("UK_IE_CORE", "UK_IE"),
    allowed_archetypes=("clean_steam", "noisy_steam", "ladder_grind", "late_market_confidence"),
    blocked_archetypes=("spoof_then_move", "false_shortening", "weak_liquidity_drift"),
)


def target_stop_for_row(row: pd.Series) -> Tuple[int, int, str]:
    archetype = safe_str(row.get("behavioural_archetype", "")).lower()
    confidence = safe_float(row.get("behavioural_confidence_score", 0))
    persistence = safe_float(row.get("persistence_score", 0))
    reversal = safe_float(row.get("reversal_risk_score", 100))

    target, stop = 4, 3
    reason = "standard_confidence_target"

    if archetype == "clean_steam":
        target, stop = 6, 3
        reason = "clean_steam_patience"
        if confidence >= 92 and persistence >= 0.65 and reversal <= 25:
            target, stop = 8, 3
            reason = "premium_clean_steam_extension"
    elif archetype == "ladder_grind":
        target, stop = 5, 3
        reason = "ladder_grind_slower_capture"
    elif archetype == "noisy_steam":
        target, stop = 3, 2
        reason = "noisy_steam_fast_extraction"
    elif archetype == "late_market_confidence":
        target, stop = 4, 2
        reason = "late_confidence_tighter_risk"

    if confidence < 78:
        target = min(target, 4)
        stop = min(stop, 3)
        reason += ";confidence_capped"
    if reversal > 35:
        stop = min(stop, 2)
        reason += ";reversal_risk_tightened"

    return int(target), int(stop), reason


def row_passes_rule(row: pd.Series, rule: AdaptiveRule = ACTIVE_RULE) -> Tuple[bool, List[str]]:
    reasons: List[str] = []
    region = safe_str(row.get("market_region", ""))
    band = safe_str(row.get("confidence_band", ""))
    archetype = safe_str(row.get("behavioural_archetype", "")).lower()
    confidence = safe_float(row.get("behavioural_confidence_score", 0))
    persistence = safe_float(row.get("persistence_score", 0))
    reversal = safe_float(row.get("reversal_risk_score", 100))
    spread = safe_float(row.get("spread_ticks", 99))
    matched = safe_float(row.get("total_matched", 0))

    if region not in rule.allowed_regions:
        reasons.append("region_not_enabled_for_adaptive_paper")
    if band not in rule.allowed_bands:
        reasons.append("confidence_band_not_tradeable")
    if confidence < rule.min_confidence:
        reasons.append("confidence_below_minimum")
    if archetype not in rule.allowed_archetypes:
        reasons.append("archetype_not_allowed")
    if archetype in rule.blocked_archetypes:
        reasons.append("blocked_archetype")
    if persistence < rule.min_persistence:
        reasons.append("persistence_below_minimum")
    if reversal > rule.max_reversal_risk:
        reasons.append("reversal_risk_too_high")
    if spread > rule.max_spread_ticks:
        reasons.append("spread_too_wide_for_adaptive_paper")
    if matched < rule.min_total_matched:
        reasons.append("liquidity_below_adaptive_minimum")

    return len(reasons) == 0, reasons


def decide_exit(row: pd.Series, target_ticks: int, stop_ticks: int) -> Tuple[str, int, float, str]:
    """Use replay columns to choose simulated exit. Positive ticks mean profit from shortening."""
    entry = safe_float(row.get("entry_price", row.get("best_back", 0)))
    mfe = safe_float(row.get("mfe_ticks", 0))
    mae = safe_float(row.get("mae_ticks", 0))
    closing_vs_entry = safe_float(row.get("closing_vs_entry_ticks", 0))
    reached_target = safe_bool(row.get("reached_target", False))
    hit_stop = safe_bool(row.get("hit_stop", False))
    persistence = safe_float(row.get("persistence_score", 0))
    reversal = safe_float(row.get("reversal_risk_score", 100))

    # Conservative ordering: if stop and target both appear true, assume the stop was hit first unless persistence is strong.
    if hit_stop and reached_target and persistence < 0.55:
        exit_ticks = -abs(stop_ticks)
        exit_reason = "conservative_stop_first"
    elif reached_target or mfe >= target_ticks:
        exit_ticks = abs(target_ticks)
        exit_reason = "target_reached"
    elif hit_stop or mae >= stop_ticks:
        exit_ticks = -abs(stop_ticks)
        exit_reason = "stop_hit"
    elif persistence >= 0.60 and closing_vs_entry > 0:
        exit_ticks = int(min(target_ticks, max(1, round(closing_vs_entry))))
        exit_reason = "persistent_close_profit"
    elif reversal >= 55:
        exit_ticks = -min(stop_ticks, 2)
        exit_reason = "reversal_risk_exit"
    else:
        exit_ticks = int(round(closing_vs_entry))
        exit_ticks = max(-stop_ticks, min(target_ticks, exit_ticks))
        exit_reason = "managed_close_exit"

    exit_price = move_ticks(entry, -exit_ticks)  # positive profit ticks means exit lay is shorter/lower
    return exit_reason, int(exit_ticks), exit_price, f"mfe={mfe}; mae={mae}; close_ticks={closing_vs_entry}; persistence={persistence}; reversal={reversal}"


def build_trade_id(row: pd.Series) -> str:
    parts = [
        safe_str(row.get("market_id", "market")),
        safe_str(row.get("selection_id", "selection")),
        safe_str(row.get("scan_time_utc", "scan")),
        safe_str(row.get("behavioural_archetype", "arch")),
    ]
    clean = "_".join(parts).replace(":", "").replace("/", "-").replace(" ", "_")
    return "APV146_" + clean[:160]


def generate_adaptive_paper_trades(df: pd.DataFrame) -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    generated = now_utc()

    for _, row in df.iterrows():
        ok, rejects = row_passes_rule(row)
        if not ok:
            continue
        target_ticks, stop_ticks, management_reason = target_stop_for_row(row)
        entry = safe_float(row.get("entry_price", row.get("best_back", 0)))
        if entry <= 1.0:
            continue
        exit_reason, exit_ticks, exit_price, replay_note = decide_exit(row, target_ticks, stop_ticks)
        pnl = green_back_then_lay(entry, exit_price, ACTIVE_RULE.stake, DEFAULT_COMMISSION)

        rows.append({
            "paper_trade_id": build_trade_id(row),
            "source_row_id": row.get("id", ""),
            "generated_utc": generated,
            "strategy_name": ACTIVE_RULE.name,
            "market_id": row.get("market_id", ""),
            "event_name": row.get("event_name", ""),
            "market_name": row.get("market_name", ""),
            "start_time_utc": row.get("start_time_utc", ""),
            "scan_time_utc": row.get("scan_time_utc", ""),
            "minutes_to_start": row.get("minutes_to_start", ""),
            "selection_id": row.get("selection_id", ""),
            "runner_name": row.get("runner_name", ""),
            "market_region": row.get("market_region", ""),
            "behavioural_archetype": row.get("behavioural_archetype", ""),
            "market_regime": row.get("market_regime", ""),
            "time_window": row.get("time_window", ""),
            "confidence_band": row.get("confidence_band", ""),
            "behavioural_confidence_score": round(safe_float(row.get("behavioural_confidence_score", 0)), 4),
            "persistence_score": round(safe_float(row.get("persistence_score", 0)), 4),
            "reversal_risk_score": round(safe_float(row.get("reversal_risk_score", 0)), 4),
            "spread_ticks": safe_float(row.get("spread_ticks", 0)),
            "total_matched": safe_float(row.get("total_matched", 0)),
            "entry_side": "BACK_THEN_LAY",
            "entry_price": entry,
            "stake": ACTIVE_RULE.stake,
            "target_ticks": target_ticks,
            "stop_ticks": stop_ticks,
            "management_reason": management_reason,
            "exit_reason": exit_reason,
            "exit_ticks": exit_ticks,
            "exit_price": exit_price,
            "paper_pnl": pnl,
            "research_only": True,
            "live_execution_enabled": LIVE_EXECUTION_ENABLED,
            "aus_paper_trading_enabled": AUS_PAPER_TRADING_ENABLED,
            "replay_note": replay_note,
        })

    return pd.DataFrame(rows)


def summarise_trades(trades: pd.DataFrame, candidates_seen: int) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame([{
            "strategy_name": ACTIVE_RULE.name,
            "candidates_seen": candidates_seen,
            "paper_trades": 0,
            "winners": 0,
            "losers": 0,
            "strike_rate": 0.0,
            "total_pnl": 0.0,
            "avg_pnl_per_trade": 0.0,
            "total_staked": 0.0,
            "roi_on_staked": 0.0,
            "max_drawdown": 0.0,
            "avg_confidence": 0.0,
            "avg_persistence": 0.0,
            "avg_reversal_risk": 0.0,
            "generated_utc": now_utc(),
            "research_only": True,
            "live_execution_enabled": LIVE_EXECUTION_ENABLED,
        }])

    pnl = pd.to_numeric(trades["paper_pnl"], errors="coerce").fillna(0.0)
    equity = pnl.cumsum()
    running_peak = equity.cummax()
    drawdown = running_peak - equity
    total_staked = float(pd.to_numeric(trades["stake"], errors="coerce").fillna(0).sum())
    return pd.DataFrame([{
        "strategy_name": ACTIVE_RULE.name,
        "candidates_seen": int(candidates_seen),
        "paper_trades": int(len(trades)),
        "winners": int((pnl > 0).sum()),
        "losers": int((pnl < 0).sum()),
        "scratch_or_flat": int((pnl == 0).sum()),
        "strike_rate": round(float((pnl > 0).mean()), 4),
        "total_pnl": round(float(pnl.sum()), 4),
        "avg_pnl_per_trade": round(float(pnl.mean()), 4),
        "total_staked": round(total_staked, 4),
        "roi_on_staked": round(float(pnl.sum() / total_staked), 4) if total_staked else 0.0,
        "max_drawdown": round(float(drawdown.max()), 4),
        "avg_confidence": round(float(pd.to_numeric(trades["behavioural_confidence_score"], errors="coerce").mean()), 4),
        "avg_persistence": round(float(pd.to_numeric(trades["persistence_score"], errors="coerce").mean()), 4),
        "avg_reversal_risk": round(float(pd.to_numeric(trades["reversal_risk_score"], errors="coerce").mean()), 4),
        "generated_utc": now_utc(),
        "research_only": True,
        "live_execution_enabled": LIVE_EXECUTION_ENABLED,
    }])


def group_expectancy(trades: pd.DataFrame, group_col: str) -> pd.DataFrame:
    if trades.empty or group_col not in trades.columns:
        return pd.DataFrame()
    t = trades.copy()
    t["paper_pnl"] = pd.to_numeric(t["paper_pnl"], errors="coerce").fillna(0.0)
    t["stake"] = pd.to_numeric(t["stake"], errors="coerce").fillna(0.0)
    out = t.groupby(group_col, dropna=False).agg(
        trades=("paper_trade_id", "count"),
        winners=("paper_pnl", lambda s: int((s > 0).sum())),
        losers=("paper_pnl", lambda s: int((s < 0).sum())),
        total_pnl=("paper_pnl", "sum"),
        avg_pnl=("paper_pnl", "mean"),
        total_staked=("stake", "sum"),
        avg_confidence=("behavioural_confidence_score", "mean"),
        avg_persistence=("persistence_score", "mean"),
        avg_reversal_risk=("reversal_risk_score", "mean"),
    ).reset_index()
    out["strike_rate"] = (out["winners"] / out["trades"]).round(4)
    out["roi_on_staked"] = out.apply(lambda r: round(r["total_pnl"] / r["total_staked"], 4) if r["total_staked"] else 0.0, axis=1)
    for c in ["total_pnl", "avg_pnl", "avg_confidence", "avg_persistence", "avg_reversal_risk"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").round(4)
    return out.sort_values(["total_pnl", "avg_pnl"], ascending=False)


def exit_diagnostics(trades: pd.DataFrame) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()
    t = trades.copy()
    t["paper_pnl"] = pd.to_numeric(t["paper_pnl"], errors="coerce").fillna(0.0)
    out = t.groupby(["exit_reason", "management_reason"], dropna=False).agg(
        trades=("paper_trade_id", "count"),
        total_pnl=("paper_pnl", "sum"),
        avg_pnl=("paper_pnl", "mean"),
        avg_exit_ticks=("exit_ticks", "mean"),
        avg_confidence=("behavioural_confidence_score", "mean"),
        avg_reversal_risk=("reversal_risk_score", "mean"),
    ).reset_index()
    for c in ["total_pnl", "avg_pnl", "avg_exit_ticks", "avg_confidence", "avg_reversal_risk"]:
        out[c] = pd.to_numeric(out[c], errors="coerce").round(4)
    return out.sort_values("total_pnl", ascending=False)


def create_recommendations(summary: pd.DataFrame, archetypes: pd.DataFrame, regimes: pd.DataFrame, exits: pd.DataFrame) -> Dict[str, Any]:
    total_pnl = safe_float(summary.iloc[0].get("total_pnl", 0)) if not summary.empty else 0
    roi = safe_float(summary.iloc[0].get("roi_on_staked", 0)) if not summary.empty else 0
    trades = int(safe_float(summary.iloc[0].get("paper_trades", 0))) if not summary.empty else 0

    recommendations: List[str] = []
    if trades == 0:
        recommendations.append("No adaptive paper trades generated. Check whether v14.4 confidence rows contain UK/IE A/B candidates with adequate persistence/liquidity.")
    elif total_pnl > 0 and roi > 0:
        recommendations.append("Adaptive paper strategy is positive on replay evidence. Continue paper-only live collection before considering any escalation.")
    else:
        recommendations.append("Adaptive paper strategy is not positive on current evidence. Keep research-only and tighten filters before any wider use.")

    if not archetypes.empty:
        best_arch = str(archetypes.iloc[0].get("behavioural_archetype", "unknown"))
        recommendations.append(f"Current leading archetype by simulated P/L: {best_arch}.")
    if not regimes.empty:
        best_regime = str(regimes.iloc[0].get("market_regime", "unknown"))
        recommendations.append(f"Best regime by simulated P/L: {best_regime}.")
    if not exits.empty:
        best_exit = str(exits.iloc[0].get("exit_reason", "unknown"))
        recommendations.append(f"Best exit family by simulated P/L: {best_exit}.")

    recommendations.append("AUS remains data-collection only. Do not enable AUS paper trading until regional expectancy is separately proven.")
    recommendations.append("Live exchange execution remains disabled. This module writes paper research outputs only.")

    return {
        "version": VERSION,
        "generated_utc": now_utc(),
        "research_mode": RESEARCH_MODE,
        "live_execution_enabled": LIVE_EXECUTION_ENABLED,
        "aus_paper_trading_enabled": AUS_PAPER_TRADING_ENABLED,
        "summary": summary.to_dict(orient="records"),
        "recommendations": recommendations,
    }


def run(root: Path | None = None) -> Dict[str, str]:
    root = root or project_root()
    root.mkdir(parents=True, exist_ok=True)

    confidence = read_csv_flexible(root, DETAIL_IN)
    trades = generate_adaptive_paper_trades(confidence)
    summary = summarise_trades(trades, len(confidence))
    archetype = group_expectancy(trades, "behavioural_archetype")
    regime = group_expectancy(trades, "market_regime")
    exits = exit_diagnostics(trades)

    outputs = {
        "trade_journal": str(root / TRADE_JOURNAL_OUT),
        "summary": str(root / SUMMARY_OUT),
        "archetype_expectancy": str(root / EXPECTANCY_OUT),
        "regime_expectancy": str(root / REGIME_OUT),
        "exit_diagnostics": str(root / EXIT_DIAGNOSTICS_OUT),
        "recommendations": str(root / RECOMMENDATIONS_OUT),
        "config": str(root / CONFIG_OUT),
    }

    write_csv_atomic(trades, root / TRADE_JOURNAL_OUT)
    write_csv_atomic(summary, root / SUMMARY_OUT)
    write_csv_atomic(archetype, root / EXPECTANCY_OUT)
    write_csv_atomic(regime, root / REGIME_OUT)
    write_csv_atomic(exits, root / EXIT_DIAGNOSTICS_OUT)
    write_json_atomic(create_recommendations(summary, archetype, regime, exits), root / RECOMMENDATIONS_OUT)
    write_json_atomic({
        "version": VERSION,
        "generated_utc": now_utc(),
        "active_rule": ACTIVE_RULE.__dict__,
        "research_mode": RESEARCH_MODE,
        "live_execution_enabled": LIVE_EXECUTION_ENABLED,
        "aus_paper_trading_enabled": AUS_PAPER_TRADING_ENABLED,
        "input_file": DETAIL_IN,
        "outputs": outputs,
    }, root / CONFIG_OUT)

    return outputs


def main() -> None:
    outputs = run()
    print("v14.6 adaptive live paper trading outputs generated:")
    for k, v in outputs.items():
        print(f" - {k}: {v}")


if __name__ == "__main__":
    main()
