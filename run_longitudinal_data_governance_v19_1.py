from __future__ import annotations

import argparse
import json
from pathlib import Path

from Engines.longitudinal_data_governance_v19_1 import run


def main() -> int:
    parser = argparse.ArgumentParser(description="Run Longitudinal Data Governance & Baseline Intelligence v19.1")
    parser.add_argument("--once", action="store_true", help="Run one audit pass and exit.")
    args = parser.parse_args()
    result = run(Path.cwd())
    print(json.dumps(result, indent=2, default=str))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
