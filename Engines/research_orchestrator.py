from __future__ import annotations

import json
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

# Path-safe root detection: this file may live in project root or in Engines/.
HERE = Path(__file__).resolve().parent
PROJECT_ROOT = HERE.parent if HERE.name.lower() == "engines" else HERE
ENGINES_DIR = PROJECT_ROOT / "Engines"
EXPORTS_DIR = PROJECT_ROOT / "Exports"
RUNS_DIR = PROJECT_ROOT / "research_runs"
CURRENT_SUMMARY_JSON = PROJECT_ROOT / "v12_latest_research_summary.json"
CURRENT_SCORECARD_CSV = PROJECT_ROOT / "v12_latest_research_scorecard.csv"

# Ordered research pipeline. Missing scripts are skipped safely.
PIPELINE = [
    {
        "name": "Candidate quality scoring",
        "script": "candidate_quality_engine.py",
        "required": False,
        "outputs": ["quality_candidates.csv", "quality_score_summary.csv"],
    },
    {
        "name": "Outcome validation",
        "script": "outcome_validation_engine.py",
        "required": False,
        "outputs": [
            "quality_outcome_validation_detail.csv",
            "quality_outcome_validation_summary.csv",
            "quality_component_validation_summary.csv",
        ],
    },
    {
        "name": "Trade lifecycle analysis",
        "script": "trade_lifecycle_engine.py",
        "required": False,
        "outputs": ["trade_lifecycle_detail.csv", "trade_lifecycle_summary.csv"],
    },
    {
        "name": "Trade replay intelligence",
        "script": "trade_replay_engine.py",
        "required": False,
        "outputs": ["trade_replay_detail.csv", "trade_replay_summary.csv", "trade_replay_examples.csv"],
    },
    {
        "name": "Dynamic trade management research",
        "script": "dynamic_trade_management_engine.py",
        "required": False,
        "outputs": [
            "dynamic_trade_management_detail.csv",
            "dynamic_trade_management_summary.csv",
            "dynamic_recovery_analysis.csv",
            "dynamic_spread_liquidity_shocks.csv",
            "dynamic_trade_management_recommendations.json",
        ],
    },
    {
        "name": "Adaptive exit research",
        "script": "adaptive_exit_research_engine.py",
        "required": False,
        "outputs": [
            "adaptive_exit_research_detail.csv",
            "adaptive_exit_research_summary.csv",
            "adaptive_exit_rule_diagnostics.csv",
            "adaptive_exit_recommendations.json",
        ],
    },
    {
        "name": "Composite behaviour scoring",
        "script": "composite_behaviour_engine.py",
        "required": False,
        "outputs": [
            "composite_behaviour_detail.csv",
            "composite_behaviour_summary.csv",
            "composite_false_positive_signatures.csv",
            "composite_behaviour_recommendations.json",
        ],
    },
    {
        "name": "Behaviour-aware candidate diagnostics",
        "script": "behaviour_candidate_diagnostics_engine.py",
        "required": False,
        "outputs": [
            "behaviour_candidate_diagnostics_detail.csv",
            "behaviour_candidate_diagnostics_summary.csv",
            "behaviour_candidate_risk_factors.csv",
            "paper_trade_entry_behaviour_link.csv",
            "behaviour_candidate_diagnostics_recommendations.json",
        ],
    },
    {
        "name": "Regional market intelligence",
        "script": "market_region_engine.py",
        "required": False,
        "outputs": [
            "market_region_map.csv",
            "regional_market_summary.csv",
            "regional_behaviour_summary.csv",
            "regional_false_positive_summary.csv",
            "regional_market_recommendations.json",
            "market_region_overrides.csv",
        ],
    },
    {
        "name": "Dynamic weight refresh",
        "script": "dynamic_weight_engine.py",
        "required": False,
        "outputs": ["live_component_weights.json"],
    },
    {
        "name": "Session integrity audit v13.6",
        "script": "session_integrity_audit_v13_6.py",
        "required": False,
        "outputs": ["session_integrity_summary_v13_6.csv", "session_trade_distribution_v13_6.csv"],
    },
    {
        "name": "Behavioural response review v13.6",
        "script": "behavioural_response_review_v13_6.py",
        "required": False,
        "outputs": ["behavioural_response_review_v13_6.csv", "behavioural_response_by_session_v13_6.csv"],
    },
    {
        "name": "Unified research status v13.6.1",
        "script": "research_status_engine.py",
        "required": False,
        "outputs": ["research_status_summary.csv", "research_status_alerts.csv"],
    },
]

