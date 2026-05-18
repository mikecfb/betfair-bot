
from pathlib import Path
required = [
    "Engines/execution_friction_analysis_v19_1.py",
    "run_execution_friction_analysis_v19_1.py",
]
missing = [f for f in required if not Path(f).exists()]
if missing:
    print("Verification FAIL")
    print(missing)
else:
    print("Verification PASS")
