"""
Research Report Refresh Orchestrator v19.1
Research-only orchestration layer for refreshing derived report exports.

Safety position:
- Does not call Betfair API directly.
- Does not place orders.
- Does not modify scanner, cadence, strategy_config, DB schema, or DB rows.
- Only invokes approved local report runner scripts with --once.
- Writes only to Exports/ResearchReportRefreshOrchestrator_v19_1.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import time
import traceback
from dataclasses import dataclass, asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Tuple

VERSION = "v19_1"
TOOL_NAME = "Research Report Refresh Orchestrator v19.1"
EXPORT_DIR = Path("Exports") / "ResearchReportRefreshOrchestrator_v19_1"
LOCK_FILE = EXPORT_DIR / "refresh_orchestrator.lock"
STATUS_JSON = EXPORT_DIR / "refresh_status_v19_1.json"
LAST_RUN_JSON = EXPORT_DIR / "refresh_last_run_v19_1.json"
HISTORY_CSV = EXPORT_DIR / "refresh_history_v19_1.csv"
ERRORS_CSV = EXPORT_DIR / "refresh_errors_v19_1.csv"
PLAIN_ENGLISH_MD = EXPORT_DIR / "refresh_plain_english_report_v19_1.md"
ASYNC_JOB_JSON = EXPORT_DIR / "refresh_async_job_v19_1.json"

APPROVED_RUNNERS = {
    "live_shadow": {
        "label": "Live Shadow Paper Trader",
        "script": "run_live_shadow_paper_trader_v19_1.py",
        "command": [sys.executable, "run_live_shadow_paper_trader_v19_1.py", "--once"],
        "stale_after_minutes": 10,
        "marker_paths": [
            "Exports/LiveShadowPaperTrader_v19_1/live_shadow_status_v19_1.json",
            "Exports/LiveShadowPaperTrader_v19_1/live_shadow_trade_ledger_v19_1.csv",
            "Exports/LiveShadowPaperTrader_v19_1/daily_operational_report_v19_1.csv",
        ],
        "required": True,
    },
    "selectivity": {
        "label": "Selectivity Governance Refinement",
        "script": "run_selectivity_governance_refinement_v19_1.py",
        "command": [sys.executable, "run_selectivity_governance_refinement_v19_1.py", "--once"],
        "stale_after_minutes": 15,
        "marker_paths": [
            "Exports/SelectivityGovernanceRefinement_v19_1/selectivity_governance_status_v19_1.json",
            "Exports/SelectivityGovernanceRefinement_v19_1/selectivity_profile_comparison_v19_1.csv",
        ],
        "required": True,
    },
    "aus": {
        "label": "AUS Region Comparative Intelligence",
        "script": "run_aus_region_comparative_intelligence_v19_1.py",
        "command": [sys.executable, "run_aus_region_comparative_intelligence_v19_1.py", "--once"],
        "stale_after_minutes": 30,
        "marker_paths": [
            "Exports/AUSRegionComparativeIntelligence_v19_1/aus_region_comparative_status_v19_1.json",
            "Exports/AUSRegionComparativeIntelligence_v19_1/region_selectivity_profile_comparison_v19_1.csv",
        ],
        "required": True,
    },
    "portfolio": {
        "label": "Portfolio Intelligence Centre",
        "script": "run_portfolio_intelligence_centre_v19_1.py",
        "command": [sys.executable, "run_portfolio_intelligence_centre_v19_1.py", "--once"],
        "stale_after_minutes": 60,
        "marker_paths": [
            "Exports/PortfolioIntelligenceCentre_v19_1/portfolio_intelligence_status_v19_1.json",
            "Exports/PortfolioIntelligenceCentre_v19_1/portfolio_plain_english_summary_v19_1.md",
        ],
        "required": False,
    },
    "observation": {
        "label": "Observation Control Centre",
        "script": "run_observation_control_centre_v19_1.py",
        "command": [sys.executable, "run_observation_control_centre_v19_1.py", "--once"],
        "stale_after_minutes": 5,
        "marker_paths": [
            "Exports/ObservationControlCentre_v19_1/observation_control_summary_v19_1.json",
            "Exports/ObservationControlCentre_v19_1/observation_system_freshness_v19_1.csv",
        ],
        "required": True,
    },
}

REFRESH_ORDER = ["live_shadow", "selectivity", "aus", "portfolio", "observation"]

@dataclass
class FreshnessRecord:
    key: str
    label: str
    script: str
    script_exists: bool
    enabled: bool
    stale_after_minutes: int
    marker_path: str
    marker_exists: bool
    marker_age_minutes: Optional[float]
    freshness_status: str
    plain_english: str

@dataclass
class RunResult:
    run_id: str
    generated_utc: str
    report_key: str
    report_label: str
    command: str
    started_utc: str
    finished_utc: str
    duration_seconds: float
    exit_code: int
    success: bool
    stdout_tail: str
    stderr_tail: str
    skipped: bool
    skip_reason: str


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(dt: Optional[datetime] = None) -> str:
    return (dt or now_utc()).isoformat()


def project_root() -> Path:
    return Path.cwd()


def ensure_export_dir() -> None:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)


def tail_text(text: str, max_chars: int = 5000) -> str:
    text = text or ""
    if len(text) <= max_chars:
        return text
    return text[-max_chars:]


def marker_age(path: Path) -> Optional[float]:
    if not path.exists():
        return None
    return max(0.0, (time.time() - path.stat().st_mtime) / 60.0)


def report_enabled(key: str, cfg: dict) -> bool:
    script_exists = Path(cfg["script"]).exists()
    return bool(script_exists or cfg.get("required", False))


def freshness_for_report(key: str, cfg: dict) -> FreshnessRecord:
    script_path = Path(cfg["script"])
    marker_candidates = [Path(p) for p in cfg.get("marker_paths", [])]
    existing_markers = [p for p in marker_candidates if p.exists()]
    marker = existing_markers[0] if existing_markers else marker_candidates[0] if marker_candidates else Path("")
    age = marker_age(marker) if str(marker) else None
    script_exists = script_path.exists()
    enabled = report_enabled(key, cfg)

    if not script_exists and not cfg.get("required", False):
        status = "OPTIONAL_MISSING"
        msg = f"{cfg['label']} is optional and its runner is not present."
    elif not script_exists:
        status = "RUNNER_MISSING"
        msg = f"{cfg['label']} runner is missing. It cannot be refreshed."
    elif not marker.exists():
        status = "MISSING"
        msg = f"{cfg['label']} output marker is missing and should be refreshed."
    elif age is not None and age > float(cfg["stale_after_minutes"]):
        status = "STALE"
        msg = f"{cfg['label']} is stale ({age:.1f} minutes old)."
    else:
        status = "FRESH"
        msg = f"{cfg['label']} is fresh."

    return FreshnessRecord(
        key=key,
        label=cfg["label"],
        script=cfg["script"],
        script_exists=script_exists,
        enabled=enabled,
        stale_after_minutes=int(cfg["stale_after_minutes"]),
        marker_path=str(marker),
        marker_exists=marker.exists(),
        marker_age_minutes=round(age, 2) if age is not None else None,
        freshness_status=status,
        plain_english=msg,
    )


def all_freshness() -> List[FreshnessRecord]:
    return [freshness_for_report(key, APPROVED_RUNNERS[key]) for key in REFRESH_ORDER]


def write_csv(path: Path, rows: List[dict], fieldnames: Optional[List[str]] = None, append: bool = False) -> None:
    ensure_export_dir()
    if fieldnames is None:
        keys = []
        for row in rows:
            for k in row.keys():
                if k not in keys:
                    keys.append(k)
        fieldnames = keys
    write_header = True
    mode = "w"
    if append and path.exists():
        mode = "a"
        write_header = False
    with path.open(mode, newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        if write_header:
            writer.writeheader()
        for row in rows:
            writer.writerow(row)


def append_history(results: List[RunResult]) -> None:
    if not results:
        return
    rows = [asdict(r) for r in results]
    write_csv(HISTORY_CSV, rows, append=True)
    error_rows = [row for row in rows if not row.get("success") and not row.get("skipped")]
    if error_rows:
        write_csv(ERRORS_CSV, error_rows, append=True)


def acquire_lock() -> Tuple[bool, str]:
    ensure_export_dir()
    payload = {"pid": os.getpid(), "created_utc": iso(), "tool": TOOL_NAME}
    try:
        fd = os.open(str(LOCK_FILE), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        return True, "lock_acquired"
    except FileExistsError:
        try:
            existing = json.loads(LOCK_FILE.read_text(encoding="utf-8"))
        except Exception:
            existing = {"error": "unable_to_read_lock"}
        return False, f"Another refresh appears to be running: {existing}"


def release_lock() -> None:
    try:
        LOCK_FILE.unlink(missing_ok=True)
    except Exception:
        pass



def read_lock_payload() -> Optional[dict]:
    try:
        if LOCK_FILE.exists():
            return json.loads(LOCK_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"error": str(exc)}
    return None


def write_async_job(payload: dict) -> None:
    ensure_export_dir()
    ASYNC_JOB_JSON.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def platform_detach_kwargs() -> dict:
    """Return subprocess kwargs that detach enough for Streamlit not to wait.

    We deliberately do not install a service or scheduled task. This only launches
    a normal child Python process that ends when the refresh run ends.
    """
    kwargs = {
        "cwd": str(project_root()),
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "stdin": subprocess.DEVNULL,
    }
    if os.name == "nt":
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)
    else:
        kwargs["start_new_session"] = True
    return kwargs


def start_async_refresh(refresh: str, stale_only: bool = False, dry_run: bool = False) -> dict:
    """Start a refresh job and return immediately.

    The worker is the same approved orchestrator script running in normal
    --refresh mode. It will acquire the lock, run approved report scripts, and
    write normal status/history outputs. The dashboard only launches this and
    then polls JSON files, so it never blocks for long-running reports.
    """
    ensure_export_dir()
    existing_lock = read_lock_payload()
    if existing_lock:
        payload = {
            "tool": TOOL_NAME,
            "version": VERSION,
            "generated_utc": iso(),
            "mode": "ASYNC_REFRESH_START",
            "accepted": False,
            "refresh": refresh,
            "stale_only": stale_only,
            "dry_run": dry_run,
            "reason": "refresh_already_running",
            "existing_lock": existing_lock,
            "safety": {
                "research_only": True,
                "calls_betfair_api": False,
                "places_orders": False,
                "approved_runner_scripts_only": True,
                "installs_background_service": False,
            },
        }
        write_async_job(payload)
        return payload

    runner = Path("run_research_report_refresh_orchestrator_v19_1.py")
    if not runner.exists():
        payload = {
            "tool": TOOL_NAME,
            "version": VERSION,
            "generated_utc": iso(),
            "mode": "ASYNC_REFRESH_START",
            "accepted": False,
            "refresh": refresh,
            "reason": f"runner_missing: {runner}",
        }
        write_async_job(payload)
        return payload

    cmd = [sys.executable, str(runner), "--refresh", refresh]
    if stale_only:
        cmd.append("--stale-only")
    if dry_run:
        cmd.append("--dry-run")

    proc = subprocess.Popen(cmd, **platform_detach_kwargs())
    payload = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": iso(),
        "mode": "ASYNC_REFRESH_START",
        "accepted": True,
        "refresh": refresh,
        "stale_only": stale_only,
        "dry_run": dry_run,
        "pid": proc.pid,
        "command": " ".join(cmd),
        "expected_outputs": {
            "status": str(STATUS_JSON),
            "history": str(HISTORY_CSV),
            "errors": str(ERRORS_CSV),
        },
        "plain_english": f"Started {refresh} refresh in background process {proc.pid}. Dashboard can be refreshed while it runs.",
        "safety": {
            "research_only": True,
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_strategy_config": False,
            "modifies_db_schema": False,
            "approved_runner_scripts_only": True,
            "installs_background_service": False,
        },
    }
    write_async_job(payload)

    # Update status immediately so the dashboard shows RUNNING without waiting.
    freshness = all_freshness()
    running_status = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": iso(),
        "mode": "ASYNC_REFRESH_RUNNING",
        "requested_refresh": refresh,
        "async_job_running": True,
        "async_job": payload,
        "success_count": 0,
        "failure_count": 0,
        "skipped_count": 0,
        "stale_or_missing_reports_after_run": sum(1 for f in freshness if f.freshness_status in {"STALE", "MISSING", "RUNNER_MISSING"}),
        "freshness": [asdict(f) for f in freshness],
        "last_results": [],
        "safety": payload["safety"],
    }
    STATUS_JSON.write_text(json.dumps(running_status, indent=2), encoding="utf-8")
    return payload

def select_reports(refresh: str, stale_only: bool = False) -> List[str]:
    if refresh == "all":
        keys = list(REFRESH_ORDER)
    elif refresh == "stale":
        keys = [r.key for r in all_freshness() if r.freshness_status in {"STALE", "MISSING", "RUNNER_MISSING"}]
    else:
        if refresh not in APPROVED_RUNNERS:
            raise ValueError(f"Unknown refresh target: {refresh}")
        keys = [refresh]
    if stale_only and refresh != "stale":
        stale_keys = {r.key for r in all_freshness() if r.freshness_status in {"STALE", "MISSING"}}
        keys = [k for k in keys if k in stale_keys]
    return [k for k in REFRESH_ORDER if k in keys]


def run_report(key: str, run_id: str, dry_run: bool = False) -> RunResult:
    cfg = APPROVED_RUNNERS[key]
    start = now_utc()
    script = Path(cfg["script"])
    command = list(cfg["command"])
    label = cfg["label"]
    if not script.exists():
        return RunResult(
            run_id=run_id,
            generated_utc=iso(),
            report_key=key,
            report_label=label,
            command=" ".join(command),
            started_utc=iso(start),
            finished_utc=iso(),
            duration_seconds=0.0,
            exit_code=127,
            success=False,
            stdout_tail="",
            stderr_tail=f"Runner not found: {script}",
            skipped=True,
            skip_reason="runner_missing_optional" if not cfg.get("required") else "runner_missing_required",
        )
    if dry_run:
        return RunResult(
            run_id=run_id,
            generated_utc=iso(),
            report_key=key,
            report_label=label,
            command=" ".join(command),
            started_utc=iso(start),
            finished_utc=iso(),
            duration_seconds=0.0,
            exit_code=0,
            success=True,
            stdout_tail="DRY RUN - command not executed",
            stderr_tail="",
            skipped=True,
            skip_reason="dry_run",
        )
    try:
        proc = subprocess.run(
            command,
            cwd=str(project_root()),
            text=True,
            capture_output=True,
            timeout=900,
        )
        finish = now_utc()
        return RunResult(
            run_id=run_id,
            generated_utc=iso(),
            report_key=key,
            report_label=label,
            command=" ".join(command),
            started_utc=iso(start),
            finished_utc=iso(finish),
            duration_seconds=round((finish - start).total_seconds(), 3),
            exit_code=int(proc.returncode),
            success=proc.returncode == 0,
            stdout_tail=tail_text(proc.stdout),
            stderr_tail=tail_text(proc.stderr),
            skipped=False,
            skip_reason="",
        )
    except subprocess.TimeoutExpired as e:
        finish = now_utc()
        return RunResult(
            run_id=run_id,
            generated_utc=iso(),
            report_key=key,
            report_label=label,
            command=" ".join(command),
            started_utc=iso(start),
            finished_utc=iso(finish),
            duration_seconds=round((finish - start).total_seconds(), 3),
            exit_code=124,
            success=False,
            stdout_tail=tail_text(e.stdout or ""),
            stderr_tail=f"Timed out after 900 seconds. {tail_text(e.stderr or '')}",
            skipped=False,
            skip_reason="",
        )
    except Exception:
        finish = now_utc()
        return RunResult(
            run_id=run_id,
            generated_utc=iso(),
            report_key=key,
            report_label=label,
            command=" ".join(command),
            started_utc=iso(start),
            finished_utc=iso(finish),
            duration_seconds=round((finish - start).total_seconds(), 3),
            exit_code=1,
            success=False,
            stdout_tail="",
            stderr_tail=traceback.format_exc(),
            skipped=False,
            skip_reason="",
        )


def make_summary(results: List[RunResult], requested: str, dry_run: bool = False) -> dict:
    freshness = all_freshness()
    success_count = sum(1 for r in results if r.success)
    fail_count = sum(1 for r in results if not r.success and not r.skipped)
    skipped_count = sum(1 for r in results if r.skipped)
    stale_count = sum(1 for f in freshness if f.freshness_status in {"STALE", "MISSING", "RUNNER_MISSING"})
    summary = {
        "tool": TOOL_NAME,
        "version": VERSION,
        "generated_utc": iso(),
        "mode": "RESEARCH_ONLY_REPORT_REFRESH",
        "requested_refresh": requested,
        "dry_run": dry_run,
        "results_run": len(results),
        "success_count": success_count,
        "failure_count": fail_count,
        "skipped_count": skipped_count,
        "stale_or_missing_reports_after_run": stale_count,
        "freshness": [asdict(f) for f in freshness],
        "last_results": [asdict(r) for r in results],
        "async_job_running": LOCK_FILE.exists(),
        "async_job": (json.loads(ASYNC_JOB_JSON.read_text(encoding="utf-8")) if ASYNC_JOB_JSON.exists() else {}),
        "lock": read_lock_payload(),
        "safety": {
            "research_only": True,
            "calls_betfair_api": False,
            "places_orders": False,
            "modifies_scanner": False,
            "modifies_cadence": False,
            "modifies_strategy_config": False,
            "modifies_db_schema": False,
            "modifies_db_rows": False,
            "writes_production_trade_tables": False,
            "installs_background_service": False,
            "approved_runner_scripts_only": True,
            "output_dir": str(EXPORT_DIR),
        },
        "approved_runners": {k: {kk: vv for kk, vv in v.items() if kk != "command"} for k, v in APPROVED_RUNNERS.items()},
    }
    return summary


def write_reports(summary: dict, results: List[RunResult]) -> None:
    ensure_export_dir()
    STATUS_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    LAST_RUN_JSON.write_text(json.dumps({"generated_utc": iso(), "last_results": [asdict(r) for r in results]}, indent=2), encoding="utf-8")
    lines = [
        f"# Research Report Refresh Orchestrator v19.1",
        "",
        f"Generated UTC: {summary['generated_utc']}",
        "",
        f"Requested refresh: **{summary['requested_refresh']}**",
        f"Dry run: **{summary['dry_run']}**",
        "",
        f"Success: **{summary['success_count']}**",
        f"Failures: **{summary['failure_count']}**",
        f"Skipped: **{summary['skipped_count']}**",
        f"Stale/missing after run: **{summary['stale_or_missing_reports_after_run']}**",
        "",
        "## Plain-English Status",
    ]
    if summary["failure_count"] > 0:
        lines.append("One or more report refreshes failed. Review refresh_errors_v19_1.csv before trusting the downstream dashboard. Software has once again demanded supervision.")
    elif summary["results_run"] == 0:
        lines.append("No reports were refreshed. Either everything was fresh or no eligible runner was available.")
    elif summary["stale_or_missing_reports_after_run"] > 0:
        lines.append("Refresh completed, but at least one report is still stale or missing. This may be an optional component or a failed upstream report.")
    else:
        lines.append("Refresh completed successfully and monitored reports appear fresh.")
    lines.extend(["", "## Freshness", ""])
    for f in summary["freshness"]:
        lines.append(f"- **{f['label']}**: {f['freshness_status']} - {f['plain_english']}")
    PLAIN_ENGLISH_MD.write_text("\n".join(lines) + "\n", encoding="utf-8")


def perform_refresh(refresh: str, stale_only: bool = False, dry_run: bool = False) -> dict:
    ensure_export_dir()
    ok, lock_msg = acquire_lock()
    if not ok:
        summary = make_summary([], requested=refresh, dry_run=dry_run)
        summary["lock_error"] = lock_msg
        summary["failure_count"] = 1
        STATUS_JSON.write_text(json.dumps(summary, indent=2), encoding="utf-8")
        return summary
    try:
        run_id = f"refresh_{int(time.time())}_{os.getpid()}"
        keys = select_reports(refresh, stale_only=stale_only)
        results = [run_report(k, run_id=run_id, dry_run=dry_run) for k in keys]
        append_history(results)
        summary = make_summary(results, requested=refresh, dry_run=dry_run)
        write_reports(summary, results)
        return summary
    finally:
        release_lock()


def status_only() -> dict:
    ensure_export_dir()
    summary = make_summary([], requested="status", dry_run=False)
    write_reports(summary, [])
    return summary


def watch_loop(interval: int, stale_only: bool = True, dry_run: bool = False) -> None:
    print(f"{TOOL_NAME} watch mode started. interval={interval}s stale_only={stale_only}. Ctrl+C to stop.")
    try:
        while True:
            target = "stale" if stale_only else "all"
            summary = perform_refresh(target, stale_only=False, dry_run=dry_run)
            print(json.dumps({
                "generated_utc": summary.get("generated_utc"),
                "requested_refresh": summary.get("requested_refresh"),
                "success_count": summary.get("success_count"),
                "failure_count": summary.get("failure_count"),
                "stale_or_missing_after": summary.get("stale_or_missing_reports_after_run"),
            }, indent=2))
            time.sleep(max(30, int(interval)))
    except KeyboardInterrupt:
        print("Watch mode stopped by user.")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--refresh", choices=["all", "stale", *APPROVED_RUNNERS.keys()], help="Refresh target synchronously")
    parser.add_argument("--start", choices=["all", "stale", *APPROVED_RUNNERS.keys()], help="Start refresh asynchronously and return immediately")
    parser.add_argument("--stale-only", action="store_true", help="With --refresh all/individual, skip reports that are fresh")
    parser.add_argument("--status", action="store_true", help="Write status/freshness only; do not run reports")
    parser.add_argument("--list", action="store_true", help="List approved reports and commands")
    parser.add_argument("--watch", action="store_true", help="Run interval mode explicitly")
    parser.add_argument("--interval", type=int, default=300, help="Watch interval in seconds")
    parser.add_argument("--dry-run", action="store_true", help="Show what would run without executing runners")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = parse_args(argv)
    if args.list:
        print(json.dumps({k: {**v, "command": " ".join(v["command"])} for k, v in APPROVED_RUNNERS.items()}, indent=2))
        return 0
    if args.start:
        print(json.dumps(start_async_refresh(args.start, stale_only=args.stale_only, dry_run=args.dry_run), indent=2))
        return 0
    if args.watch:
        watch_loop(interval=args.interval, stale_only=args.stale_only or not args.refresh, dry_run=args.dry_run)
        return 0
    if args.status or not args.refresh:
        print(json.dumps(status_only(), indent=2))
        return 0
    summary = perform_refresh(args.refresh, stale_only=args.stale_only, dry_run=args.dry_run)
    print(json.dumps(summary, indent=2))
    return 1 if summary.get("failure_count", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