KEY_OUTPUTS = sorted(set(sum((step["outputs"] for step in PIPELINE), []))) + [
    "strategy_backtest_results.csv",
    "strategy_backtest_detail.csv",
    "temporal_edge_summary.csv",
    "temporal_edge_detail.csv",
    "strategy_recommendation.json",
    "rejection_stats.json",
    "betfair_opportunities.csv",
]




def mirror_exports_to_root() -> int:
    """Compatibility bridge while scripts still expect root-level CSV/JSON files."""
    EXPORTS_DIR.mkdir(exist_ok=True)
    count = 0
    if not EXPORTS_DIR.exists():
        return 0
    for src in EXPORTS_DIR.iterdir():
        if not src.is_file():
            continue
        dst = PROJECT_ROOT / src.name
        if not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
            shutil.copy2(src, dst)
            count += 1
    return count

def mirror_root_outputs_to_exports() -> int:
    """Copy generated root outputs into Exports after each step."""
    EXPORTS_DIR.mkdir(exist_ok=True)
    count = 0
    names = set(KEY_OUTPUTS)
    for pattern in ["*_summary.csv", "*_detail.csv", "*_examples.csv", "*_recommendations.json", "*_diagnostics.csv", "*_analysis.csv", "*_shocks.csv", "*_signatures.csv", "*_scorecard.csv", "*_summary.json", "live_component_weights.json", "quality_candidates.csv"]:
        for src in PROJECT_ROOT.glob(pattern):
            if src.is_file() and src.parent == PROJECT_ROOT:
                names.add(src.name)
    for name in names:
        src = PROJECT_ROOT / name
        if src.exists() and src.is_file():
            dst = EXPORTS_DIR / name
            if not dst.exists() or src.stat().st_mtime > dst.stat().st_mtime:
                shutil.copy2(src, dst)
                count += 1
    return count

def now_stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_UTC")


def file_info(path: Path) -> Dict[str, Any]:
    if not path.exists():
        return {"exists": False}
    stat = path.stat()
    return {
        "exists": True,
        "size_bytes": stat.st_size,
        "modified_utc": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
    }


def run_step(step: Dict[str, Any], run_dir: Path) -> Dict[str, Any]:
    script = ENGINES_DIR / step["script"]
    if not script.exists():
        script = PROJECT_ROOT / step["script"]
    result: Dict[str, Any] = {
        "name": step["name"],
        "script": step["script"],
        "status": "not_run",
        "returncode": None,
        "seconds": None,
        "outputs": {},
    }

    if not script.exists():
        result["status"] = "missing_script"
        result["message"] = f"{step['script']} not found, skipped."
        for out in step["outputs"]:
            result["outputs"][out] = file_info(PROJECT_ROOT / out)
        return result

    started = datetime.now(timezone.utc)
    print("\n" + "=" * 80)
    print(f"Running: {step['name']} ({step['script']})")
    print("=" * 80)

    proc = subprocess.run(
        [sys.executable, str(script)],
        cwd=str(PROJECT_ROOT),
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    ended = datetime.now(timezone.utc)
    seconds = round((ended - started).total_seconds(), 2)

    (run_dir / f"{script.stem}.stdout.txt").write_text(proc.stdout or "", encoding="utf-8")
    (run_dir / f"{script.stem}.stderr.txt").write_text(proc.stderr or "", encoding="utf-8")

    if proc.stdout:
        print(proc.stdout[-4000:])
    if proc.stderr:
        print("STDERR:")
        print(proc.stderr[-4000:])

    result["returncode"] = proc.returncode
    result["seconds"] = seconds
    result["status"] = "ok" if proc.returncode == 0 else "error"

    mirror_root_outputs_to_exports()

    for out in step["outputs"]:
        result["outputs"][out] = file_info(PROJECT_ROOT / out)

    return result


def read_csv_safe(filename: str) -> pd.DataFrame:
    path = PROJECT_ROOT / filename
    if not path.exists() or path.stat().st_size == 0:
        return pd.DataFrame()
    try:
        return pd.read_csv(path)
    except Exception:
        return pd.DataFrame()


def read_json_safe(filename: str) -> Dict[str, Any]:
    path = PROJECT_ROOT / filename
    if not path.exists() or path.stat().st_size == 0:
        return {}
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}


