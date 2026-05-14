
from __future__ import annotations

"""
v14.5 Adaptive Paper Strategy Backtest
Research-only.

Purpose:
- Use v14.4 behavioural confidence outputs to test whether the intelligence layer
  could have produced better paper-trade selection and management.
- Does NOT place live bets.
- Does NOT enable Betfair exchange execution.
- Does NOT enable AUS paper trading.
"""

import json
import math
import os
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

import pandas as pd


VERSION = "v14.5"
DETAIL_IN = "behavioural_confidence_detail_v14_4.csv"

DETAIL_OUT = "adaptive_paper_strategy_backtest_detail_v14_5.csv"
SUMMARY_OUT = "adaptive_paper_strategy_backtest_summary_v14_5.csv"
POLICY_OUT = "adaptive_paper_strategy_policy_v14_5.csv"
RECOMMENDATIONS_OUT = "adaptive_paper_strategy_recommendations_v14_5.json"

RESEARCH_MODE = "adaptive_paper_strategy_backtest_only"
EXECUTION_ENABLED = False
AUS_PAPER_TRADING_ENABLED = False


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
    # .../Engines/file.py -> root
    return Path(__file__).resolve().parents[1]


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(v):
            return default
        return float(v)
    except Exception:
        return default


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
    ]
    for p in candidates:
        if p.exists():
            return pd.read_csv(p)
    raise FileNotFoundError(
        f"Cannot find {filename}. Looked in: " + ", ".join(str(p) for p in candidates)
    )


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
    """Move Betfair odds by ticks. Negative ticks means shortening."""
    p = float(price)
    if not math.isfinite(p) or p <= 0:
        return p
    direction = 1 if ticks > 0 else -1
    for _ in range(abs(int(ticks))):
        inc = tick_size(p if direction > 0 else max(1.01, p - 1e-9))
        p += direction * inc
        p = round(max(1.01, min(1000.0, p)), 2)
    return p


def hedge_profit_back_then_lay(back_price: float, exit_price: float, stake: float = 10.0, commission: float = 0.02) -> float:
    """Equalised green/red for a BACK entry followed by LAY exit."""
    if back_price <= 1.0 or exit_price <= 1.0:
        return 0.0
    raw = stake * ((back_price / exit_price) - 1.0)
    # Commission only on wins/green. Losses are left as losses.
    if raw > 0:
        raw *= (1.0 - commission)
    return round(raw, 4)


@dataclass
class StrategyPolicy:
    name: str
    min_confidence: float
    allowed_bands: Tuple[str, ...]
    allowed_archetypes: Tuple[str, ...]
    blocked_archetypes: Tuple[str, ...]
    min_persistence: float
    max_reversal_risk: float
    max_spread_ticks: float
    min_total_matched: float
    target_ticks_default: int
    stop_ticks_default: int
    stake: float
    notes: str


POLICIES: List[StrategyPolicy] = [
    StrategyPolicy(
        name="LEGACY_STATIC_PROXY",
        min_confidence=0,
        allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING", "C_WATCHLIST", "D_WEAK_OR_NOISY", "E_AVOID_FOR_NOW"),
        allowed_archetypes=(),
        blocked_archetypes=(),
        min_persistence=0.0,
        max_reversal_risk=100.0,
        max_spread_ticks=99.0,
        min_total_matched=0.0,
        target_ticks_default=3,
        stop_ticks_default=3,
        stake=10.0,
        notes="Baseline proxy: trades everything in the replay file with simple static target/stop. This is deliberately dumb, like most civilisation.",
    ),
    StrategyPolicy(
        name="CONFIDENCE_AB_FILTER",
        min_confidence=65,
        allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING"),
        allowed_archetypes=("clean_steam", "noisy_steam", "ladder_grind", "late_market_confidence"),
        blocked_archetypes=("spoof_then_move", "false_shortening", "weak_liquidity_drift"),
        min_persistence=0.35,
        max_reversal_risk=45.0,
        max_spread_ticks=4.0,
        min_total_matched=1000.0,
        target_ticks_default=4,
        stop_ticks_default=3,
        stake=10.0,
        notes="Uses v14.4 confidence intelligence to avoid weak/noisy environments.",
    ),
    StrategyPolicy(
        name="CLEAN_STEAM_PRIORITY",
        min_confidence=80,
        allowed_bands=("A_RESEARCH_PRIORITY",),
        allowed_archetypes=("clean_steam",),
        blocked_archetypes=(),
        min_persistence=0.55,
        max_reversal_risk=35.0,
        max_spread_ticks=3.0,
        min_total_matched=1500.0,
        target_ticks_default=6,
        stop_ticks_default=3,
        stake=10.0,
        notes="Premium archetype test: clean steam only, because not every market twitch deserves money.",
    ),
    StrategyPolicy(
        name="ADAPTIVE_MANAGED",
        min_confidence=70,
        allowed_bands=("A_RESEARCH_PRIORITY", "B_PROMISING"),
        allowed_archetypes=("clean_steam", "noisy_steam", "ladder_grind", "late_market_confidence"),
        blocked_archetypes=("spoof_then_move", "false_shortening", "weak_liquidity_drift"),
        min_persistence=0.40,
        max_reversal_risk=42.0,
        max_spread_ticks=4.0,
        min_total_matched=1200.0,
        target_ticks_default=4,
        stop_ticks_default=3,
        stake=10.0,
        notes="Archetype-aware target/stop simulation. Research-only, no live exchange execution.",
    ),
]


