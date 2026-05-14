from pathlib import Path
import csv
import json
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
ENGINE = ROOT / "Engines" / "behavioural_confidence_engine_v14_4.py"
REQUIRED_INPUTS = [
    ROOT / "behavioural_archetype_replay_detail_v14_3.csv",
    ROOT / "behavioural_archetype_replay_summary_v14_3.csv",
    ROOT / "behavioural_archetype_time_window_summary_v14_3.csv",
]
OUTPUTS = [
    ROOT / "behavioural_confidence_detail_v14_4.csv",
    ROOT / "behavioural_confidence_summary_v14_4.csv",
    ROOT / "behavioural_confidence_time_window_v14_4.csv",
    ROOT / "behavioural_confidence_regime_v14_4.csv",
    ROOT / "behavioural_confidence_recommendations_v14_4.json",
]


def count_rows(path: Path) -> int:
    if not path.exists():
        return -1
    with path.open("r", encoding="utf-8", newline="") as f:
        return max(0, sum(1 for _ in csv.reader(f)) - 1)


def main() -> int:
    print("Betfair Research Platform v14.4 verification")
    print(f"Root: {ROOT}")
    missing = [p.name for p in REQUIRED_INPUTS if not p.exists()]
    if missing:
        print("FAIL: missing v14.3 input files:")
        for name in missing:
            print(f" - {name}")
        print("Run v14.3 Behavioural Replay first, then run this verifier again.")
        return 2
    print("Input row counts:")
    for p in REQUIRED_INPUTS:
        print(f" - {p.name}: {count_rows(p)} rows")

    syntax = subprocess.run([sys.executable, "-m", "py_compile", str(ENGINE)], cwd=str(ROOT), capture_output=True, text=True)
    if syntax.returncode != 0:
        print("FAIL: engine syntax check failed")
        print(syntax.stderr)
        return 3
    print("Syntax check: OK")

    run = subprocess.run([sys.executable, str(ENGINE)], cwd=str(ROOT), capture_output=True, text=True, timeout=180)
    if run.returncode != 0:
        print("FAIL: engine runtime failed")
        print(run.stdout)
        print(run.stderr)
        return 4
    print("Engine run: OK")
    print(run.stdout)

    print("Output row counts:")
    for p in OUTPUTS:
        if not p.exists():
            print(f"FAIL: missing output {p.name}")
            return 5
        if p.suffix == ".csv":
            print(f" - {p.name}: {count_rows(p)} rows")
        else:
            try:
                payload = json.loads(p.read_text(encoding="utf-8"))
                print(f" - {p.name}: OK, rows_analysed={payload.get('rows_analysed')}")
            except Exception as exc:
                print(f"FAIL: recommendations JSON unreadable: {exc}")
                return 6
    print("v14.4 verification complete: OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
