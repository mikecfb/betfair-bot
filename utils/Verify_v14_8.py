from __future__ import annotations

import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
checks = [
    ROOT / "Engines" / "adaptive_execution_intelligence_v14_8.py",
    ROOT / "Dashboards" / "unified_research_dashboard_v14_8.py",
]


def main():
    print("v14.8 verification starting...")
    ok = True
    for p in checks:
        try:
            py_compile.compile(str(p), doraise=True)
            print(f"OK syntax: {p.relative_to(ROOT)}")
        except Exception as e:
            ok = False
            print(f"FAIL syntax: {p}: {e}")
    if not ok:
        sys.exit(1)

    sys.path.insert(0, str(ROOT))
    from Engines.adaptive_execution_intelligence_v14_8 import run_analysis
    paths = run_analysis()
    print("v14.8 outputs generated:")
    for k, v in paths.items():
        print(f"  {k}: {v}")

    required = [
        ROOT / "Exports" / "adaptive_execution_summary_v14_8.csv",
        ROOT / "Exports" / "adaptive_execution_detail_v14_8.csv",
        ROOT / "Exports" / "adaptive_execution_archetype_summary_v14_8.csv",
        ROOT / "Exports" / "intelligence_to_execution_audit_v14_8.csv",
    ]
    for p in required:
        if not p.exists() or p.stat().st_size == 0:
            raise RuntimeError(f"Expected output missing or empty: {p}")
        print(f"OK output: {p.relative_to(ROOT)} ({p.stat().st_size} bytes)")
    print("v14.8 verification complete. Research-only adaptive execution layer is ready.")

if __name__ == "__main__":
    main()
