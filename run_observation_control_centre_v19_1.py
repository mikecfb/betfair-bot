from pathlib import Path
import argparse
import json
import time

from Engines.observation_control_centre_v19_1 import run, TOOL_NAME


def main() -> None:
    parser = argparse.ArgumentParser(description=TOOL_NAME)
    parser.add_argument("--once", action="store_true", help="Run once and exit.")
    parser.add_argument("--watch", action="store_true", help="Run continuously.")
    parser.add_argument("--interval", type=int, default=300, help="Seconds between watch runs.")
    parser.add_argument("--project-root", default=".", help="Project root. Defaults to current directory.")
    args = parser.parse_args()

    if not args.once and not args.watch:
        args.once = True

    root = Path(args.project_root)

    while True:
        summary = run(root)
        print(json.dumps(summary, indent=2))
        if args.once:
            break
        time.sleep(max(args.interval, 30))


if __name__ == "__main__":
    main()
