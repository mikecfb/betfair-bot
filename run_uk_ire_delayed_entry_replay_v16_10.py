from pathlib import Path
from uk_ire_delayed_entry_replay_v16_10 import run_from_project_root

if __name__ == "__main__":
    outputs = run_from_project_root(Path.cwd())
    print("UK/IRE Delayed Entry Replay Lab v16.10 complete. Outputs:")
    for name, path in outputs.items():
        print(f"  {name}: {path}")
