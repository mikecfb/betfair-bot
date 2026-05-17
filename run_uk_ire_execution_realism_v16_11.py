from pathlib import Path
from uk_ire_execution_realism_v16_11.uk_ire_execution_realism import run_execution_realism, OUTPUTS, TOOL

if __name__ == "__main__":
    rec = run_execution_realism(Path.cwd())
    print(f"{TOOL} complete. Outputs:")
    for name, rel in OUTPUTS.items():
        print(f"  {name}: {Path(rel)}")
