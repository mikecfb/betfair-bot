from pathlib import Path
from uk_ire_confirmation_layer_v16_8.confirmation_layer import run_analysis, TOOL_NAME

if __name__ == "__main__":
    outputs = run_analysis(Path("Exports"))
    print(f"{TOOL_NAME} complete. Outputs:")
    for name, path in outputs.items():
        print(f"  {name}: {path}")