def archetype_target_stop(archetype: str, confidence: float, persistence: float, reversal: float, policy: StrategyPolicy) -> Tuple[int, int]:
    a = (archetype or "").lower()
    target = policy.target_ticks_default
    stop = policy.stop_ticks_default

    if policy.name != "ADAPTIVE_MANAGED":
        return target, stop

    if a == "clean_steam":
        target, stop = 6, 3
        if confidence >= 92 and persistence >= 0.65 and reversal <= 25:
            target = 8
    elif a == "ladder_grind":
        target, stop = 5, 3
    elif a == "noisy_steam":
        target, stop = 3, 2
    elif a == "late_market_confidence":
        target, stop = 4, 2
    else:
        target, stop = 3, 3

    return int(target), int(stop)


def row_passes_policy(row: pd.Series, policy: StrategyPolicy) -> Tuple[bool, List[str]]:
    reasons: List[str] = []

    region = safe_str(row.get("market_region", ""))
    country = safe_str(row.get("market_country", ""))
    # Keep AUS paper trading disabled. AUS can be analysed elsewhere, not simulated as an executable paper strategy here.
    if region == "AUS" or country == "AU":
        reasons.append("AUS_paper_trading_disabled")

    confidence = safe_float(row.get("behavioural_confidence_score", 0))
    band = safe_str(row.get("confidence_band", ""))
    archetype = safe_str(row.get("behavioural_archetype", ""))
    persistence = safe_float(row.get("persistence_score", 0))
    reversal = safe_float(row.get("reversal_risk_score", 100))
    spread = safe_float(row.get("spread_ticks", 99))
    matched = safe_float(row.get("total_matched", 0))

    if confidence < policy.min_confidence:
        reasons.append("confidence_below_policy")
    if policy.allowed_bands and band not in policy.allowed_bands:
        reasons.append("confidence_band_not_allowed")
    if policy.allowed_archetypes and archetype not in policy.allowed_archetypes:
        reasons.append("archetype_not_allowed")
    if policy.blocked_archetypes and archetype in policy.blocked_archetypes:
        reasons.append("blocked_archetype")
    if persistence < policy.min_persistence:
        reasons.append("persistence_below_policy")
    if reversal > policy.max_reversal_risk:
        reasons.append("reversal_risk_too_high")
    if spread > policy.max_spread_ticks:
        reasons.append("spread_too_wide_for_policy")
    if matched < policy.min_total_matched:
        reasons.append("liquidity_below_policy")

    return (len(reasons) == 0), reasons


