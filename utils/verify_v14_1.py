from pathlib import Path
import importlib.util

ROOT = Path(__file__).resolve().parent

REQUIRED = [
    "betfair_edge_bot.py",
    "Engines/regional_market_acquisition_summary_v14_1.py",
]

print("\nVERIFYING V14.1 REGIONAL MARKET ACQUISITION INSTALLATION\n")

failures = []

for rel in REQUIRED:
    path = ROOT / rel
    if path.exists():
        print(f"[OK] {rel}")
    else:
        print(f"[MISSING] {rel}")
        failures.append(rel)

scanner = ROOT / "betfair_edge_bot.py"
text = scanner.read_text(encoding="utf-8", errors="ignore") if scanner.exists() else ""

checks = {
    "AU country scanning": 'COUNTRIES = ["GB", "IE", "AU"]',
    "region map": "COUNTRY_TO_MARKET_REGION",
    "paper trade region safety": "PAPER_TRADE_ENABLED_REGIONS",
    "price snapshot market_region": "market_region TEXT",
    "candidate market_region": ":market_region",
    "scan run regions_found_json": "regions_found_json",
}

for name, needle in checks.items():
    if needle in text:
        print(f"[OK] {name}")
    else:
        print(f"[MISSING] {name}")
        failures.append(name)

engine = ROOT / "Engines" / "regional_market_acquisition_summary_v14_1.py"
if engine.exists():
    try:
        spec = importlib.util.spec_from_file_location("regional_market_acquisition_summary_v14_1", engine)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        if hasattr(mod, "main"):
            print("[OK] regional acquisition summary helper")
        else:
            print("[MISSING] regional acquisition summary helper")
            failures.append("regional summary helper")
    except Exception as e:
        print(f"[IMPORT FAIL] regional summary engine: {e}")
        failures.append("regional summary import")

if failures:
    print("\nV14.1 VERIFICATION FAILED\n")
    for f in failures:
        print(f" - {f}")
    raise SystemExit(1)

print("\nV14.1 VERIFIED SUCCESSFULLY\n")
