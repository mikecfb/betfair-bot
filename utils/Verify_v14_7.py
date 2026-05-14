from __future__ import annotations

import ast
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ENGINES = ROOT / "Engines"
if str(ENGINES) not in sys.path:
    sys.path.insert(0, str(ENGINES))


def check_file(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(path)
    ast.parse(path.read_text(encoding="utf-8"))
    print(f"OK syntax: {path.relative_to(ROOT)}")


def scanner_has_compliant_call(scanner: Path) -> None:
    text = scanner.read_text(encoding="utf-8")
    if "api_remove_order_match_projection" not in text:
        raise AssertionError("Scanner does not include v14.7 compliance projection flag")
    if "order_projection=\"EXECUTABLE\"" in text or "match_projection=\"ROLLED_UP_BY_AVG_PRICE\"" in text:
        raise AssertionError("Scanner still contains direct unsafe projection keyword arguments")
    if "scanner_single_instance_lock" not in text:
        raise AssertionError("Scanner single-instance lock not found")
    print("OK scanner compliance markers found")


def run_impact() -> None:
    from api_compliance_impact_analysis_v14_7 import run_analysis
    paths = run_analysis()
    print("OK impact analysis generated:")
    print(json.dumps(paths, indent=2))


def main() -> None:
    required = [
        ROOT / "apply_v14_7_patch.py",
        ROOT / "Engines" / "api_compliance_guard_v14_7.py",
        ROOT / "Engines" / "api_compliance_impact_analysis_v14_7.py",
        ROOT / "Dashboards" / "api_compliance_dashboard_v14_7.py",
    ]
    for path in required:
        check_file(path)

    scanner = ROOT / "betfair_edge_bot.py"
    if scanner.exists():
        check_file(scanner)
        scanner_has_compliant_call(scanner)
    else:
        print("WARN: betfair_edge_bot.py not present in this folder; run apply_v14_7_patch.py after extracting into project root.")

    run_impact()
    print("\nv14.7 verification complete. Research-only compliance guard is ready.")


if __name__ == "__main__":
    main()
