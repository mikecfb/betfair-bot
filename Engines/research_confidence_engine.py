from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import pandas as pd

# -----------------------------------------------------------------------------
# Betfair Research Confidence Engine v13.1
# Research/reporting only. Does not alter scanner, strategy, or paper execution.
# -----------------------------------------------------------------------------

VERSION = "v13.1_research_confidence_daily_report"

THIS_FILE = Path(__file__).resolve()
ROOT_DIR = THIS_FILE.parent.parent if THIS_FILE.parent.name.lower() == "engines" else THIS_FILE.parent
EXPORTS_DIR = ROOT_DIR / "Exports"
REPORTS_DIR = ROOT_DIR / "Reports"
DB_PATH = ROOT_DIR / "betfair_trading_lab.db"

OUTPUT_CONFIDENCE_CSV = "research_confidence_summary.csv"
OUTPUT_SAMPLE_TARGETS_CSV = "research_sample_targets.csv"
OUTPUT_DAILY_JSON = "daily_research_report.json"
OUTPUT_DAILY_MD = "daily_research_report.md"

REPORTS_DIR.mkdir(exist_ok=True)
EXPORTS_DIR.mkdir(exist_ok=True)


def first_existing(name: str) -> Optional[Path]:
    for folder in [ROOT_DIR, EXPORTS_DIR]:
        p = folder / name
        if p.exists() and p.stat().st_size > 0:
            return p
    return None


def load_csv(name: str) -> pd.DataFrame:
    p = first_existing(name)
    if not p:
        return pd.DataFrame()
    try:
        return pd.read_csv(p)
    except Exception:
        return pd.DataFrame()


def load_json(name: str) -> Dict[str, Any]:
    p = first_existing(name)
    if not p:
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def safe_float(v: Any, default: float = 0.0) -> float:
    try:
        if pd.isna(v):
            return default
        return float(v)
    except Exception:
        return default


def safe_int(v: Any, default: int = 0) -> int:
    try:
        if pd.isna(v):
            return default
        return int(float(v))
    except Exception:
        return default


def classify_confidence(sample_size: int, avg_pnl: float = 0.0, strike_lift: float = 0.0, stability: str = "") -> str:
    """
    Conservative confidence labels. These are evidence maturity labels, not activation instructions.
    """
    stability = str(stability or "").upper()
    if sample_size < 30:
        return "TOO_SMALL"
    if sample_size < 100:
        return "EMERGING"
    if sample_size < 300:
        if avg_pnl > 0 and strike_lift >= 5:
            return "PROMISING"
        return "WATCH"
    if sample_size < 1000:
        if avg_pnl > 0 and strike_lift >= 5 and stability not in {"LOW_SAMPLE", "INSUFFICIENT_BUCKETS"}:
            return "STRONG_CANDIDATE"
        return "PROMISING_NEEDS_STABILITY"
    if avg_pnl > 0 and strike_lift >= 3:
        return "STABLE_CANDIDATE"
    return "LARGE_SAMPLE_REVIEW"


def confidence_rows_from_stability() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    rec = load_json("behaviour_stability_recommendations.json")
    for item in rec.get("top_rules", []) or []:
        sample = safe_int(item.get("trades"))
        avg_pnl = safe_float(item.get("avg_pnl"))
        strike_lift = safe_float(item.get("strike_rate_lift"))
        rows.append({
            "area": "stability_rule",
            "name": item.get("bucket", "unknown"),
            "sample_size": sample,
            "avg_pnl": round(avg_pnl, 4),
            "strike_rate": safe_float(item.get("strike_rate")),
            "loss_rate": safe_float(item.get("loss_rate")),
            "pnl_total": round(safe_float(item.get("total_pnl")), 3),
            "lift_metric": round(strike_lift, 2),
            "confidence": classify_confidence(sample, avg_pnl, strike_lift),
            "interpretation": "Rule from behaviour stability validation. Do not activate until repeated across more days/meetings.",
        })
    return rows


def confidence_rows_from_composite() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    df = load_csv("composite_behaviour_summary.csv")
    if df.empty:
        return rows
    for _, r in df.iterrows():
        sample = safe_int(r.get("trades"))
        avg_pnl = safe_float(r.get("avg_actual_pnl"))
        target = safe_float(r.get("target_hit_rate"))
        stop = safe_float(r.get("stop_hit_rate"))
        lift = target - stop
        rows.append({
            "area": "composite_behaviour",
            "name": r.get("composite_behaviour_type", "unknown"),
            "sample_size": sample,
            "avg_pnl": round(avg_pnl, 4),
            "strike_rate": target,
            "loss_rate": stop,
            "pnl_total": round(safe_float(r.get("total_actual_pnl")), 3),
            "lift_metric": round(lift, 2),
            "confidence": classify_confidence(sample, avg_pnl, lift),
            "interpretation": "Composite behaviour bucket. Useful for pattern confidence, not direct live activation.",
        })
    return rows


