from __future__ import annotations

import argparse
import json
from pathlib import Path

from Engines.settlement_resolution_v19_2 import run_once


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Settlement Resolution Diagnostic v19.2")
    parser.add_argument("--once", action="store_true", help="Run one research-only settlement diagnostic pass")
    args = parser.parse_args()
    if not args.once:
        print("Nothing to do. Use --once")
        return
    summary = run_once(Path("."))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
