# Verify_Portfolio_Intelligence_Centre_v19_1.py
# Verifies the additive Portfolio Intelligence Centre package.
# It intentionally avoids importing scanner/API/execution modules.

from __future__ import annotations

import ast
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
FILES = [
    ROOT / "Dashboards" / "portfolio_intelligence_centre_v19_1.py",
    ROOT / "run_portfolio_intelligence_centre_v19_1.py",
    ROOT / "Launch_Portfolio_Intelligence_Centre_v19_1.bat",
    ROOT / "Docs" / "README_PORTFOLIO_INTELLIGENCE_CENTRE_v19_1.md",
]

DANGEROUS_IMPORTS = {
    "betfairlightweight",
    "sqlite3",
    "requests",
}
DANGEROUS_CALL_TEXT = [
    ".place_orders",
    "placeOrders",
    "place_order",
    "cancelOrders",
    "replaceOrders",
    "updateOrders",
    "INSERT INTO",
    "UPDATE ",
    "DELETE FROM",
    "ALTER TABLE",
    "CREATE TABLE",
    "strategy_config.json",
    "betfair_trading_lab.db",
]


def fail(msg: str) -> int:
    print(f"Verification FAIL: {msg}")
    return 1


def main() -> int:
    missing = [str(p) for p in FILES if not p.exists()]
    if missing:
        return fail("Missing expected files: " + ", ".join(missing))

    dashboard = ROOT / "Dashboards" / "portfolio_intelligence_centre_v19_1.py"
    source = dashboard.read_text(encoding="utf-8")

    try:
        ast.parse(source)
    except SyntaxError as e:
        return fail(f"Dashboard syntax error: {e}")

    tree = ast.parse(source)
    imports = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imports.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module.split(".")[0])

    blocked = sorted(imports.intersection(DANGEROUS_IMPORTS))
    if blocked:
        return fail("Dangerous imports found in dashboard: " + ", ".join(blocked))

    for needle in DANGEROUS_CALL_TEXT:
        if needle in source:
            return fail(f"Dangerous text found in dashboard: {needle}")

    runner = (ROOT / "run_portfolio_intelligence_centre_v19_1.py").read_text(encoding="utf-8")
    if "streamlit" not in runner or "8521" not in runner:
        return fail("Runner does not appear to launch Streamlit on expected port 8521")

    print("Verification PASS")
    print("Confirmed:")
    print("- additive files exist")
    print("- dashboard Python parses")
    print("- no Betfair API import")
    print("- no sqlite import")
    print("- no order-placement text")
    print("- no strategy_config or DB references")
    print("- Streamlit launch helper present")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
