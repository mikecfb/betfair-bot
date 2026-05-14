from __future__ import annotations

import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
checks = [
    ROOT / "Dashboards" / "unified_research_dashboard_v14_8.py",
    ROOT / "Dashboards" / "executive_intelligence_dashboard_v14_8_1.py",
]


def main():
    print("v14.8.1 Executive Dashboard verification")
    ok = True
    for path in checks:
        if not path.exists():
            print(f"MISSING: {path}")
            ok = False
            continue
        try:
            py_compile.compile(str(path), doraise=True)
            print(f"OK syntax: {path.name}")
        except Exception as e:
            print(f"FAILED syntax: {path.name}: {e}")
            ok = False
    required_or_useful = [
        "Exports/adaptive_execution_summary_v14_8.csv",
        "behavioural_confidence_summary_v14_4.csv",
        "api_compliance_status_v14_7.json",
        "regional_research_candidates.csv",
    ]
    for rel in required_or_useful:
        p = ROOT / rel
        print(("FOUND" if p.exists() else "OPTIONAL/MISSING") + f": {rel}")
    if not ok:
        raise SystemExit(1)
    print("v14.8.1 dashboard verification complete.")

if __name__ == "__main__":
    main()
