from __future__ import annotations

import ast
import json
from pathlib import Path

REQUIRED = [
    "Engines/longitudinal_data_governance_v19_1.py",
    "Dashboards/longitudinal_data_governance_dashboard_v19_1.py",
    "Dashboards/portfolio_intelligence_centre_v19_1_data_safe.py",
    "run_longitudinal_data_governance_v19_1.py",
    "Launch_Longitudinal_Data_Governance_v19_1.bat",
    "Docs/README_LONGITUDINAL_DATA_GOVERNANCE_v19_1.md",
]

SYNTAX = [
    "Engines/longitudinal_data_governance_v19_1.py",
    "Dashboards/longitudinal_data_governance_dashboard_v19_1.py",
    "Dashboards/portfolio_intelligence_centre_v19_1_data_safe.py",
    "run_longitudinal_data_governance_v19_1.py",
]

FORBIDDEN_CALLS = [
    "place_orders(",
    "placeOrders(",
    ".place_orders(",
    ".placeOrders(",
    "login_interactive(",
    "trading.login(",
    "betfairlightweight.APIClient(",
    "ALTER TABLE",
    "DROP TABLE",
    "DELETE FROM",
    "UPDATE strategy_config",
]

ALLOWED_WRITE_PREFIX = "Exports/LongitudinalDataGovernance_v19_1"


def main() -> int:
    problems = []
    for rel in REQUIRED:
        if Path(rel).exists():
            print(f"PASS exists: {rel}")
        else:
            problems.append(f"MISSING: {rel}")
            print(f"FAIL missing: {rel}")
    for rel in SYNTAX:
        try:
            ast.parse(Path(rel).read_text(encoding="utf-8"))
            print(f"PASS syntax: {rel}")
        except Exception as exc:
            problems.append(f"SYNTAX {rel}: {exc}")
            print(f"FAIL syntax: {rel}: {exc}")
    for rel in SYNTAX:
        text = Path(rel).read_text(encoding="utf-8") if Path(rel).exists() else ""
        for marker in FORBIDDEN_CALLS:
            if marker in text:
                problems.append(f"FORBIDDEN marker {marker!r} found in {rel}")
                print(f"FAIL forbidden: {marker} in {rel}")
    engine_text = Path("Engines/longitudinal_data_governance_v19_1.py").read_text(encoding="utf-8") if Path("Engines/longitudinal_data_governance_v19_1.py").exists() else ""
    for marker in ["LongitudinalDataGovernance_v19_1", "display_raw_nan", "valid_for_comparison", "Not available"]:
        if marker in engine_text:
            print(f"PASS governance marker: {marker}")
        else:
            problems.append(f"Missing governance marker: {marker}")
    if problems:
        print("Verification FAIL")
        print(json.dumps(problems, indent=2))
        return 1
    print("Verification PASS")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