def confidence_rows_from_early() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    df = load_csv("early_behaviour_monitor_summary.csv")
    if df.empty:
        return rows
    for _, r in df.iterrows():
        sample = safe_int(r.get("trades"))
        avg_pnl = safe_float(r.get("avg_actual_pnl"))
        target = safe_float(r.get("target_rate"))
        stop = safe_float(r.get("stop_rate"))
        rows.append({
            "area": "early_behaviour",
            "name": r.get("early_monitor_profile", "unknown"),
            "sample_size": sample,
            "avg_pnl": round(avg_pnl, 4),
            "strike_rate": target,
            "loss_rate": stop,
            "pnl_total": round(safe_float(r.get("total_actual_pnl")), 3),
            "lift_metric": round(target - stop, 2),
            "confidence": classify_confidence(sample, avg_pnl, target - stop),
            "interpretation": "Post-entry early behaviour bucket. Strong candidate for management research only.",
        })
    return rows


def confidence_rows_from_survival() -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    df = load_csv("adaptive_survival_management_summary.csv")
    if df.empty:
        return rows
    for _, r in df.iterrows():
        sample = safe_int(r.get("trades"))
        avg_pnl = safe_float(r.get("avg_pnl"))
        pnl_change = safe_float(r.get("pnl_change_vs_baseline"))
        rows.append({
            "area": "survival_scenario",
            "name": r.get("scenario", "unknown"),
            "sample_size": sample,
            "avg_pnl": round(avg_pnl, 4),
            "strike_rate": safe_float(r.get("strike_rate")),
            "loss_rate": safe_float(r.get("loss_rate")),
            "pnl_total": round(safe_float(r.get("total_pnl")), 3),
            "lift_metric": round(pnl_change, 3),
            "confidence": classify_confidence(sample, avg_pnl, pnl_change),
            "interpretation": "Alternative management scenario. Research-only until repeated across days.",
        })
    return rows


def build_confidence_summary() -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []
    rows.extend(confidence_rows_from_stability())
    rows.extend(confidence_rows_from_composite())
    rows.extend(confidence_rows_from_early())
    rows.extend(confidence_rows_from_survival())
    df = pd.DataFrame(rows)
    if df.empty:
        return df

    order = {
        "STABLE_CANDIDATE": 1,
        "STRONG_CANDIDATE": 2,
        "PROMISING_NEEDS_STABILITY": 3,
        "PROMISING": 4,
        "EMERGING": 5,
        "WATCH": 6,
        "TOO_SMALL": 7,
        "LARGE_SAMPLE_REVIEW": 8,
    }
    df["confidence_sort"] = df["confidence"].map(order).fillna(99)
    df = df.sort_values(["confidence_sort", "avg_pnl", "sample_size"], ascending=[True, False, False]).drop(columns=["confidence_sort"])
    return df


def build_sample_targets(confidence: pd.DataFrame) -> pd.DataFrame:
    if confidence.empty:
        return pd.DataFrame()
    targets = []
    for _, r in confidence.iterrows():
        sample = safe_int(r.get("sample_size"))
        if sample < 30:
            next_target = 30
        elif sample < 100:
            next_target = 100
        elif sample < 300:
            next_target = 300
        elif sample < 1000:
            next_target = 1000
        else:
            next_target = sample
        targets.append({
            "area": r.get("area"),
            "name": r.get("name"),
            "current_sample": sample,
            "next_target": next_target,
            "remaining_needed": max(0, next_target - sample),
            "confidence": r.get("confidence"),
            "why_it_matters": "More samples needed before treating this as robust rather than decorative spreadsheet optimism.",
        })
    return pd.DataFrame(targets).sort_values(["remaining_needed", "current_sample"], ascending=[False, True])


def db_stats() -> Dict[str, Any]:
    stats = {"db_exists": DB_PATH.exists(), "db_size_mb": 0, "snapshots": 0, "candidates": 0, "paper_trades": 0, "closed_trades": 0, "open_trades": 0, "paper_pnl": 0.0}
    if not DB_PATH.exists():
        return stats
    stats["db_size_mb"] = round(DB_PATH.stat().st_size / (1024 * 1024), 2)
    try:
        conn = sqlite3.connect(DB_PATH, timeout=10)
        tables = pd.read_sql_query("SELECT name FROM sqlite_master WHERE type='table'", conn)["name"].tolist()
        for table in ["price_snapshots", "candidates", "paper_trades"]:
            if table in tables:
                stats[table if table != "price_snapshots" else "snapshots"] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] or 0)
        if "paper_trades" in tables:
            rows = pd.read_sql_query("SELECT actual_result, actual_net_profit FROM paper_trades", conn)
            if not rows.empty:
                stats["closed_trades"] = int((rows["actual_result"].astype(str).str.upper() != "OPEN").sum())
                stats["open_trades"] = int((rows["actual_result"].astype(str).str.upper() == "OPEN").sum())
                closed = rows[rows["actual_result"].astype(str).str.upper() != "OPEN"].copy()
                stats["paper_pnl"] = round(float(pd.to_numeric(closed.get("actual_net_profit"), errors="coerce").fillna(0).sum()), 2) if not closed.empty else 0.0
        conn.close()
    except Exception as exc:
        stats["db_error"] = str(exc)
    return stats


