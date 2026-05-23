"""Runner for Selectivity & Governance Refinement Engine v19.1."""
from __future__ import annotations

import argparse
import json
import time
from typing import Optional, List

from Engines.selectivity_governance_refinement_v19_1 import TOOL_NAME, run_once


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--once", action="store_true", help="Run once and exit. Default behaviour.")
    parser.add_argument("--watch", action="store_true", help="Run continuously at --interval seconds.")
    parser.add_argument("--interval", type=int, default=300, help="Watch interval in seconds. Default: 300.")
    args = parser.parse_args(argv)

    if args.watch:
        print(f"{TOOL_NAME} running in watch mode. Research-only. Ctrl+C to stop.")
        while True:
            status = run_once()
            print(json.dumps({
                "generated_utc": status.get("generated_utc"),
                "trade_rows_loaded": status.get("trade_rows_loaded"),
                "best_profile": status.get("report_meta", {}).get("best_profile"),
                "output_dir": status.get("safety", {}).get("output_dir"),
            }, indent=2))
            time.sleep(max(30, int(args.interval)))
    else:
        status = run_once()
        print(json.dumps(status, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
