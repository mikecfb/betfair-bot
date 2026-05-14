
from pathlib import Path

root = Path(__file__).resolve().parent
scanner = root / "betfair_edge_bot.py"

print("\nVERIFYING V14.1.2 HOTFIX\n")

txt = scanner.read_text(encoding="utf-8", errors="ignore")

checks = {
    "scan_runs placeholder count": "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
    "regions_found_json column": "regions_found_json",
}

failed = False

for name, needle in checks.items():
    if needle in txt:
        print(f"[OK] {name}")
    else:
        print(f"[FAIL] {name}")
        failed = True

if failed:
    raise SystemExit(1)

print("\nV14.1.2 VERIFIED\n")