def simulate_row(row: pd.Series, policy: StrategyPolicy) -> Dict[str, Any]:
    passes, reasons = row_passes_policy(row, policy)
    entry = safe_float(row.get("entry_price", row.get("best_back", 0)), 0)
    confidence = safe_float(row.get("behavioural_confidence_score", 0))
    persistence = safe_float(row.get("persistence_score", 0))
    reversal = safe_float(row.get("reversal_risk_score", 100))
    archetype = safe_str(row.get("behavioural_archetype", ""))
    mfe = safe_float(row.get("mfe_ticks", 0))
    mae = safe_float(row.get("mae_ticks", 0))

    target_ticks, stop_ticks = archetype_target_stop(archetype, confidence, persistence, reversal, policy)

    exit_reason = "NO_TRADE"
    pnl = 0.0
    target_hit = False
    stop_hit = False
    exit_price = entry

    if passes and entry > 1.01:
        # Conservative path assumption because snapshot replay does not always prove whether target or stop came first.
        target_hit = mfe >= target_ticks
        stop_hit = mae >= stop_ticks

        if target_hit and stop_hit:
            # If both were touched, only allow target first for the strongest, stable profiles.
            if confidence >= 88 and persistence >= 0.55 and reversal <= 30:
                exit_reason = "TARGET_FIRST_STRONG_PROFILE"
                exit_price = move_ticks(entry, -target_ticks)
            else:
                exit_reason = "STOP_FIRST_CONSERVATIVE"
                exit_price = move_ticks(entry, stop_ticks)
        elif target_hit:
            exit_reason = "TARGET_HIT"
            exit_price = move_ticks(entry, -target_ticks)
        elif stop_hit:
            exit_reason = "STOP_HIT"
            exit_price = move_ticks(entry, stop_ticks)
        else:
            # Mark-to-close using observed closing_vs_entry_ticks if available.
            cve = safe_float(row.get("closing_vs_entry_ticks", 0))
            if cve < 0:
                # negative means favourable shortening in some datasets; if sign convention differs,
                # MFE/MAE still controls target/stop above.
                exit_price = move_ticks(entry, int(cve))
            else:
                exit_price = move_ticks(entry, int(cve))
            exit_reason = "MARK_TO_CLOSE"
        pnl = hedge_profit_back_then_lay(entry, exit_price, stake=policy.stake)

    return {
        "strategy_policy": policy.name,
        "would_trade": bool(passes),
        "reject_reasons": "|".join(reasons),
        "entry_price": entry,
        "sim_target_ticks": target_ticks,
        "sim_stop_ticks": stop_ticks,
        "sim_exit_price": exit_price,
        "sim_exit_reason": exit_reason,
        "sim_target_hit": bool(target_hit),
        "sim_stop_hit": bool(stop_hit),
        "sim_stake": policy.stake if passes else 0.0,
        "sim_pnl": pnl,
        "sim_research_mode": RESEARCH_MODE,
        "execution_enabled": EXECUTION_ENABLED,
        "aus_paper_trading_enabled": AUS_PAPER_TRADING_ENABLED,
    }


def summarise(detail: pd.DataFrame) -> pd.DataFrame:
    traded = detail[detail["would_trade"] == True].copy()
    rows = []
    for policy, g in detail.groupby("strategy_policy", dropna=False):
        tg = g[g["would_trade"] == True].copy()
        total_pnl = float(tg["sim_pnl"].sum()) if not tg.empty else 0.0
        trades = int(len(tg))
        winners = int((tg["sim_pnl"] > 0).sum()) if trades else 0
        losers = int((tg["sim_pnl"] < 0).sum()) if trades else 0
        strike = winners / trades if trades else 0.0
        avg_pnl = total_pnl / trades if trades else 0.0
        total_staked = float(tg["sim_stake"].sum()) if trades else 0.0
        roi = total_pnl / total_staked if total_staked else 0.0
        max_dd = calculate_drawdown(tg["sim_pnl"].tolist()) if trades else 0.0
        rows.append({
            "strategy_policy": policy,
            "candidate_rows_seen": int(len(g)),
            "simulated_trades": trades,
            "winners": winners,
            "losers": losers,
            "strike_rate": round(strike, 4),
            "total_pnl": round(total_pnl, 4),
            "avg_pnl_per_trade": round(avg_pnl, 4),
            "total_staked": round(total_staked, 2),
            "roi_on_staked": round(roi, 4),
            "max_drawdown": round(max_dd, 4),
            "avg_confidence": round(float(tg["behavioural_confidence_score"].mean()), 4) if trades and "behavioural_confidence_score" in tg else 0,
            "avg_persistence": round(float(tg["persistence_score"].mean()), 4) if trades and "persistence_score" in tg else 0,
            "avg_reversal_risk": round(float(tg["reversal_risk_score"].mean()), 4) if trades and "reversal_risk_score" in tg else 0,
            "generated_utc": now_utc(),
            "research_only": True,
            "execution_enabled": False,
        })
    return pd.DataFrame(rows).sort_values(["total_pnl", "roi_on_staked"], ascending=[False, False])


def calculate_drawdown(pnls: List[float]) -> float:
    peak = 0.0
    equity = 0.0
    max_dd = 0.0
    for p in pnls:
        equity += float(p)
        peak = max(peak, equity)
        max_dd = min(max_dd, equity - peak)
    return abs(max_dd)


def policy_table() -> pd.DataFrame:
    return pd.DataFrame([{
        "strategy_policy": p.name,
        "min_confidence": p.min_confidence,
        "allowed_bands": "|".join(p.allowed_bands),
        "allowed_archetypes": "|".join(p.allowed_archetypes) if p.allowed_archetypes else "ALL",
        "blocked_archetypes": "|".join(p.blocked_archetypes) if p.blocked_archetypes else "",
        "min_persistence": p.min_persistence,
        "max_reversal_risk": p.max_reversal_risk,
        "max_spread_ticks": p.max_spread_ticks,
        "min_total_matched": p.min_total_matched,
        "target_ticks_default": p.target_ticks_default,
        "stop_ticks_default": p.stop_ticks_default,
        "stake": p.stake,
        "notes": p.notes,
        "research_only": True,
        "execution_enabled": False,
        "aus_paper_trading_enabled": False,
    } for p in POLICIES])


