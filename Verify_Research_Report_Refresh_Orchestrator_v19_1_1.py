"""Verifier for Research Report Refresh Orchestrator v19.1 async patch."""
from __future__ import annotations

import ast
import sys
from pathlib import Path

REQUIRED = [
    "Tools/research_report_refresh_orchestrator_v19_1.py",
    "Dashboards/research_report_refresh_dashboard_v19_1.py",
    "run_research_report_refresh_orchestrator_v19_1.py",
    "Launch_Research_Report_Refresh_Orchestrator_v19_1.bat",
    "Docs/README_RESEARCH_REPORT_REFRESH_ORCHESTRATOR_v19_1.md",
]

FORBIDDEN = [
    "placeOrders",
    "place_orders",
    "cancelOrders",
    "replaceOrders",
    "updateOrders",
    "strategy_config.json",
    "betfair_edge_bot.py",
    "ALTER TABLE",
    "DROP TABLE",
    "CREATE TABLE paper_trades",
]

REQUIRED_MARKERS = [
    "start_async_refresh",
    "subprocess.Popen",
    "--start",
    "refresh_async_job_v19_1.json",
    "refresh_orchestrator.lock",
    "approved_runner_scripts_only",
    "installs_background_service",
    "calls_betfair_api",
    "places_orders",
]


def check_syntax(path: Path) -> None:
    ast.parse(path.read_text(encoding="utf-8"))


def main() -> int:
    root = Path.cwd()
    failures = []
    for rel in REQUIRED:
        p = root / rel
        if p.exists():
            print(f"PASS exists: {rel}")
        else:
            print(f"FAIL missing: {rel}")
            failures.append(f"missing {rel}")

    for rel in ["Tools/research_report_refresh_orchestrator_v19_1.py", "Dashboards/research_report_refresh_dashboard_v19_1.py", "run_research_report_refresh_orchestrator_v19_1.py"]:
        p = root / rel
        if p.exists():
            try:
                check_syntax(p)
                print(f"PASS syntax: {rel}")
            except Exception as exc:
                print(f"FAIL syntax: {rel}: {exc}")
                failures.append(f"syntax {rel}: {exc}")

    combined = "\n".join((root / rel).read_text(encoding="utf-8", errors="ignore") for rel in REQUIRED if (root / rel).exists())
    for marker in REQUIRED_MARKERS:
        if marker in combined:
            print(f"PASS async/safety marker: {marker}")
        else:
            print(f"FAIL missing marker: {marker}")
            failures.append(f"marker {marker}")

    for forbidden in FORBIDDEN:
        if forbidden in combined:
            print(f"FAIL forbidden token present: {forbidden}")
            failures.append(f"forbidden {forbidden}")
        else:
            print(f"PASS forbidden absent: {forbidden}")

    if failures:
        print("Verification FAIL")
        for f in failures:
            print(" -", f)
        return 1
    print("Verification PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
