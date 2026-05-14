from pathlib import Path
import py_compile
import re

ROOT = Path(__file__).resolve().parent
scanner = ROOT / "betfair_edge_bot.py"
summary = ROOT / "Engines" / "regional_market_acquisition_summary_v14_1.py"

print("\nVERIFYING V14.1.3 REGIONAL ACQUISITION CLEAN PATCH\n")

failures = []

for path in [scanner, summary]:
    if path.exists():
        print(f"[OK] {path.relative_to(ROOT)}")
    else:
        print(f"[MISSING] {path.relative_to(ROOT)}")
        failures.append(str(path))

text = scanner.read_text(encoding="utf-8", errors="ignore") if scanner.exists() else ""

checks = {
    "AU included": 'COUNTRIES = ["GB", "IE", "AU"]',
    "region map": "COUNTRY_TO_MARKET_REGION",
    "AUS paper off": 'PAPER_TRADE_ENABLED_REGIONS = {"UK_IE"}',
    "price market_region": "market_country, market_region",
    "scan_runs regions_found_json": "regions_found_json",
    "regional rejection": "paper_trading_disabled_for_region_",
}

for name, needle in checks.items():
    if needle in text:
        print(f"[OK] {name}")
    else:
        print(f"[FAIL] {name}")
        failures.append(name)

placeholder_checks = {
    "price_snapshots 16 placeholders": "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
    "paper_trades 19 placeholders": "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
    "scan_runs 14 placeholders": "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
}

for name, needle in placeholder_checks.items():
    if needle in text:
        print(f"[OK] {name}")
    else:
        print(f"[FAIL] {name}")
        failures.append(name)

try:
    py_compile.compile(str(scanner), doraise=True)
    py_compile.compile(str(summary), doraise=True)
    print("[OK] Python compile")
except Exception as e:
    print(f"[COMPILE FAIL] {e}")
    failures.append("compile")

if failures:
    print("\nV14.1.3 VERIFICATION FAILED\n")
    for failure in failures:
        print(f" - {failure}")
    raise SystemExit(1)

print("\nV14.1.3 VERIFIED SUCCESSFULLY\n")