def first_value(df: pd.DataFrame, column: str, default: Any = None) -> Any:
    if df.empty or column not in df.columns:
        return default
    val = df.iloc[0][column]
    if pd.isna(val):
        return default
    if hasattr(val, "item"):
        try:
            return val.item()
        except Exception:
            pass
    return val


def build_scorecard() -> pd.DataFrame:
    rows: List[Dict[str, Any]] = []

    quality_summary = read_csv_safe("quality_score_summary.csv")
    if not quality_summary.empty:
        total = int(quality_summary["count"].sum()) if "count" in quality_summary else len(read_csv_safe("quality_candidates.csv"))
        a_count = 0
        if {"quality_grade", "count"}.issubset(quality_summary.columns):
            a_rows = quality_summary[quality_summary["quality_grade"].astype(str).str.upper() == "A"]
            if not a_rows.empty:
                a_count = int(a_rows["count"].sum())
        rows.append({"section": "Candidate quality", "metric": "Total quality rows", "value": total, "note": "Generated by candidate_quality_engine.py"})
        rows.append({"section": "Candidate quality", "metric": "A-grade rows", "value": a_count, "note": "Higher grade should validate better over time"})

    validation = read_csv_safe("quality_outcome_validation_summary.csv")
    if not validation.empty and "quality_grade" in validation.columns:
        for _, row in validation.iterrows():
            grade = str(row.get("quality_grade", "unknown"))
            rows.append({
                "section": "Outcome validation",
                "metric": f"{grade} target 1-tick rate",
                "value": row.get("target_1_rate", ""),
                "note": f"validated={row.get('validated', '')}, clean={row.get('clean_target_rate', '')}",
            })

    lifecycle = read_csv_safe("trade_lifecycle_summary.csv")
    if lifecycle.empty:
        lifecycle = read_csv_safe("trade_replay_summary.csv")
    if not lifecycle.empty:
        sort_cols = [c for c in ["strike_rate", "target_first_rate", "trades", "count"] if c in lifecycle.columns]
        view = lifecycle.copy()
        if sort_cols:
            view = view.sort_values(sort_cols, ascending=[False] * len(sort_cols))
        for _, row in view.head(5).iterrows():
            label = row.get("path_type", row.get("lifecycle_type", row.get("category", "path")))
            rows.append({
                "section": "Path/lifecycle",
                "metric": str(label),
                "value": row.get("strike_rate", row.get("target_first_rate", row.get("trades", row.get("count", "")))),
                "note": "Top path behaviour by available summary",
            })

    dyn = read_csv_safe("dynamic_trade_management_summary.csv")
    if not dyn.empty:
        view = dyn.copy()
        pnl_col = "pnl" if "pnl" in view.columns else "pnl_total" if "pnl_total" in view.columns else None
        if pnl_col:
            view[pnl_col] = pd.to_numeric(view[pnl_col], errors="coerce")
            view = view.sort_values(pnl_col, ascending=False)
        scenario_col = "scenario" if "scenario" in view.columns else view.columns[0]
        for _, row in view.head(5).iterrows():
            rows.append({
                "section": "Dynamic management",
                "metric": str(row.get(scenario_col, "scenario")),
                "value": row.get(pnl_col, row.get("strike_rate", "")) if pnl_col else row.get("strike_rate", ""),
                "note": "Research only, not applied to live paper entries",
            })

    exit_summary = read_csv_safe("adaptive_exit_research_summary.csv")
    if not exit_summary.empty:
        view = exit_summary.copy()
        pnl_col = "pnl_total" if "pnl_total" in view.columns else "pnl" if "pnl" in view.columns else None
        if pnl_col:
            view[pnl_col] = pd.to_numeric(view[pnl_col], errors="coerce")
            view = view.sort_values(pnl_col, ascending=False)
        scenario_col = "scenario" if "scenario" in view.columns else view.columns[0]
        for _, row in view.head(5).iterrows():
            rows.append({
                "section": "Adaptive exit research",
                "metric": str(row.get(scenario_col, "scenario")),
                "value": row.get(pnl_col, row.get("strike_rate", "")) if pnl_col else row.get("strike_rate", ""),
                "note": "Research-only exit scenario comparison",
            })

    behaviour = read_csv_safe("composite_behaviour_summary.csv")
    if not behaviour.empty:
        view = behaviour.copy()
        if "avg_behaviour_score" in view.columns:
            view["avg_behaviour_score"] = pd.to_numeric(view["avg_behaviour_score"], errors="coerce")
            view = view.sort_values(["avg_behaviour_score", "trades"], ascending=[False, False])
        for _, row in view.head(5).iterrows():
            rows.append({
                "section": "Composite behaviour",
                "metric": str(row.get("composite_behaviour_type", "behaviour")),
                "value": row.get("avg_behaviour_score", row.get("target_hit_rate", "")),
                "note": f"trades={row.get('trades', '')}, target={row.get('target_hit_rate', '')}, pnl={row.get('total_actual_pnl', '')}",
            })


    diag = read_csv_safe("behaviour_candidate_diagnostics_summary.csv")
    if not diag.empty:
        view = diag.copy()
        if "stop_first_no_relief_proxy_rate" in view.columns:
            view["stop_first_no_relief_proxy_rate"] = pd.to_numeric(view["stop_first_no_relief_proxy_rate"], errors="coerce")
            view = view.sort_values(["stop_first_no_relief_proxy_rate", "signals"], ascending=[False, False])
        for _, row in view.head(5).iterrows():
            rows.append({
                "section": "Candidate diagnostics",
                "metric": str(row.get("behaviour_candidate_profile", "profile")) + " / " + str(row.get("behaviour_risk_band", "band")),
                "value": row.get("stop_first_no_relief_proxy_rate", row.get("avg_behaviour_false_positive_risk", "")),
                "note": f"signals={row.get('signals', '')}, target={row.get('target_1_rate', '')}, risk={row.get('avg_behaviour_false_positive_risk', '')}",
            })

    regional = read_csv_safe("regional_market_summary.csv")
    if not regional.empty:
        view = regional.copy()
        if "paper_trades" in view.columns:
            view["paper_trades"] = pd.to_numeric(view["paper_trades"], errors="coerce")
            view = view.sort_values(["paper_trades", "closed_trades"], ascending=[False, False])
        for _, row in view.head(5).iterrows():
            rows.append({
                "section": "Regional intelligence",
                "metric": str(row.get("market_region", "region")),
                "value": row.get("paper_trades", row.get("snapshot_rows", "")),
                "note": f"closed={row.get('closed_trades', '')}, strike={row.get('strike_rate', '')}, pnl={row.get('total_pnl', '')}",
            })

    temporal = read_csv_safe("temporal_edge_summary.csv")
    if not temporal.empty:
        view = temporal.copy()
        if "pnl_total" in view.columns:
            view["pnl_total"] = pd.to_numeric(view["pnl_total"], errors="coerce")
            view = view.sort_values(["pnl_total"], ascending=False)
        row = view.iloc[0]
        rows.append({
            "section": "Temporal edge",
            "metric": f"Best window/band: {row.get('time_window', '')} / {row.get('odds_band', '')}",
            "value": row.get("pnl_total", row.get("strike_rate", "")),
            "note": f"signals={row.get('signals', '')}, closed={row.get('closed', '')}",
        })

    weights = read_json_safe("live_component_weights.json")
    if weights:
        rows.append({
            "section": "Adaptive weights",
            "metric": "Active component weights found",
            "value": len(weights) if isinstance(weights, dict) else "yes",
            "note": "Use only in paper scoring until strongly validated",
        })


    session_integrity = read_csv_safe("session_integrity_summary_v13_6.csv")
    if not session_integrity.empty:
        fails = int(session_integrity["status"].astype(str).str.upper().eq("FAIL").sum()) if "status" in session_integrity.columns else 0
        warns = int(session_integrity["status"].astype(str).str.upper().eq("WARNING").sum()) if "status" in session_integrity.columns else 0
        rows.append({"section": "Session integrity", "metric": "Integrity failures", "value": fails, "note": f"warnings={warns}; generated by session_integrity_audit_v13_6.py"})

    behaviour_response = read_csv_safe("behavioural_response_review_v13_6.csv")
    if not behaviour_response.empty:
        view = behaviour_response.copy()
        if "avg_profit_per_trade" in view.columns:
            view["avg_profit_per_trade"] = pd.to_numeric(view["avg_profit_per_trade"], errors="coerce")
            view = view.sort_values("avg_profit_per_trade", ascending=False)
        for _, row in view.head(5).iterrows():
            rows.append({
                "section": "Behavioural response v13.6",
                "metric": str(row.get("behaviour_state", "state")),
                "value": row.get("net_profit", row.get("avg_profit_per_trade", "")),
                "note": f"trades={row.get('trades', '')}, strike={row.get('strike_rate', '')}",
            })

    research_status = read_csv_safe("research_status_summary.csv")
    if not research_status.empty and "status" in research_status.columns:
        fails = int(research_status["status"].astype(str).str.upper().eq("FAIL").sum())
        warns = int(research_status["status"].astype(str).str.upper().eq("WARNING").sum())
        rows.append({"section": "Research control", "metric": "Research status alerts", "value": fails + warns, "note": f"failures={fails}, warnings={warns}"})

    if not rows:
        rows.append({
            "section": "System",
            "metric": "No research outputs found",
            "value": 0,
            "note": "Run engines or let scanner gather more data first",
        })

    return pd.DataFrame(rows)


