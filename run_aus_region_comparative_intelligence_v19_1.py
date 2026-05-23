from pathlib import Path
from Engines.aus_region_comparative_intelligence_v19_1 import run
import argparse, json, time

parser = argparse.ArgumentParser(description="Run AUS Region Comparative Intelligence v19.1")
parser.add_argument("--once", action="store_true", help="Run once")
parser.add_argument("--watch", action="store_true", help="Run repeatedly")
parser.add_argument("--interval", type=int, default=300, help="Watch interval seconds")
args = parser.parse_args()

if args.watch:
    while True:
        print(json.dumps(run(Path.cwd()), indent=2))
        time.sleep(max(30, args.interval))
else:
    print(json.dumps(run(Path.cwd()), indent=2))