def build_daily_report(confidence: pd.DataFrame, targets: pd.DataFrame) -> Dict[str, Any]:
    stats = db_stats()
    top_promising = []
    top_dangers = []
    if not confidence.empty:
        top_promising = confidence[confidence["avg_pnl"] > 0].head(8).to_dict(orient="records")
        top_dangers = confidence[confidence["avg_pnl"] < 0].sort_values("avg_pnl").head(8).to_dict(orient="records")

    report = {
        "generated_from": VERSION,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "project_root": str(ROOT_DIR),
        "db_stats": stats,
        "confidence_counts": confidence["confidence"].value_counts().to_dict() if not confidence.empty else {},
        "top_promising_findings": top_promising,
        "top_danger_findings": top_dangers,
        "sample_targets": targets.head(20).to_dict(orient="records") if not targets.empty else [],
        "recommendations": [
            "Keep scanner and paper execution unchanged while confidence remains mostly EMERGING or TOO_SMALL.",
            "Prioritise collecting more trades for composite clean/elite and false-positive/no-relief buckets.",
            "Review daily reports for consistency across days before promoting any rule into paper-trade management.",
            "Do not use live money from this report. The market remains indifferent to our enthusiasm.",
        ],
    }
    return report


def write_outputs(confidence: pd.DataFrame, targets: pd.DataFrame, report: Dict[str, Any]) -> None:
    for folder in [ROOT_DIR, EXPORTS_DIR]:
        confidence.to_csv(folder / OUTPUT_CONFIDENCE_CSV, index=False)
        targets.to_csv(folder / OUTPUT_SAMPLE_TARGETS_CSV, index=False)
        (folder / OUTPUT_DAILY_JSON).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")

        lines = []
        lines.append("# Betfair Daily Research Report v13.1")
        lines.append("")
        lines.append(f"Generated UTC: {report['created_utc']}")
        lines.append("")
        stats = report.get("db_stats", {})
        lines.append("## Platform Snapshot")
        lines.append(f"- DB size: {stats.get('db_size_mb', 0)} MB")
        lines.append(f"- Snapshots: {stats.get('snapshots', 0)}")
        lines.append(f"- Candidates: {stats.get('candidates', 0)}")
        lines.append(f"- Paper trades: {stats.get('paper_trades', 0)}")
        lines.append(f"- Closed trades: {stats.get('closed_trades', 0)}")
        lines.append(f"- Paper P/L: £{stats.get('paper_pnl', 0)}")
        lines.append("")
        lines.append("## Confidence Counts")
        for k, v in report.get("confidence_counts", {}).items():
            lines.append(f"- {k}: {v}")
        lines.append("")
        lines.append("## Top Promising Findings")
        for item in report.get("top_promising_findings", [])[:8]:
            lines.append(f"- {item.get('area')} / {item.get('name')}: sample={item.get('sample_size')}, avg_pnl={item.get('avg_pnl')}, confidence={item.get('confidence')}")
        lines.append("")
        lines.append("## Top Danger Findings")
        for item in report.get("top_danger_findings", [])[:8]:
            lines.append(f"- {item.get('area')} / {item.get('name')}: sample={item.get('sample_size')}, avg_pnl={item.get('avg_pnl')}, confidence={item.get('confidence')}")
        lines.append("")
        lines.append("## Recommendations")
        for item in report.get("recommendations", []):
            lines.append(f"- {item}")
        lines.append("")
        (folder / OUTPUT_DAILY_MD).write_text("\n".join(lines), encoding="utf-8")

    # timestamped report archive
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")
    daily_dir = REPORTS_DIR / stamp
    daily_dir.mkdir(parents=True, exist_ok=True)
    confidence.to_csv(daily_dir / OUTPUT_CONFIDENCE_CSV, index=False)
    targets.to_csv(daily_dir / OUTPUT_SAMPLE_TARGETS_CSV, index=False)
    (daily_dir / OUTPUT_DAILY_JSON).write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (daily_dir / OUTPUT_DAILY_MD).write_text((ROOT_DIR / OUTPUT_DAILY_MD).read_text(encoding="utf-8"), encoding="utf-8")


def main() -> None:
    confidence = build_confidence_summary()
    targets = build_sample_targets(confidence)
    report = build_daily_report(confidence, targets)
    write_outputs(confidence, targets, report)

    print("\n" + "=" * 80)
    print("RESEARCH CONFIDENCE & DAILY REPORT v13.1")
    print("=" * 80)
    print(f"Confidence rows: {len(confidence)}")
    print(f"Sample target rows: {len(targets)}")
    if not confidence.empty:
        print("\nTop findings:")
        show_cols = ["area", "name", "sample_size", "avg_pnl", "strike_rate", "loss_rate", "confidence"]
        print(confidence[show_cols].head(20).to_string(index=False))
    print("\nSaved:")
    print(f"- {OUTPUT_CONFIDENCE_CSV}")
    print(f"- {OUTPUT_SAMPLE_TARGETS_CSV}")
    print(f"- {OUTPUT_DAILY_JSON}")
    print(f"- {OUTPUT_DAILY_MD}")
    print(f"- Reports/<timestamp>/ archived daily copy")


if __name__ == "__main__":
    main()