def build_recommendations(scorecard: pd.DataFrame) -> List[str]:
    recs = []
    exit_summary = read_csv_safe("adaptive_exit_research_summary.csv")
    if not exit_summary.empty:
        pnl_col = "pnl_total" if "pnl_total" in exit_summary.columns else "pnl" if "pnl" in exit_summary.columns else None
        scenario_col = "scenario" if "scenario" in exit_summary.columns else exit_summary.columns[0]
        if pnl_col:
            view = exit_summary.copy()
            view[pnl_col] = pd.to_numeric(view[pnl_col], errors="coerce")
            best = view.sort_values(pnl_col, ascending=False).iloc[0]
            recs.append(f"Best adaptive-exit research scenario currently appears to be '{best.get(scenario_col)}' with {pnl_col}={best.get(pnl_col)}. Treat as research only.")
    dyn = read_csv_safe("dynamic_trade_management_summary.csv")
    if not dyn.empty:
        recs.append("Review dynamic management dashboard before changing exits. Look for scenarios that improve P/L without reducing sample size too far.")
    replay = read_csv_safe("trade_replay_summary.csv")
    if not replay.empty and "path_type" in replay.columns:
        recs.append("Use replay dashboard to inspect CLEAN_TARGET and STOP_FIRST paths visually before changing entry filters.")
    behaviour = read_csv_safe("composite_behaviour_summary.csv")
    if not behaviour.empty:
        recs.append("Review composite behaviour scoring before changing entry filters. It separates fast clean paths from false-positive path signatures.")
    diag = read_csv_safe("behaviour_candidate_diagnostics_summary.csv")
    if not diag.empty:
        recs.append("Review behaviour-aware candidate diagnostics before changing scanner filters. It links entry conditions to later false-positive path behaviour.")
    regional = read_csv_safe("regional_market_summary.csv")
    if not regional.empty:
        recs.append("Use regional intelligence before adding overseas markets. Keep UK/IE, AUS, USA and minor regions segmented until each has enough closed trades.")
    validation = read_csv_safe("quality_outcome_validation_summary.csv")
    if not validation.empty:
        recs.append("Continue gathering paper trades until each serious grade/path bucket has a meaningful sample. Tiny samples are confidence theatre.")
    recs.append("Do not enable live-money automation from this research run. Paper validation remains mandatory.")
    return recs


