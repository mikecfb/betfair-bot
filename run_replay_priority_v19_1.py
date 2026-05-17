from pathlib import Path
from Engines.replay_priority_engine_v19_1 import run

if __name__ == "__main__":
    report = run(Path.cwd())
    print("Replay Priority v19.1 Phase 1 complete.")
    print("Outputs:")
    for name, rel in report.get("outputs", {}).items():
        print(f"  {name}: {rel}")
