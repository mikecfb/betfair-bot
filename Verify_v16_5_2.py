from __future__ import annotations

import importlib
import json
import py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILES = [
    ROOT / "Dashboards" / "executive_command_centre_v16_5.py",
    ROOT / "Engines" / "scanner_supervisor_v16_2.py",
    ROOT / "Engines" / "scanner_telemetry_v16_2_1.py",
    ROOT / "Engines" / "scanner_supervisor_service_v16_5_2.py",
    ROOT / "Engines" / "behavioural_watchlist_v16_5.py",
    ROOT / "Engines" / "hotlist_scanner_intelligence_v16_3.py",
]

def main() -> int:
    print("Betfair v16.5.2 verification")
    errors = []
    for path in FILES:
        if not path.exists():
            errors.append(f"MISSING: {path}")
            continue
        try:
            py_compile.compile(str(path), doraise=True)
            print(f"OK syntax: {path.relative_to(ROOT)}")
        except Exception as exc:
            errors.append(f"SYNTAX ERROR {path}: {exc}")
    try:
        import Engines.behavioural_watchlist_v16_5 as w
        assert hasattr(w, "load_watchlist_outputs")
        print("OK import: Engines.behavioural_watchlist_v16_5.load_watchlist_outputs")
    except Exception as exc:
        errors.append(f"WATCHLIST IMPORT ERROR: {exc}")
    try:
        import Engines.hotlist_scanner_intelligence_v16_3 as h
        assert hasattr(h, "build_hotlist_summary")
        print("OK import: Engines.hotlist_scanner_intelligence_v16_3.build_hotlist_summary")
    except Exception as exc:
        errors.append(f"HOTLIST IMPORT ERROR: {exc}")
    if errors:
        print("FAILED v16.5.2 verification")
        print("\n".join(errors))
        return 1
    print("PASSED v16.5.2 verification")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