def copy_outputs(run_dir: Path) -> Dict[str, Dict[str, Any]]:
    copied: Dict[str, Dict[str, Any]] = {}
    outputs_dir = run_dir / "outputs"
    outputs_dir.mkdir(exist_ok=True)
    for name in KEY_OUTPUTS:
        src = PROJECT_ROOT / name
        info = file_info(src)
        copied[name] = info
        if info.get("exists"):
            try:
                shutil.copy2(src, outputs_dir / name)
            except Exception as exc:
                copied[name]["copy_error"] = str(exc)
    return copied


def main() -> None:
    RUNS_DIR.mkdir(exist_ok=True)
    run_id = now_stamp()
    run_dir = RUNS_DIR / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    print("\n" + "=" * 80)
    print("BETFAIR RESEARCH ORCHESTRATOR v13.6.1 - UNIFIED RESEARCH CONTROL LAYER")
    print("=" * 80)
    print(f"Run id: {run_id}")
    print(f"Project root: {PROJECT_ROOT}")
    print(f"Engines dir: {ENGINES_DIR}")
    print("Research-only orchestration. No scanner/trading logic is changed.")
    print("Legacy trade_path/path_calibration stages are retired and skipped deliberately.")
    restored = mirror_exports_to_root()
    if restored:
        print(f"Restored {restored} export file(s) to root for legacy engine compatibility.")

    step_results = []
    for step in PIPELINE:
        step_results.append(run_step(step, run_dir))

    scorecard = build_scorecard()
    recommendations = build_recommendations(scorecard)
    copied_outputs = copy_outputs(run_dir)

    scorecard.to_csv(CURRENT_SCORECARD_CSV, index=False)
    scorecard.to_csv(run_dir / "v12_research_scorecard.csv", index=False)

    summary = {
        "version": "v13_6_1_unified_research_control_layer",
        "run_id": run_id,
        "created_utc": datetime.now(timezone.utc).isoformat(),
        "project_root": str(PROJECT_ROOT),
        "status_counts": pd.Series([s["status"] for s in step_results]).value_counts().to_dict(),
        "steps": step_results,
        "copied_outputs": copied_outputs,
        "recommendations": recommendations,
    }

    (run_dir / "v12_research_summary.json").write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    CURRENT_SUMMARY_JSON.write_text(json.dumps(summary, indent=2, default=str), encoding="utf-8")
    mirrored = mirror_root_outputs_to_exports()

    print("\n" + "=" * 80)
    print("V12 RESEARCH SCORECARD")
    print("=" * 80)
    print(scorecard.to_string(index=False))

    print("\nRecommendations:")
    for rec in recommendations:
        print(f"- {rec}")

    print("\nSaved:")
    print(f"- {CURRENT_SUMMARY_JSON.name}")
    print(f"- {CURRENT_SCORECARD_CSV.name}")
    print(f"- research_runs/{run_id}/")
    print(f"- Exports/ mirror updated ({mirrored} file copy operations)")


if __name__ == "__main__":
    main()
