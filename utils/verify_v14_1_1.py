from pathlib import Path
import py_compile

ROOT = Path(__file__).resolve().parent
scanner = ROOT / "betfair_edge_bot.py"
summary = ROOT / "Engines" / "regional_market_acquisition_summary_v14_1.py"

print("\nVERIFYING V14.1.1 REGIONAL INSERT HOTFIX\n")

failures = []

for path in [scanner, summary]:
    if path.exists():
        print(f"[OK] {path.relative_to(ROOT)}")
    else:
        print(f"[MISSING] {path.relative_to(ROOT)}")
        failures.append(str(path))

if scanner.exists():
    text = scanner.read_text(encoding="utf-8", errors="ignore")
    checks = {
        "AU scanning": 'COUNTRIES = ["GB", "IE", "AU"]',
        "region map": "COUNTRY_TO_MARKET_REGION",
        "price snapshot 16 placeholders": "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        "paper trade 19 placeholders": "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        "regions_found_json": "regions_found_json",
        "AUS paper trading off": 'PAPER_TRADE_ENABLED_REGIONS = {"UK_IE"}',
    }
    for name, needle in checks.items():
        if needle in text:
            print(f"[OK] {name}")
        else:
            print(f"[MISSING] {name}")
            failures.append(name)

try:
    py_compile.compile(str(scanner), doraise=True)
    py_compile.compile(str(summary), doraise=True)
    print("[OK] Python compile checks")
except Exception as e:
    print(f"[COMPILE FAIL] {e}")
    failures.append("compile")

if failures:
    print("\nV14.1.1 VERIFICATION FAILED\n")
    for f in failures:
        print(f" - {f}")
    raise SystemExit(1)

print("\nV14.1.1 VERIFIED SUCCESSFULLY\n")
