from pathlib import Path
import ast
import sys

REQUIRED = [
    "Engines/aus_region_comparative_intelligence_v19_1.py",
    "Dashboards/aus_region_comparative_dashboard_v19_1.py",
    "run_aus_region_comparative_intelligence_v19_1.py",
    "Launch_AUS_Region_Comparative_Intelligence_v19_1.bat",
    "Docs/README_AUS_REGION_COMPARATIVE_INTELLIGENCE_v19_1.md",
]
FORBIDDEN = ["placeOrders", "place_order", "cancelOrders", "replaceOrders", "strategy_config.json", "ALTER TABLE", "DROP TABLE", "INSERT INTO paper_trades", "UPDATE paper_trades", "betfairlightweight.APIClient"]
SCAN = [
    "Engines/aus_region_comparative_intelligence_v19_1.py",
    "Dashboards/aus_region_comparative_dashboard_v19_1.py",
    "run_aus_region_comparative_intelligence_v19_1.py",
]

def main():
    root = Path.cwd()
    failures = []
    for rel in REQUIRED:
        p = root / rel
        if p.exists():
            print(f"PASS exists: {rel}")
        else:
            print(f"FAIL missing: {rel}")
            failures.append(f"missing {rel}")
    for rel in SCAN:
        p = root / rel
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")
        try:
            ast.parse(text)
            print(f"PASS syntax: {rel}")
        except SyntaxError as exc:
            print(f"FAIL syntax: {rel}: {exc}")
            failures.append(f"syntax {rel}")
        for token in FORBIDDEN:
            if token in text:
                print(f"FAIL forbidden token in {rel}: {token}")
                failures.append(f"forbidden {token} in {rel}")
    engine_text = (root / "Engines/aus_region_comparative_intelligence_v19_1.py").read_text(encoding="utf-8") if (root / "Engines/aus_region_comparative_intelligence_v19_1.py").exists() else ""
    for marker in ["AUSRegionComparativeIntelligence_v19_1", "calls_betfair_api", "places_orders", "modifies_scanner", "modifies_db_schema"]:
        if marker in engine_text:
            print(f"PASS safety marker: {marker}")
        else:
            print(f"FAIL missing safety marker: {marker}")
            failures.append(f"missing marker {marker}")
    if failures:
        print("Verification FAIL")
        for f in failures:
            print(" -", f)
        sys.exit(1)
    print("Verification PASS")

if __name__ == "__main__":
    main()
