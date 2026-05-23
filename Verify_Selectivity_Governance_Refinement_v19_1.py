"""Verifier for Selectivity & Governance Refinement v19.1."""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

REQUIRED = [
    Path("Engines/selectivity_governance_refinement_v19_1.py"),
    Path("Dashboards/selectivity_governance_dashboard_v19_1.py"),
    Path("run_selectivity_governance_refinement_v19_1.py"),
    Path("Launch_Selectivity_Governance_Refinement_v19_1.bat"),
    Path("Launch_Selectivity_Governance_Dashboard_v19_1.bat"),
    Path("Docs/README_SELECTIVITY_GOVERNANCE_REFINEMENT_v19_1.md"),
]

SCAN_FILES = [
    Path("Engines/selectivity_governance_refinement_v19_1.py"),
    Path("Dashboards/selectivity_governance_dashboard_v19_1.py"),
    Path("run_selectivity_governance_refinement_v19_1.py"),
]

FORBIDDEN_RUNTIME_PATTERNS = [
    r"\bplaceOrders\b",
    r"\bplace_orders\b",
    r"\bcancelOrders\b",
    r"\bcancel_orders\b",
    r"\breplaceOrders\b",
    r"\breplace_orders\b",
    r"INSERT\s+INTO\s+paper_trades",
    r"UPDATE\s+paper_trades",
    r"ALTER\s+TABLE",
    r"DROP\s+TABLE",
    r"CREATE\s+TABLE",
    r"betfairlightweight\.APIClient",
]

PROTECTED_MUTATION_PATTERNS = [
    r"open\([^\)]*strategy_config\.json[^\)]*,\s*['\"]w",
    r"Path\([^\)]*strategy_config\.json[^\)]*\)\.write_text",
    r"sqlite3\.connect\([^\)]*mode=rw",
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def check_exists(results: list[str]) -> bool:
    ok = True
    for path in REQUIRED:
        if path.exists():
            results.append(f"PASS exists: {path}")
        else:
            results.append(f"FAIL missing: {path}")
            ok = False
    return ok


def check_syntax(results: list[str]) -> bool:
    ok = True
    for path in [p for p in SCAN_FILES if p.suffix == ".py"]:
        try:
            ast.parse(read(path), filename=str(path))
            results.append(f"PASS syntax: {path}")
        except Exception as exc:
            results.append(f"FAIL syntax: {path}: {exc}")
            ok = False
    return ok


def strip_safety_literal_blocks(text: str) -> str:
    # Avoid false positives from the verifier/engine listing forbidden words as text.
    text = re.sub(r"PROHIBITED_STRINGS\s*=\s*\[[\s\S]*?\]\n", "", text)
    return text


def check_safety(results: list[str]) -> bool:
    ok = True
    for path in SCAN_FILES:
        text = strip_safety_literal_blocks(read(path))
        for pat in FORBIDDEN_RUNTIME_PATTERNS + PROTECTED_MUTATION_PATTERNS:
            if re.search(pat, text, flags=re.IGNORECASE):
                results.append(f"FAIL forbidden pattern {pat} in {path}")
                ok = False
        if path.name == "selectivity_governance_refinement_v19_1.py":
            required_safety = [
                '"calls_betfair_api": False',
                '"places_orders": False',
                '"modifies_scanner": False',
                '"modifies_cadence": False',
                '"modifies_strategy_config": False',
                '"modifies_db_schema": False',
                '"writes_production_trade_tables": False',
            ]
            for item in required_safety:
                if item in text:
                    results.append(f"PASS safety flag present: {item}")
                else:
                    results.append(f"FAIL missing safety flag: {item}")
                    ok = False
    return ok


def check_output_isolation(results: list[str]) -> bool:
    engine = read(Path("Engines/selectivity_governance_refinement_v19_1.py"))
    checks = [
        "SelectivityGovernanceRefinement_v19_1",
        "LiveShadowPaperTrader_v19_1",
        "selectivity_profile_comparison_v19_1.csv",
        "daily_selectivity_plain_english_report_v19_1.md",
    ]
    ok = True
    for c in checks:
        if c in engine:
            results.append(f"PASS output/input reference: {c}")
        else:
            results.append(f"FAIL missing reference: {c}")
            ok = False
    return ok


def main() -> int:
    results: list[str] = []
    ok = True
    ok &= check_exists(results)
    ok &= check_syntax(results)
    ok &= check_safety(results)
    ok &= check_output_isolation(results)
    Path("TEST_RESULTS_SELECTIVITY_GOVERNANCE_REFINEMENT_v19_1.txt").write_text("\n".join(results), encoding="utf-8")
    print("Verification PASS" if ok else "Verification FAIL")
    for line in results:
        print(line)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
