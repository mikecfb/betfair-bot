from pathlib import Path
from Engines.expectancy_validation_engine_v19_1 import run_expectancy_validation
import json

if __name__ == "__main__":
    status = run_expectancy_validation(Path.cwd(), write_outputs=True)
    print(json.dumps(status, indent=2, default=str))
