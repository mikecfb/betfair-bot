"""AUS Region Lab v16.7
Research-only behavioural analysis for AUS Betfair scanner exports.
No live betting. No order placement. No Betfair API access.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd

RESEARCH_FILE = "regional_research_candidates.csv"
QUALITY_FILE = "regional_market_quality_summary.csv"
REJECTION_FILE = "regional_rejection_summary.csv"

@dataclass
class ReadinessGate:
    status: str
    reasons: List[str]
    rows_aus: int
    markets: int
    runners: int
    scan_times: int
    strict_survival_rate: float
    labelled_30s_rate: float
    median_scans_per_runner: float
    date_span_hours: float


def _read_csv(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Missing required file: {path}")
    return pd.read_csv(path)


def _coerce_times(df: pd.DataFrame) -> pd.DataFrame:
    for col in ["created_utc", "scan_time_utc", "start_time_utc"]:
        if col in df.columns:
            df[col] = pd.to_datetime(df[col], utc=True, errors="coerce")
    return df


def load_inputs(exports_dir: Path) -> Tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    research = _coerce_times(_read_csv(exports_dir / RESEARCH_FILE))
    quality = _read_csv(exports_dir / QUALITY_FILE) if (exports_dir / QUALITY_FILE).exists() else pd.DataFrame()
    rejection = _read_csv(exports_dir / REJECTION_FILE) if (exports_dir / REJECTION_FILE).exists() else pd.DataFrame()
    return research, quality, rejection


def filter_aus(df: pd.DataFrame) -> pd.DataFrame:
    if "market_region" not in df.columns:
        raise ValueError("regional_research_candidates.csv must include market_region")
    out = df[df["market_region"].astype(str).str.upper().eq("AUS")].copy()
    if out.empty:
        raise ValueError("No AUS rows found in regional_research_candidates.csv")
    # Ensure numeric fields exist and are safe.
    for col in [
        "minutes_to_start", "best_back", "best_lay", "spread_ticks", "spread_percent",
        "back_size", "lay_size", "total_matched", "previous_best_back", "momentum_ticks",
        "near_miss_score", "strict_pass", "relaxed_pass"
    ]:
        if col in out.columns:
            out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def add_features(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["runner_key"] = df["market_id"].astype(str) + "::" + df["selection_id"].astype(str)
    df["mid_price"] = (df["best_back"] + df["best_lay"]) / 2.0
    df["available_touch_size"] = df[["back_size", "lay_size"]].min(axis=1)
    df["liquidity_score"] = np.log1p(df["total_matched"].fillna(0))
    df["spread_quality"] = 1 / (1 + df["spread_ticks"].clip(lower=0).fillna(99))
    df["touch_balance"] = (df["back_size"].fillna(0) - df["lay_size"].fillna(0)) / (df["back_size"].fillna(0) + df["lay_size"].fillna(0) + 1e-9)
    df["fav_rank"] = df.groupby(["market_id", "scan_time_utc"])["best_back"].rank(method="first", ascending=True)
    df["is_favourite"] = df["fav_rank"].eq(1)
    df["time_bucket"] = pd.cut(
        df["minutes_to_start"],
        bins=[-np.inf, 2, 5, 10, 15, 30, 60, 120, np.inf],
        labels=["0-2m", "2-5m", "5-10m", "10-15m", "15-30m", "30-60m", "60-120m", "120m+"],
    ).astype(str)
    df["liquidity_band"] = pd.qcut(df["total_matched"].rank(method="first"), q=4, labels=["LOW", "MID", "HIGH", "ELITE"]).astype(str)
    df["spread_band"] = pd.cut(
        df["spread_ticks"], bins=[-np.inf, 2, 5, 10, 25, np.inf],
        labels=["TIGHT", "FAIR", "WIDE", "VERY_WIDE", "BROKEN"]
    ).astype(str)
    df["momentum_state"] = np.select(
        [df["momentum_ticks"] >= 3, df["momentum_ticks"] >= 1, df["momentum_ticks"] <= -2, df["momentum_ticks"] < 0],
        ["STRONG_STEAM", "STEAM", "STRONG_DRIFT", "DRIFT"],
        default="FLAT"
    )
    return df


def add_forward_labels(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy().sort_values(["runner_key", "scan_time_utc"])
    # Label actual future movement at next observation and approximate 30/60s future observation.
    for horizon in ["next", 30, 60]:
        df[f"future_back_{horizon}"] = np.nan
        df[f"future_minutes_{horizon}"] = np.nan
        df[f"ticks_moved_{horizon}"] = np.nan
        df[f"shortened_{horizon}"] = np.nan

    parts = []
    for _, g in df.groupby("runner_key", sort=False):
        g = g.sort_values("scan_time_utc").copy()
        g["future_back_next"] = g["best_back"].shift(-1)
        g["future_minutes_next"] = (g["scan_time_utc"].shift(-1) - g["scan_time_utc"]).dt.total_seconds() / 60
        g["ticks_moved_next"] = g["best_back"] - g["future_back_next"]
        g["shortened_next"] = (g["ticks_moved_next"] > 0).astype(float)
        for sec in [30, 60]:
            future_back = []
            future_mins = []
            time_series = pd.to_datetime(g["scan_time_utc"], utc=True)
            time_ns = time_series.astype("int64").to_numpy()
            backs = g["best_back"].to_numpy(dtype=float)
            for i, t in enumerate(time_series):
                if pd.isna(t):
                    future_back.append(np.nan); future_mins.append(np.nan); continue
                target_ns = int((t + pd.Timedelta(seconds=sec)).value)
                idx = int(np.searchsorted(time_ns, target_ns, side="left"))
                if idx < len(g):
                    future_back.append(backs[idx])
                    future_mins.append((pd.Timestamp(time_ns[idx], tz="UTC") - t).total_seconds()/60)
                else:
                    future_back.append(np.nan); future_mins.append(np.nan)
            g[f"future_back_{sec}"] = future_back
            g[f"future_minutes_{sec}"] = future_mins
            g[f"ticks_moved_{sec}"] = g["best_back"] - g[f"future_back_{sec}"]
            g[f"shortened_{sec}"] = (g[f"ticks_moved_{sec}"] > 0).astype(float)
            g.loc[g[f"future_back_{sec}"].isna(), f"shortened_{sec}"] = np.nan
        parts.append(g)
    return pd.concat(parts, ignore_index=True) if parts else df


def classify_regime(row: pd.Series) -> str:
    m = row.get("momentum_state", "FLAT")
    spread = row.get("spread_band", "BROKEN")
    liq = row.get("liquidity_band", "LOW")
    mins = row.get("minutes_to_start", np.nan)
    fav = bool(row.get("is_favourite", False))
    strict = row.get("strict_pass", 0) == 1

    if pd.notna(mins) and mins <= 10 and m in ("STEAM", "STRONG_STEAM") and spread in ("TIGHT", "FAIR") and liq in ("HIGH", "ELITE"):
        return "AUS_LATE_STEAM_LIQUID"
    if pd.notna(mins) and mins <= 15 and fav and m in ("DRIFT", "STRONG_DRIFT"):
        return "AUS_FAVOURITE_DRIFT_RISK"
    if strict and spread in ("TIGHT", "FAIR") and liq in ("HIGH", "ELITE"):
        return "AUS_STRICT_QUALITY_FLOW"
    if spread in ("VERY_WIDE", "BROKEN"):
        return "AUS_WIDE_SPREAD_CHAOS"
    if liq == "LOW":
        return "AUS_LOW_LIQUIDITY_NOISE"
    if m in ("STEAM", "STRONG_STEAM"):
        return "AUS_EARLY_OR_MID_STEAM"
    return "AUS_NEUTRAL_WATCH"


def summarise_regimes(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    d["behaviour_regime"] = d.apply(classify_regime, axis=1)
    group_cols = ["behaviour_regime", "time_bucket", "liquidity_band", "spread_band"]
    agg = d.groupby(group_cols, dropna=False).agg(
        rows=("runner_key", "size"),
        markets=("market_id", "nunique"),
        runners=("runner_key", "nunique"),
        avg_best_back=("best_back", "mean"),
        avg_spread_ticks=("spread_ticks", "mean"),
        avg_total_matched=("total_matched", "mean"),
        strict_survival_rate=("strict_pass", "mean"),
        relaxed_survival_rate=("relaxed_pass", "mean"),
        avg_near_miss_score=("near_miss_score", "mean"),
        next_shortening_rate=("shortened_next", "mean"),
        move_30s_rate=("shortened_30", "mean"),
        move_60s_rate=("shortened_60", "mean"),
        avg_ticks_next=("ticks_moved_next", "mean"),
        avg_ticks_30s=("ticks_moved_30", "mean"),
        avg_ticks_60s=("ticks_moved_60", "mean"),
    ).reset_index()
    for c in [c for c in agg.columns if c.endswith("rate")]:
        agg[c] = (agg[c] * 100).round(2)
    return agg.sort_values(["rows", "strict_survival_rate"], ascending=[False, False])


def build_strategy_hypotheses(regime_summary: pd.DataFrame) -> pd.DataFrame:
    d = regime_summary.copy()
    # A simple research score: enough rows + strict pass + forward movement + usable spread.
    d["sample_score"] = np.minimum(1, d["rows"] / 250.0)
    # Rates in the summary are stored as percentages, so convert back to 0-1 for scoring.
    d["quality_score"] = d["strict_survival_rate"].fillna(0) / 100.0
    d["forward_score"] = d[["next_shortening_rate", "move_30s_rate", "move_60s_rate"]].fillna(0).mean(axis=1) / 100.0
    d["spread_penalty"] = np.clip(d["avg_spread_ticks"].fillna(99) / 20.0, 0, 1)
    d["research_score"] = ((0.30*d["sample_score"] + 0.30*d["quality_score"] + 0.30*d["forward_score"] + 0.10*(1-d["spread_penalty"])) * 100).round(1)
    d["hypothesis"] = np.where(
        d["behaviour_regime"].str.contains("STEAM", na=False),
        "Test controlled steam-follow entry only when spread/liquidity filters are met.",
        np.where(d["behaviour_regime"].str.contains("DRIFT", na=False),
                 "Test avoidance/fade logic; do not back unless reversion is proven.",
                 np.where(d["behaviour_regime"].str.contains("QUALITY", na=False),
                          "Prioritise as AUS paper-trade candidate pool, subject to walk-forward validation.",
                          "Monitor only until more continuity confirms edge."))
    )
    keep = ["research_score", "behaviour_regime", "time_bucket", "liquidity_band", "spread_band", "rows", "markets", "runners", "strict_survival_rate", "next_shortening_rate", "move_30s_rate", "move_60s_rate", "avg_ticks_next", "avg_spread_ticks", "avg_total_matched", "hypothesis"]
    return d[keep].sort_values("research_score", ascending=False)


def readiness_gate(df: pd.DataFrame) -> ReadinessGate:
    rows = len(df)
    markets = int(df["market_id"].nunique())
    runners = int(df["runner_key"].nunique())
    scans = int(df["scan_time_utc"].nunique())
    strict_rate = float(df["strict_pass"].mean()) if "strict_pass" in df else 0.0
    labelled_30 = float(df["shortened_30"].notna().mean()) if "shortened_30" in df else 0.0
    scans_per_runner = df.groupby("runner_key")["scan_time_utc"].nunique()
    median_scans = float(scans_per_runner.median()) if len(scans_per_runner) else 0.0
    if df["scan_time_utc"].notna().any():
        span = (df["scan_time_utc"].max() - df["scan_time_utc"].min()).total_seconds()/3600
    else:
        span = 0.0
    reasons = []
    if rows < 50000: reasons.append("Collect at least 50,000 AUS candidate rows before serious paper-trade gating.")
    if markets < 150: reasons.append("Collect at least 150 AUS markets for stable regime estimates.")
    if scans < 500: reasons.append("Need more scan timestamps for time-series continuity.")
    if median_scans < 3: reasons.append("Median scans per runner is too low for reliable forward labels.")
    if labelled_30 < 0.25: reasons.append("30-second forward label coverage is too weak; persist more replay-grade snapshots.")
    if span < 48: reasons.append("Use at least two full AUS racing days before paper-trade readiness.")
    status = "READY_FOR_OFFLINE_WALK_FORWARD" if len(reasons) <= 1 and rows >= 50000 and labelled_30 >= 0.25 else "COLLECT_MORE_BEFORE_PAPER_TRADING"
    return ReadinessGate(status, reasons, rows, markets, runners, scans, round(strict_rate*100,2), round(labelled_30*100,2), round(median_scans,2), round(span,2))


def run_pipeline(exports_dir: Path, output_dir: Path) -> Dict[str, str]:
    output_dir.mkdir(parents=True, exist_ok=True)
    research, quality, rejection = load_inputs(exports_dir)
    aus = add_features(filter_aus(research))
    aus = add_forward_labels(aus)
    aus["behaviour_regime"] = aus.apply(classify_regime, axis=1)
    regime = summarise_regimes(aus)
    hypotheses = build_strategy_hypotheses(regime)
    gate = readiness_gate(aus)

    files = {
        "aus_runner_timelines": output_dir / "aus_runner_timelines_v16_7.csv",
        "aus_regime_summary": output_dir / "aus_regime_summary_v16_7.csv",
        "aus_strategy_hypotheses": output_dir / "aus_strategy_hypotheses_v16_7.csv",
        "aus_readiness_report": output_dir / "aus_readiness_report_v16_7.json",
    }
    # Keep timelines compact enough for Excel, but preserve full CSV.
    aus.to_csv(files["aus_runner_timelines"], index=False)
    regime.to_csv(files["aus_regime_summary"], index=False)
    hypotheses.to_csv(files["aus_strategy_hypotheses"], index=False)

    report = {
        "tool": "AUS Region Lab v16.7",
        "mode": "RESEARCH_ONLY_NO_LIVE_BETTING",
        "inputs": {"exports_dir": str(exports_dir), "rows_total": int(len(research)), "rows_aus": int(len(aus))},
        "readiness_gate": asdict(gate),
        "top_hypotheses": hypotheses.head(12).to_dict(orient="records"),
        "notes": [
            "This tool does not place bets or call the Betfair API.",
            "Paper trading should remain disabled until offline walk-forward tests pass.",
            "If 30s/60s label coverage is weak, improve persistent replay-grade snapshot storage first."
        ]
    }
    files["aus_readiness_report"].write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    return {k: str(v) for k, v in files.items()}


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Run AUS-only behavioural research pipeline v16.7")
    parser.add_argument("--exports-dir", default="Exports", help="Folder containing regional CSV exports")
    parser.add_argument("--output-dir", default="Exports", help="Folder to write AUS lab outputs")
    args = parser.parse_args(argv)
    files = run_pipeline(Path(args.exports_dir), Path(args.output_dir))
    print("AUS Region Lab v16.7 complete. Outputs:")
    for name, path in files.items():
        print(f"  {name}: {path}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
