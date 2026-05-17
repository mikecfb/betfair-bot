from pathlib import Path
import json
from Engines.candidate_survivability_v19_1 import run_candidate_survivability

if __name__ == "__main__":
    status = run_candidate_survivability(root=Path.cwd(), db_path=Path("betfair_trading_lab.db"))
    print(json.dumps(status, indent=2, default=str))
