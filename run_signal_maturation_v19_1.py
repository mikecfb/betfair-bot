from __future__ import annotations

import json
from pathlib import Path

from Engines.signal_maturation_v19_1 import run_signal_maturation


def main() -> None:
    status = run_signal_maturation(root=Path.cwd())
    print(json.dumps(status, indent=2, default=str))


if __name__ == "__main__":
    main()
