from __future__ import annotations

import py_compile
import re
from pathlib import Path

REQUIRED = [
    "Engines/settlement_resolution_v19_2.py",
    "run_settlement_resolution_v19_2.py",
    "Dashboards/settlement_resolution_dashboard_v19_2.py",
    "Launch_Settlement_Resolution_v19_2.bat",
    "Launch_Settlement_Resolution_Dashboard_v19_2.bat",
    "Docs/README_SETTLEMENT_RESOLUTION_v19_2.md",
]

FORBIDDEN_PATTERNS = [
    r"place_orders\s*\(",
    r"placeOrder",
    r"replace_orders\s*\(",
    r"cancel_orders\s*\(",
    r"list_current_orders\s*\(",
    r"strategy_config\.json.*open\(.+w",
    r"betfair_edge_bot\.py.*open\(.+w",
]

REQUIRED_MARKERS = [
    "SettlementResolution_v19_2",
    "RESULT_FEED_NOT_AVAILABLE",
    "MISSING_MARKET_ID",
    "pending_settlement_queue_v19_2.csv",
    "Result truth is missing",
]


def main() -> None:
    root = Path(".")
    failed = False
    for rel in REQUIRED:
        p = root / rel
        if p.exists():
            print(f"PASS exists: {rel}")
        else:
            print(f"FAIL missing: {rel}")
            failed = True
    for rel in [p for p in REQUIRED if p.endswith(".py")]:
        try:
            py_compile.compile(str(root / rel), doraise=True)
            print(f"PASS syntax: {rel}")
        except Exception as e:
            print(f"FAIL syntax: {rel}: {e}")
            failed = True
    scan_files = [rel for rel in REQUIRED if rel != "Verify_Settlement_Resolution_v19_2.py"]
    combined = "\n".join((root / rel).read_text(encoding="utf-8", errors="ignore") for rel in scan_files if (root / rel).exists())
    for pat in FORBIDDEN_PATTERNS:
        if re.search(pat, combined, flags=re.IGNORECASE | re.DOTALL):
            print(f"FAIL forbidden present: {pat}")
            failed = True
        else:
            print(f"PASS forbidden absent: {pat}")
    for marker in REQUIRED_MARKERS:
        if marker in combined:
            print(f"PASS marker: {marker}")
        else:
            print(f"FAIL marker missing: {marker}")
            failed = True
    if failed:
        raise SystemExit("Verification FAIL")
    print("Verification PASS")


if __name__ == "__main__":
    main()
