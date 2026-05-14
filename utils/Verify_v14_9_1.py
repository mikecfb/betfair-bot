
from pathlib import Path
import py_compile
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
files = [
    ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py",
    ROOT / "Engines" / "platform_orchestrator_v14_9.py",
    ROOT / "Dashboards" / "platform_control_dashboard_v14_9.py",
    ROOT / "Dashboards" / "paper_sessions_dashboard.py",
]

print("v14.9.1 verification starting...")
for f in files:
    if not f.exists():
        print("MISSING:", f)
        continue
    py_compile.compile(str(f), doraise=True)
    print("OK syntax:", f.relative_to(ROOT))

bridge = ROOT / "Engines" / "paper_trade_visibility_bridge_v14_9.py"
print("Running paper visibility bridge...")
res = subprocess.run([sys.executable, str(bridge)], cwd=str(ROOT), text=True, capture_output=True, timeout=60)
print(res.stdout)
if res.returncode != 0:
    print(res.stderr)
    raise SystemExit(res.returncode)

print("v14.9.1 verification complete.")
