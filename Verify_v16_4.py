from __future__ import annotations
import json, py_compile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
print("v16.4 verification starting...")
for rel in ["Engines/trade_settlement_supervisor_v16_4.py", "Dashboards/executive_command_centre_v16_1.py"]:
    p = ROOT / rel
    if not p.exists():
        raise SystemExit(f"MISSING: {rel}")
    py_compile.compile(str(p), doraise=True)
    print(f"OK syntax: {rel}")

from Engines.trade_settlement_supervisor_v16_4 import run_settlement_sweep
result = run_settlement_sweep()
print("Settlement sweep result:")
print(json.dumps(result, indent=2, default=str))

for rel in ["Exports/trade_settlement_status_v16_4.json", "Exports/trade_settlement_detail_v16_4.csv"]:
    p = ROOT / rel
    if not p.exists():
        raise SystemExit(f"Output missing: {rel}")
    print(f"OK output: {rel}")
print("v16.4 verification complete. Trade settlement supervisor is ready.")
