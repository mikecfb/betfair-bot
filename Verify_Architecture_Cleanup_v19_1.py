"""
Verifier for Betfair Architecture Cleanup v19.1 package.
Static safety checks only. Does not touch scanner, config, DB or exports.
"""
from __future__ import annotations

import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    "Tools/architecture_cleanup_manifest_v19_1.py",
    "Tools/dry_run_architecture_cleanup_v19_1.py",
    "Tools/apply_architecture_cleanup_v19_1.py",
    "START_HERE/README_START_HERE_v19_1.md",
    "START_HERE/Start_Research_Platform_SAFE_v19_1.bat",
    "Docs/README_ARCHITECTURE_CLEANUP_v19_1.md",
]
FORBIDDEN_SNIPPETS_IN_TOOLING = [
    "placeOrders",
    "cancelOrders",
    "replaceOrders",
    "betfairlightweight.APIClient",
    "sqlite3.connect",
    "ALTER TABLE",
    "DROP TABLE",
    "CREATE TABLE",
    "strategy_config.json' , 'w",
    'strategy_config.json", "w',
]
REQUIRED_APPLY_GUARDS = ["--apply", "shutil.move", "PROTECTED_NAMES", "PROTECTED_TOP_LEVELS"]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="ignore")


def verify() -> tuple[bool, list[str]]:
    messages: list[str] = []
    ok = True
    for rel in FILES:
        p = ROOT / rel
        if not p.exists():
            ok = False
            messages.append(f"FAIL missing file: {rel}")
        else:
            messages.append(f"PASS exists: {rel}")
    for rel in [f for f in FILES if f.endswith(".py")]:
        p = ROOT / rel
        if not p.exists():
            continue
        text = read(p)
        try:
            ast.parse(text)
            messages.append(f"PASS syntax: {rel}")
        except SyntaxError as e:
            ok = False
            messages.append(f"FAIL syntax: {rel}: {e}")
        for snippet in FORBIDDEN_SNIPPETS_IN_TOOLING:
            if snippet in text:
                ok = False
                messages.append(f"FAIL forbidden snippet in {rel}: {snippet}")
    apply_text = read(ROOT / "Tools/apply_architecture_cleanup_v19_1.py") if (ROOT / "Tools/apply_architecture_cleanup_v19_1.py").exists() else ""
    for guard in REQUIRED_APPLY_GUARDS:
        if guard in apply_text:
            messages.append(f"PASS apply guard present: {guard}")
        else:
            ok = False
            messages.append(f"FAIL apply guard missing: {guard}")
    manifest = ROOT / "MANIFEST_RUNTIME_v19_1_INITIAL.json"
    if manifest.exists():
        try:
            data = json.loads(read(manifest))
            if data.get("safety_position", {}).get("deletes_files") is False:
                messages.append("PASS initial manifest confirms no delete behaviour")
            else:
                ok = False
                messages.append("FAIL initial manifest safety flag missing/incorrect")
        except Exception as e:
            ok = False
            messages.append(f"FAIL initial manifest invalid JSON: {e}")
    else:
        messages.append("WARN initial manifest not included")
    return ok, messages


def main() -> int:
    ok, messages = verify()
    result = "PASS" if ok else "FAIL"
    out = ROOT / "TEST_RESULTS_ARCHITECTURE_CLEANUP_v19_1.txt"
    out.write_text("\n".join([f"Verification {result}", "", *messages]) + "\n", encoding="utf-8")
    print(f"Verification {result}")
    for m in messages:
        print(m)
    return 0 if ok else 1

if __name__ == "__main__":
    raise SystemExit(main())