def make_recommendations(summary: pd.DataFrame, detail: pd.DataFrame) -> Dict[str, Any]:
    best = summary.iloc[0].to_dict() if not summary.empty else {}
    traded = detail[detail["would_trade"] == True].copy()
    by_arch = []
    if not traded.empty and "behavioural_archetype" in traded.columns:
        arch = traded.groupby(["strategy_policy", "behavioural_archetype"], dropna=False).agg(
            trades=("sim_pnl", "size"),
            total_pnl=("sim_pnl", "sum"),
            avg_pnl=("sim_pnl", "mean"),
            strike_rate=("sim_pnl", lambda s: float((s > 0).mean())),
            avg_confidence=("behavioural_confidence_score", "mean"),
            avg_persistence=("persistence_score", "mean"),
            avg_reversal_risk=("reversal_risk_score", "mean"),
        ).reset_index().sort_values("total_pnl", ascending=False)
        by_arch = arch.head(20).round(4).to_dict(orient="records")

    return {
        "version": VERSION,
        "generated_utc": now_utc(),
        "mode": RESEARCH_MODE,
        "execution_enabled": False,
        "aus_paper_trading_enabled": False,
        "plain_english_conclusion": [
            "This is a backtest/simulation layer only. It does not place live bets.",
            "Use the summary CSV to compare whether confidence-aware policies improve simulated P/L versus the legacy static proxy.",
            "If adaptive policies outperform baseline across more data, the next safe step is to wire them into paper trading only, not live exchange execution.",
            "AUS remains research-only until regional expectancy is proven separately."
        ],
        "best_policy_by_total_pnl": best,
        "top_archetype_policy_combinations": by_arch,
        "recommended_next_step": "Collect at least several UK/IE race days, then compare ADAPTIVE_MANAGED and CLEAN_STEAM_PRIORITY against LEGACY_STATIC_PROXY before enabling any paper-trading strategy hook.",
        "safety": {
            "live_exchange_execution": "disabled",
            "aus_paper_trading": "disabled",
            "paper_trade_insertion": "not modified by this patch",
            "purpose": "measure whether intelligence can create profitable simulated opportunities before changing the active paper trader"
        }
    }


def run(root: Optional[Path] = None) -> Dict[str, Any]:
    root = root or project_root()
    df = read_csv_flexible(root, DETAIL_IN)
    if df.empty:
        raise RuntimeError(f"{DETAIL_IN} is empty")

    # Schema-safe column defaults.
    defaults = {
        "behavioural_confidence_score": 0.0,
        "confidence_band": "",
        "behavioural_archetype": "",
        "persistence_score": 0.0,
        "reversal_risk_score": 100.0,
        "spread_ticks": 99.0,
        "total_matched": 0.0,
        "market_region": "",
        "market_country": "",
        "mfe_ticks": 0.0,
        "mae_ticks": 0.0,
        "entry_price": 0.0,
        "best_back": 0.0,
        "closing_vs_entry_ticks": 0.0,
        "time_window": "",
        "market_regime": "",
    }
    for c, d in defaults.items():
        if c not in df.columns:
            df[c] = d

    all_rows: List[pd.DataFrame] = []
    for policy in POLICIES:
        sim = df.apply(lambda r: pd.Series(simulate_row(r, policy)), axis=1)
        out = pd.concat([df.reset_index(drop=True), sim.reset_index(drop=True)], axis=1)
        all_rows.append(out)

    detail = pd.concat(all_rows, ignore_index=True)
    summary = summarise(detail)
    policy = policy_table()
    recs = make_recommendations(summary, detail)

    write_csv_atomic(detail, root / DETAIL_OUT)
    write_csv_atomic(summary, root / SUMMARY_OUT)
    write_csv_atomic(policy, root / POLICY_OUT)
    write_json_atomic(recs, root / RECOMMENDATIONS_OUT)

    return {
        "root": str(root),
        "input_rows": int(len(df)),
        "simulation_rows": int(len(detail)),
        "summary_rows": int(len(summary)),
        "outputs": [DETAIL_OUT, SUMMARY_OUT, POLICY_OUT, RECOMMENDATIONS_OUT],
        "best_policy": summary.iloc[0].get("strategy_policy") if not summary.empty else None,
    }


def main() -> None:
    result = run()
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
