from pathlib import Path
import json
import py_compile

ROOT = Path(__file__).resolve().parent

def main():
    files = [
        ROOT / "uk_ire_queue_execution_sim_v16_12" / "uk_ire_queue_execution_sim.py",
        ROOT / "run_uk_ire_queue_execution_sim_v16_12.py",
    ]
    for f in files:
        py_compile.compile(str(f), doraise=True)
    text = (ROOT / "uk_ire_queue_execution_sim_v16_12" / "uk_ire_queue_execution_sim.py").read_text(encoding="utf-8").lower()
    forbidden = ["placeorders", "cancelorders", "replaceorders", "listmarketbook", "betfairlightweight", "login_client("]
    found = [x for x in forbidden if x in text]
    if found:
        raise SystemExit(f"API compliance failed. Forbidden tokens found: {found}")
    print("Verify UK/IRE Queue Execution Simulator v16.12: PASS")

if __name__ == "__main__":
    main()
